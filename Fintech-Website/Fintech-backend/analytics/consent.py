"""Consent helpers used by the API and by background tasks."""
from .models import ConsentRecord

CURRENT_VERSION = '1.0'
REQUIRED_PURPOSES = tuple(dict(ConsentRecord.PURPOSE_CHOICES))


def has_consent(user, purpose):
    return ConsentRecord.objects.filter(
        user=user, purpose=purpose, version=CURRENT_VERSION,
    ).exists()
