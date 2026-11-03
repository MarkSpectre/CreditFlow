import json
import logging
import re
from django.core.cache import cache
from django.conf import settings
from django.db import IntegrityError

from .models import AIAudioCache, AIAuditLog, AIMemo, CreditScore, Decision, LoanApplication
from .rag_service import retrieve
from .sarvam_client import SarvamClient
from .ai_gateway import generate_json

logger = logging.getLogger(__name__)

MEMO_SCHEMA = {
    'required': {'decision_summary', 'risk_factors', 'improvement_tips'},
    'optional': {'policy_citations'},
    'risk_required': {'feature', 'impact', 'explanation'},
}

LANGUAGES = {
    'en-IN': {'name': 'English', 'sarvam_code': 'en-IN'},
    'hi-IN': {'name': 'Hindi', 'sarvam_code': 'hi-IN'},
    'mr-IN': {'name': 'Marathi', 'sarvam_code': 'mr-IN'},
}

def _mask_pii(value):
    value = str(value)
    value = re.sub(r'[\w.+-]+@[\w-]+\.[\w.-]+', '[email]', value)
    value = re.sub(r'(?<!\d)(?:\+?91[-\s]?)?[6-9]\d{9}(?!\d)', '[phone]', value)
    return re.sub(r'\b\d{9,18}\b', '[account]', value)


def _validate_memo(value):
    if not isinstance(value, dict) or not MEMO_SCHEMA['required'].issubset(value):
        raise ValueError('Memo does not match the required top-level schema.')
    if set(value) - MEMO_SCHEMA['required'] - MEMO_SCHEMA['optional']:
        raise ValueError('Memo contains unsupported fields.')
    if 'policy_citations' in value and not isinstance(value['policy_citations'], list):
        raise ValueError('Policy citations must be a list.')
    if not isinstance(value['decision_summary'], str) or not isinstance(value['improvement_tips'], list):
        raise ValueError('Memo fields have invalid types.')
    if not all(isinstance(item, str) for item in value['improvement_tips']):
        raise ValueError('Improvement tips must be strings.')
    if not isinstance(value['risk_factors'], list):
        raise ValueError('Risk factors must be a list.')
    for item in value['risk_factors']:
        if not isinstance(item, dict) or set(item) != MEMO_SCHEMA['risk_required']:
            raise ValueError('Risk factor does not match the required schema.')
        if not all(isinstance(item[key], str) for key in MEMO_SCHEMA['risk_required']):
            raise ValueError('Risk factor fields must be strings.')
    return value


def _template_memo(decision, score, shap_values):
    risk_factors = []
    improvement_tips = []
    for item in shap_values:
        feature = str(item.get('feature', 'Feature'))
        impact = float(item.get('impact', 0))
        value = str(item.get('value', item.get('impact', 0)))
        direction = 'supports' if impact >= 0 else 'reduces'
        risk_factors.append({
            'feature': feature,
            'impact': f'{impact:+g} points',
            'explanation': f'{feature} ({value}) {direction} the model score.',
        })
        if impact < 0:
            improvement_tips.append(f'Improve {feature} to strengthen future applications.')
    return _validate_memo({
        'decision_summary': f'The scoring model recorded a score of {score} and a decision of {decision}.',
        'risk_factors': risk_factors,
        'improvement_tips': improvement_tips or ['Maintain the current financial profile and repayment performance.'],
    })


def _gemini_memo(payload):
    return _validate_memo(generate_json(
        {'instruction': 'Explain supplied model output only; never change the decision.', **payload},
        {'decision_summary': 'string', 'risk_factors': [{'feature': 'string', 'impact': 'string', 'explanation': 'string'}],
         'improvement_tips': ['string'], 'policy_citations': ['optional']},
    ))


def gemini_json(payload):
    return generate_json(_mask_pii(payload), payload.get('schema') if isinstance(payload, dict) else None)


def _application_input(application):
    score = CreditScore.objects.filter(application=application).first()
    if score is None:
        raise ValueError('A credit score is required before generating an explanation.')
    decision = Decision.objects.filter(application=application).first()
    decision_name = decision.get_action_display() if decision else application.get_status_display()
    shap = sorted(score.shap_json or [], key=lambda item: abs(float(item.get('impact', 0))), reverse=True)[:5]
    return {
        'decision': decision_name,
        'score': score.score,
        'shap_contributions': [{
            'feature': item.get('feature', item.get('name', 'Feature')),
            'value': item.get('value', item.get('impact', 0)),
            'impact': item.get('impact', 0),
        } for item in shap],
    }


def generate_memo(application_id, audience='loan_officer'):
    application = LoanApplication.objects.get(pk=application_id)
    payload = _application_input(application)
    policy_citations = []
    try:
        query = ' '.join(item['feature'] for item in payload['shap_contributions'])
        policy_citations = [
            {'clause_id': item['clause_id'], 'heading': item['heading']}
            for item in retrieve(query, 'officer' if audience == 'loan_officer' else 'owner')
        ]
    except Exception as exc:
        logger.warning('Policy retrieval unavailable for memo: %s', exc)
    payload['policy_citations'] = policy_citations
    for attempt in range(2):
        try:
            memo = _gemini_memo(payload)
            memo['policy_citations'] = policy_citations
            return _validate_memo(memo)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError, RuntimeError) as exc:
            logger.warning(
                'Credit memo validation/provider attempt %s failed: %s',
                attempt + 1, type(exc).__name__,
            )
    memo = _template_memo(payload['decision'], payload['score'], payload['shap_contributions'])
    memo['policy_citations'] = policy_citations
    return _validate_memo(memo)


_DIGIT_TRANSLATION = str.maketrans('०१२३४५६७८९', '0123456789')


def extract_numbers(text):
    text = str(text).translate(_DIGIT_TRANSLATION)
    matches = re.findall(r'(?:₹|INR|Rs\.?\s*)?\s*\d[\d,]*(?:\.\d+)?\s*%?', text, re.IGNORECASE)
    return [re.sub(r'\s+', '', item).replace(',', '').upper().replace('RS.', 'RS') for item in matches]


def _memo_text(value):
    if isinstance(value, dict):
        return ' '.join(_memo_text(item) for item in value.values())
    if isinstance(value, list):
        return ' '.join(_memo_text(item) for item in value)
    return str(value) if isinstance(value, str) else ''


def check_number_preservation(english_memo, translated_memo):
    expected = extract_numbers(_memo_text(english_memo))
    actual = extract_numbers(_memo_text(translated_memo))
    missing = list(expected)
    for number in actual:
        if number in missing:
            missing.remove(number)
    return {'numbers_preserved': not missing, 'missing': missing}


def _translate_value(client, value, target_lang):
    if isinstance(value, dict):
        return {key: _translate_value(client, child, target_lang) for key, child in value.items()}
    if isinstance(value, list):
        return [_translate_value(client, child, target_lang) for child in value]
    return client.translate(value, 'en-IN', target_lang) if isinstance(value, str) else value


def localize_memo(application_id, target_lang):
    if target_lang not in LANGUAGES or target_lang == 'en-IN':
        raise ValueError('Unsupported target language.')
    memo = get_latest_memo(application_id)
    client = SarvamClient()
    translated = _translate_value(client, memo, target_lang)
    fidelity = check_number_preservation(memo, translated)
    if not fidelity['numbers_preserved']:
        translated = _translate_value(client, memo, target_lang)
        fidelity = check_number_preservation(memo, translated)
    if not fidelity['numbers_preserved']:
        logger.warning('Number fidelity failed for application %s and language %s', application_id, target_lang)
        result = {'memo': memo, 'language': 'en-IN', 'warning': True, 'fidelity': fidelity}
    else:
        result = {'memo': translated, 'language': target_lang, 'warning': False, 'fidelity': fidelity}
    return result


def save_localized_memo(application_id, user_id, audience, result):
    AIMemo.objects.create(
        application_id=application_id, audience=audience, language=result['language'],
        memo=result['memo'], fidelity=result['fidelity'],
        model_name=SarvamClient.TRANSLATE_MODEL, retrieved_chunk_ids=[],
    )
    return result


def get_latest_memo(application_id):
    memo = AIMemo.objects.filter(
        application_id=application_id, language='en-IN',
    ).order_by('-created_at').first()
    if memo is None:
        raise LookupError('No explanation has been generated for this application.')
    return memo.memo


def generate_and_save(application_id, user_id, audience):
    memo = generate_memo(application_id, audience)
    AIMemo.objects.create(
        application_id=application_id, audience=audience, language='en-IN',
        memo=memo, fidelity={'numbers_preserved': True, 'missing': []},
        model_name=getattr(settings, 'GEMINI_MODEL', 'gemini-2.5-flash'),
        retrieved_chunk_ids=[item['clause_id'] for item in memo.get('policy_citations', [])],
    )
    return memo


def synthesize_cached(application_id, language, text):
    cached = AIAudioCache.objects.filter(application_id=application_id, language=language).first()
    if cached:
        return bytes(cached.audio)
    audio = SarvamClient().synthesize(text, language)
    try:
        AIAudioCache.objects.create(application_id=application_id, language=language, audio=audio)
    except IntegrityError:
        cached = AIAudioCache.objects.get(application_id=application_id, language=language)
        return bytes(cached.audio)
    return audio


def audit_ai_request(user_id, endpoint, language, application_id, request_summary,
                     response_summary, latency_ms, status):
    return AIAuditLog.objects.create(
        user_id=user_id, endpoint=endpoint, language=language or '',
        application_id=application_id, request_summary=request_summary,
        response_summary=response_summary, latency_ms=max(0, int(latency_ms)),
        status=status,
    )


def rate_limit_ai_request(user_id, bucket='default', limit=20):
    key = f'ai:{bucket}:{user_id}'
    count = cache.get(key, 0)
    if count >= limit:
        return False
    cache.set(key, count + 1, 60)
    return True
