import re
import unicodedata

from .explanation_service import gemini_json, _mask_pii
from .ai_gateway import AIError


FIELD_NAMES = (
    'business_type', 'requested_loan_amount_inr', 'loan_purpose',
    'tenure_months', 'monthly_business_revenue_inr', 'existing_monthly_obligations_inr',
)

_NUMBER_WORDS = {
    'pachas': 50, 'पचास': 50, 'fifty': 50, 'pannas': 50, 'पन्नास': 50,
    'do': 2, 'दो': 2, 'two': 2, 'teen': 3, 'तीन': 3, 'three': 3,
    'paanch': 5, 'पाँच': 5, 'पाच': 5, 'five': 5, 'chaar': 4, 'चार': 4, 'four': 4,
    'chaubis': 24, 'चौबीस': 24, 'twenty four': 24,
}


def parse_spoken_amount(text):
    normalized = unicodedata.normalize('NFKC', str(text)).lower().replace(',', '').strip()
    if 'dedh lakh' in normalized or 'डेढ़ लाख' in normalized or 'दीड लाख' in normalized:
        return 150000
    match = re.search(r'(\d+(?:\.\d+)?)\s*(crore|करोड़|cr|lakh|लाख|lac|k|करोड|हजार|hazaar|thousand)?', normalized)
    if not match:
        if 'pachas hazaar' in normalized or 'पन्नास हजार' in normalized or 'pachas thousand' in normalized:
            return 50000
        words = sorted(_NUMBER_WORDS, key=len, reverse=True)
        for word in words:
            if word in normalized:
                amount = _NUMBER_WORDS[word]
                if 'lakh' in normalized or 'लाख' in normalized:
                    return amount * 100000
                if 'crore' in normalized or 'करोड़' in normalized:
                    return amount * 10000000
                if 'hazaar' in normalized or 'हजार' in normalized or 'thousand' in normalized:
                    return amount * 1000
                return amount
        return None
    amount = float(match.group(1))
    unit = match.group(2) or ''
    if unit in {'crore', 'करोड़', 'cr'}:
        amount *= 10000000
    elif unit in {'lakh', 'लाख', 'lac'}:
        amount *= 100000
    elif unit in {'हजार', 'hazaar', 'thousand'}:
        amount *= 1000
    elif unit == 'k':
        amount *= 1000
    return int(amount)


def _extract_fields(transcript):
    fields = {name: None for name in FIELD_NAMES}
    amount = parse_spoken_amount(transcript)
    if amount:
        fields['requested_loan_amount_inr'] = amount
    lower = transcript.lower()
    if any(term in lower for term in ('working capital', 'कार्यशील पूंजी', 'खेळत्या भांडवल')):
        fields['loan_purpose'] = 'Working Capital Expansion'
    if any(term in lower for term in ('equipment', 'उपकरण')):
        fields['loan_purpose'] = 'Equipment & Infrastructure Purchase'
    tenure = re.search(r'(\d+)\s*(?:months?|mahine|महीने|महिने)', lower)
    if not tenure:
        years = re.search(r'(\d+)\s*(?:years?|saal|साल|वर्ष)', lower)
        tenure = years
        if tenure:
            fields['tenure_months'] = int(tenure.group(1)) * 12
    elif tenure:
        fields['tenure_months'] = int(tenure.group(1))
    revenue = re.search(r'(?:monthly revenue|monthly income|मासिक कमाई|मासिक उत्पन्न)\s*(.+?)(?:\s+and\s+|\s+और\s+|$)', lower)
    if revenue:
        fields['monthly_business_revenue_inr'] = parse_spoken_amount(revenue.group(1))
    annual = re.search(r'(?:annual turnover|yearly turnover|वार्षिक टर्नओवर)\s*(.+?)(?:\s+and\s+|\s+और\s+|$)', lower)
    if annual:
        annual_amount = parse_spoken_amount(annual.group(1))
        if annual_amount:
            fields['monthly_business_revenue_inr'] = int(annual_amount / 12)
    obligations = re.search(r'(?:emi|obligations|किस्त|हप्ता)\s*(.+)$', lower)
    if obligations:
        fields['existing_monthly_obligations_inr'] = parse_spoken_amount(obligations.group(1))
    return fields


def extract_application_fields(transcript):
    # Gemini receives only the masked transcript; its result is constrained and never submitted automatically.
    masked = _mask_pii(transcript)
    fields = _extract_fields(masked)
    method = 'rules'
    try:
        result = gemini_json({
            'task': (
                'Extract only the real Loan.jsx application fields. Do not decide creditworthiness. '
                'Convert annual turnover to monthly business revenue. Map purpose and tenure to supplied options.'
            ),
            'transcript': masked,
            'schema': {name: 'value plus confidence 0-1' for name in FIELD_NAMES},
        }, allow_fields=FIELD_NAMES)
        if isinstance(result, dict):
            fields.update({key: result[key] for key in FIELD_NAMES if key in result})
            method = 'merged' if any(value is not None for value in fields.values()) else 'llm'
    except (ValueError, KeyError, TypeError, AIError):
        method = 'rules'
    confidence = {key: 0.4 if value is not None else 0.0 for key, value in fields.items()}
    details = {
        key: {'value': value, 'confidence': confidence[key], 'source_phrase': transcript[:120]}
        for key, value in fields.items()
    }
    return {'fields': fields, 'field_details': details, 'confidence': confidence, 'method': method}


def missing_fields(fields):
    return [name for name in FIELD_NAMES if fields.get(name) in (None, '')]
