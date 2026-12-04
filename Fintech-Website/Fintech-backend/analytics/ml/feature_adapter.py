"""Builds the model feature vector in metadata["features"] order."""
import random

import numpy as np
import pandas as pd

from django.conf import settings

from analytics.models import BureauSnapshot

FEATURE_LABELS = {
    'utilization': 'Credit Utilization',
    'debt_ratio': 'Debt-to-Income Ratio',
    'monthly_income': 'Monthly Income',
    'open_credit_lines': 'Open Credit Lines',
    'late_30_59': 'Payments 30-59 Days Late',
    'late_60_89': 'Payments 60-89 Days Late',
    'late_90': 'Payments 90+ Days Late',
}
BUREAU_FEATURES = {'utilization', 'open_credit_lines', 'late_30_59', 'late_60_89', 'late_90'}


def generate_mock_bureau(profile):
    """Deterministic per-business mock bureau snapshot (no real bureau API)."""
    try:
        return BureauSnapshot.objects.get(profile=profile)
    except BureauSnapshot.DoesNotExist:
        rng = random.Random(profile.pk)
        snapshot = BureauSnapshot.objects.create(
            profile=profile,
            utilization=round(rng.uniform(0.15, 0.75), 3),
            open_credit_lines=rng.randint(1, 9),
            late_30_59=max(0, rng.randint(-1, 2)),
            late_60_89=max(0, rng.randint(-1, 2)),
            late_90=max(0, rng.randint(-1, 2)),
            is_mock=True,
        )
        return snapshot


def _clip(value, bounds):
    if not bounds:
        return value
    return float(min(max(value, bounds[0]), bounds[1]))


def build_features(profile, metadata):
    """Return (feature_values in metadata order, per-feature raw values)."""
    if profile:
        from analytics.services import recompute_business_metrics
        recompute_business_metrics(profile)

    bureau = generate_mock_bureau(profile)
    dti = getattr(profile, 'debt_to_income_ratio', 28.5)
    debt_ratio = dti / 100.0 if dti > 1.5 else dti  # stored as a percent
    monthly_income = float(getattr(profile, 'monthly_cashflow', 0.0) or 0.0) / settings.INR_PER_USD_SCALE

    raw = {
        'utilization': float(bureau.utilization),
        'debt_ratio': debt_ratio,
        'monthly_income': monthly_income,
        'open_credit_lines': float(bureau.open_credit_lines),
        'late_30_59': float(bureau.late_30_59),
        'late_60_89': float(bureau.late_60_89),
        'late_90': float(bureau.late_90),
    }
    bounds = metadata.get('feature_bounds') or {}
    values = {name: _clip(raw[name], bounds.get(name)) for name in raw}
    ordered = [values[name] for name in metadata['features']]
    frame = pd.DataFrame([ordered], columns=metadata['features'])
    return frame, values
