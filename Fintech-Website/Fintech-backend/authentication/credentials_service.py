"""Temporary staff credential issuance shared by admin-facing endpoints."""
import secrets
import string
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from .auth_services import blacklist_user_tokens

TEMP_PASSWORD_LENGTH = 14
TEMP_PASSWORD_TTL = timedelta(hours=72)
_SYMBOLS = '!@#$%^&*()-_=+'
_PORTAL_URL_SETTINGS = {
    'UNDERWRITER': 'PORTAL_URL_UNDERWRITER',
    'BANK_ADMIN': 'PORTAL_URL_BANK_ADMIN',
}


def generate_temp_password(length=TEMP_PASSWORD_LENGTH):
    rng = secrets.SystemRandom()
    password = [
        rng.choice(string.ascii_uppercase),
        rng.choice(string.ascii_lowercase),
        rng.choice(string.digits),
        rng.choice(_SYMBOLS),
    ]
    alphabet = string.ascii_letters + string.digits + _SYMBOLS
    password += [rng.choice(alphabet) for _ in range(length - len(password))]
    rng.shuffle(password)
    return ''.join(password)


def _portal_login_url(portal):
    setting_name = _PORTAL_URL_SETTINGS.get(portal)
    return getattr(settings, setting_name, '') if setting_name else ''


def _send_temp_credentials_email(user, portal, password, expires_at):
    login_url = _portal_login_url(portal)
    body = (
        'A temporary password has been issued for your account.\n\n'
        f'Login URL: {login_url}\n'
        f'Username: {user.email}\n'
        f'Temporary password: {password}\n'
        f'Expires at: {timezone.localtime(expires_at).isoformat()}\n\n'
        'This password replaces any earlier temporary password — always use '
        'the most recent email you receive.\n'
        'For security, you must change this password at your first login.\n'
    )
    send_mail(
        'Your temporary password',
        body,
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        fail_silently=False,
    )


def issue_temp_credentials(user, portal):
    """Issue a temporary password, persist its state, and email the user.

    The email is sent inside the transaction so an SMTP failure raises and lets
    the caller roll back. The plaintext password is never logged or returned.
    """
    password = generate_temp_password()
    expires_at = timezone.now() + TEMP_PASSWORD_TTL
    profile = user.profile
    with transaction.atomic():
        user.set_password(password)
        user.save(update_fields=['password'])
        profile.must_change_password = True
        profile.temp_password_expires_at = expires_at
        profile.failed_login_count = 0
        profile.locked_until = None
        profile.save(update_fields=[
            'must_change_password',
            'temp_password_expires_at',
            'failed_login_count',
            'locked_until',
        ])
        blacklist_user_tokens(user)
        _send_temp_credentials_email(user, portal, password, expires_at)
