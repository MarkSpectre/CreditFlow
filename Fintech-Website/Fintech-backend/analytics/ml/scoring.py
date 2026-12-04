"""Model inference for the credit score: XGBoost + isotonic calibrator,
TreeSHAP contributions (no `shap` package needed) and a rule-based overlay."""
import math

from .feature_adapter import BUREAU_FEATURES, FEATURE_LABELS, build_features
from .model_loader import load_artifacts

RULE_OVERLAY_CAP = 40.0


def _rule_adjustments(profile):
    """Capped (+/-40 points) rule-based overlay, returned separately."""
    gst = max(-10.0, min(16.0, (getattr(profile, 'gst_filing_compliance', 98.0) - 90) * 1.2))
    age = getattr(profile, 'credit_age_years', 4.5)
    age_pts = 8.0 if age >= 5.0 else 5.0 if age >= 3.0 else 2.0 if age >= 1.0 else -4.0
    volatility = getattr(profile, 'revenue_volatility', 4.2)
    vol_pts = 10.0 if volatility <= 2.0 else 4.0 if volatility <= 3.5 else -8.0 if volatility <= 6.0 else -16.0
    inquiries = getattr(profile, 'credit_inquiries', 2)
    inq_pts = 6.0 if inquiries == 0 else 2.0 if inquiries == 1 else -3.0 if inquiries == 2 else -10.0
    adjustments = [
        {'id': 'gst_filing', 'name': 'GST compliance', 'impact': round(gst)},
        {'id': 'credit_age', 'name': 'Credit age', 'impact': age_pts},
        {'id': 'revenue_volatility', 'name': 'Revenue volatility', 'impact': vol_pts},
        {'id': 'credit_inquiries', 'name': 'Credit inquiries', 'impact': inq_pts},
    ]
    total = sum(a['impact'] for a in adjustments)
    if total > RULE_OVERLAY_CAP:
        total = RULE_OVERLAY_CAP
    elif total < -RULE_OVERLAY_CAP:
        total = -RULE_OVERLAY_CAP
    return adjustments, total


def _run(model, calibrator, metadata, frame):
    """Return (pd, score, contributions) for one feature row."""
    import xgboost

    proba = model.predict_proba(frame)[:, 1]
    pd_value = float(calibrator.predict(proba)[0])
    pd_value = min(max(pd_value, 1e-6), 1 - 1e-6)
    scaling = metadata.get('scaling', {})
    factor = float(scaling.get('factor', 72.13))
    offset = float(scaling.get('offset', 433.9))
    score = int(round(offset + factor * math.log((1 - pd_value) / pd_value)))
    score = int(min(max(score, scaling.get('min', 300)), scaling.get('max', 850)))
    contributions = model.get_booster().predict(xgboost.DMatrix(frame), pred_contribs=True)[0]
    return pd_value, score, contributions, factor, offset


def predict(profile, overrides=None):
    """Return a calculate_credit_score-shaped dict, or None if unavailable.

    ``overrides`` maps metadata feature names to already-scaled values; the
    scoring runs on a copy of the features and nothing is persisted.
    """
    artifacts = load_artifacts()
    if artifacts is None:
        return None
    import pandas as pd

    model = artifacts['model']
    metadata = artifacts['metadata']
    names = metadata['features']
    frame, values = build_features(profile, metadata)

    pd_value, score, contributions, factor, offset = _run(model, artifacts['calibrator'], metadata, frame)

    baseline_score = None
    baseline_contributions = None
    if overrides is not None:
        values = {**values, **overrides}
        baseline_score, baseline_contributions = score, contributions
        frame = pd.DataFrame([[values[name] for name in names]], columns=names)
        pd_value, score, contributions, factor, offset = _run(
            model, artifacts['calibrator'], metadata, frame)

    items = []
    for index, name in enumerate(names):
        impact_points = round(float(contributions[index]) * -factor)
        items.append({
            'id': name,
            'name': FEATURE_LABELS.get(name, name),
            'impact': impact_points,
            'type': 'positive' if impact_points >= 0 else 'negative',
            'value': values.get(name),
            'tooltip': _tooltip(name, values.get(name), impact_points),
        })
    items.sort(key=lambda item: abs(item['impact']), reverse=True)

    adjustments, adjustment_total = _rule_adjustments(profile)

    result = {
        'score': score,
        'max_score': 850,
        'percentage_score': round((score - 300) / 550 * 100),
        'status': 'EXCELLENT SCORE' if score >= 780 else 'GOOD SCORE' if score >= 680 else 'MODERATE SCORE',
        'pd': round(pd_value, 4),
        'model_version': metadata.get('version', 'xgb-v1'),
        'model_info': {
            'auc': round(metadata.get('metrics', {}).get('auc', 0), 3),
            'ks': round(metadata.get('metrics', {}).get('ks', 0), 3),
            'data_source': metadata.get('data_source', ''),
        },
        'drivers': items,
        'base_score': round(offset - factor * float(contributions[-1])),
        'margin': float(contributions.sum()),
        'contributions': [float(c) for c in contributions],
        'rule_adjustments': adjustments,
        'rule_adjustment_total': adjustment_total,
        'uses_mock_bureau': True,
    }
    if overrides is not None:
        changed = [
            {
                'id': name,
                'name': FEATURE_LABELS.get(name, name),
                'delta_points': round((float(contributions[i]) - float(baseline_contributions[i])) * -factor),
            }
            for i, name in enumerate(names)
        ]
        changed.sort(key=lambda item: abs(item['delta_points']), reverse=True)
        result['delta'] = score - baseline_score
        result['baseline_score'] = baseline_score
        result['changed_contributions'] = [c for c in changed if c['delta_points'] != 0][:3]
    return result


def _tooltip(name, value, impact_points):
    mock_note = ' (Mock bureau data)' if name in BUREAU_FEATURES else ''
    if name == 'monthly_income':
        body = f'Monthly income of ${value:,.0f} (scaled) contributed {impact_points:+} points'
    else:
        body = f'{FEATURE_LABELS.get(name, name)} of {value} contributed {impact_points:+} points'
    return f'{body}{mock_note}.'
