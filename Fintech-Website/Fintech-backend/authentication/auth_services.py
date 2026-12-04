from datetime import timedelta
import os

from django.contrib.auth.hashers import check_password
from django.utils import timezone
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)

from .models import get_user_bank


def _refresh_lifetime(user):
    return (
        timedelta(days=7)
        if user.profile.role == 'BUSINESS_OWNER'
        else timedelta(hours=12)
    )


def user_payload(user):
    from analytics.models import BusinessProfile

    profile = user.profile
    bank = get_user_bank(user)
    business = BusinessProfile.objects.filter(user=user).only('onboarding_completed').first()
    return {
        'id': user.id,
        'name': user.get_full_name() or user.email.split('@')[0],
        'email': user.email,
        'role': profile.role,
        'bank': {'id': bank.id, 'name': bank.name} if bank else None,
        'must_change_password': profile.must_change_password,
        'onboarding_completed': bool(getattr(business, 'onboarding_completed', False)),
    }


def build_auth_response(user):
    refresh = RefreshToken.for_user(user)
    refresh.set_exp(lifetime=_refresh_lifetime(user))
    response = Response({
        'access': str(refresh.access_token),
        'user': user_payload(user),
    })
    response.set_cookie(
        'refresh_token',
        str(refresh),
        max_age=int(_refresh_lifetime(user).total_seconds()),
        httponly=True,
        secure=os.getenv('COOKIE_SECURE', 'false').lower() == 'true',
        samesite='Lax',
        path='/api/auth/',
    )
    return response


def clear_refresh_cookie(response):
    response.delete_cookie('refresh_token', path='/api/auth/')


def audit_auth_event(event, user_or_email, request, success):
    from analytics.models import AuditLog

    email = (
        user_or_email.email if hasattr(user_or_email, 'email') else str(user_or_email or '')
    ).strip().lower()
    actor = user_or_email if hasattr(user_or_email, 'pk') else None
    AuditLog.objects.create(
        actor=actor,
        action=event,
        entity='AUTH',
        entity_id=email,
        after_json={'email': email, 'success': success},
        ip=request.META.get('REMOTE_ADDR') if request else None,
        bank=get_user_bank(actor) if actor else None,
    )


def blacklist_user_tokens(user):
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


def deactivate_user(user, actor):
    user.is_active = False
    user.save(update_fields=['is_active'])
    blacklist_user_tokens(user)
    audit_auth_event('user_deactivated', user, None, True)


def authenticate_portal_user(email, password, allowed_roles, require_bank=False):
    """Authenticate a portal user. Returns (user, reason_code); user is None on
    failure and reason_code explains why so the API can return a detailed error."""
    from django.contrib.auth.models import User

    user = User.objects.select_related('profile', 'profile__bank').filter(
        email__iexact=email,
    ).first()
    if not user:
        check_password(password or '', _DUMMY_PASSWORD_HASH)
        return None, 'NO_ACCOUNT'
    profile = getattr(user, 'profile', None)
    if not profile or profile.role not in allowed_roles:
        return None, 'WRONG_PORTAL'
    now = timezone.now()
    if profile.locked_until and profile.locked_until > now:
        return None, 'ACCOUNT_LOCKED'
    password_valid = user.check_password(password or '')
    if not password_valid:
        profile.failed_login_count += 1
        if profile.failed_login_count >= 5:
            profile.locked_until = now + timedelta(minutes=15)
        profile.save(update_fields=['failed_login_count', 'locked_until'])
        return None, 'WRONG_PASSWORD'
    if profile.must_change_password and profile.temp_password_expires_at and (
        profile.temp_password_expires_at <= now
    ):
        return None, 'TEMP_PASSWORD_EXPIRED'
    if not user.is_active:
        return None, 'ACCOUNT_INACTIVE'
    if require_bank and (not profile.bank or not profile.bank.is_active):
        return None, 'BANK_INACTIVE'
    profile.failed_login_count = 0
    profile.locked_until = None
    profile.save(update_fields=['failed_login_count', 'locked_until'])
    return user, None


_DUMMY_PASSWORD_HASH = (
    'pbkdf2_sha256$720000$dummy$'
    'f8a5c4d2a4b8c2f4d0b1a0d8c6f5e3b2a1c9d8e7f6a5b4c3d2e1f0a9b8c7d6e5'
)
