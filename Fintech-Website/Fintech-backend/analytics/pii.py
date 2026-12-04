"""PII masking shared by AI provider payloads and AI audit summaries."""
import re

_EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')
_GSTIN = re.compile(r'\b\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]{3}\b', re.IGNORECASE)
_PAN = re.compile(r'\b[A-Z]{5}\d{4}[A-Z]\b', re.IGNORECASE)
_PHONE = re.compile(r'(?<!\d)(?:\+?91[-\s]?)?[6-9]\d{9}(?!\d)')
_ACCOUNT = re.compile(r'\b\d{9,18}\b')

# Model output must never be allowed to set or change these credit fields.
PROTECTED_FIELDS = frozenset({
    'decision', 'decision_status', 'outcome', 'status', 'amount',
    'requested_amount', 'approved_amount', 'tenure', 'tenure_months',
    'interest', 'interest_rate', 'rate',
})


def mask_text(value):
    text = str(value)

    def keep_edges(match):
        value = match.group(0)
        return value[:2] + '*' * (len(value) - 5) + value[-3:]

    text = _GSTIN.sub(keep_edges, text)
    text = _PAN.sub('[PAN]', text)
    text = _EMAIL.sub('[email]', text)
    text = _PHONE.sub('[phone]', text)
    return _ACCOUNT.sub('[account]', text)


def mask_pii(value):
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, dict):
        return {key: mask_pii(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask_pii(item) for item in value]
    if isinstance(value, int) and not isinstance(value, bool) and len(str(abs(value))) >= 9:
        return '[account]'
    return value


def strip_decision_fields(value, allow=()):
    """Recursively drop credit-decision fields from untrusted model output."""
    allowed = {str(name).lower() for name in allow}
    if isinstance(value, dict):
        return {
            key: strip_decision_fields(item, allow)
            for key, item in value.items()
            if str(key).lower() not in PROTECTED_FIELDS or str(key).lower() in allowed
        }
    if isinstance(value, list):
        return [strip_decision_fields(item, allow) for item in value]
    return value
