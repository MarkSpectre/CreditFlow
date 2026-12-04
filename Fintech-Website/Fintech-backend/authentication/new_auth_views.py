import os
from django.conf import settings as django_settings
from django.utils import timezone

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from google.auth.transport.requests import Request
from google.oauth2 import id_token
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .auth_services import (
    audit_auth_event,
    authenticate_portal_user,
    blacklist_user_tokens,
    build_auth_response,
    clear_refresh_cookie,
    user_payload,
)
from .models import Profile


def _auth_error(code, message, http_status):
    """Detailed auth error so the user can act on it: {'error': {code, message}}."""
    return Response({'error': {'code': code, 'message': message}}, status=http_status)


def _credentials_response(reason='INVALID_CREDENTIALS'):
    messages = {
        'NO_ACCOUNT': (
            'No account found with this email for this portal. '
            'Check the email address or create an account.'),
        'WRONG_PORTAL': (
            'This account exists but is not registered for this portal. '
            'Use the correct login page for your role.'),
        'ACCOUNT_LOCKED': (
            'Too many failed sign-in attempts. The account is locked for 15 minutes — '
            'try again later or use "Continue with Google".'),
        'WRONG_PASSWORD': 'Incorrect password. Try again or reset your password.',
        'TEMP_PASSWORD_EXPIRED': (
            'Your temporary password has expired. Ask the admin who created your '
            'account to resend the credentials.'),
        'ACCOUNT_INACTIVE': 'This account has been deactivated. Contact the platform team.',
        'BANK_INACTIVE': 'Your bank is currently inactive. Contact the platform team.',
    }
    return _auth_error(reason, messages.get(reason, 'Invalid credentials.'), status.HTTP_401_UNAUTHORIZED)


def _email(value):
    return (value or '').strip().lower()


def _find_user(email):
    return User.objects.select_related('profile', 'profile__bank').filter(
        email__iexact=email,
    ).first()


class OwnerSignupView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'owner_auth'

    def post(self, request):
        email = _email(request.data.get('email'))
        password = request.data.get('password') or ''
        if not email or not password:
            return _auth_error(
                'EMAIL_PASSWORD_REQUIRED',
                'Enter both a business email and a password.',
                status.HTTP_400_BAD_REQUEST)
        if User.objects.filter(email__iexact=email).exists():
            return _auth_error(
                'EMAIL_EXISTS',
                'An account with this email already exists. Sign in instead '
                '(or use "Continue with Google").',
                status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(password)
        except ValidationError as exc:
            return _auth_error(
                'WEAK_PASSWORD',
                'Password rejected: ' + ' '.join(exc.messages),
                status.HTTP_400_BAD_REQUEST)
        try:
            with transaction.atomic():
                user = User.objects.create_user(username=email, email=email, password=password)
                Profile.objects.create(user=user, role='BUSINESS_OWNER')
        except IntegrityError:
            return _auth_error(
                'EMAIL_EXISTS',
                'An account with this email already exists. Sign in instead.',
                status.HTTP_400_BAD_REQUEST)
        audit_auth_event('owner_signup', user, request, True)
        response = build_auth_response(user)
        response.status_code = status.HTTP_201_CREATED
        return response


class OwnerLoginView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'owner_auth'

    def post(self, request):
        email = _email(request.data.get('email') or request.data.get('username'))
        user, reason = authenticate_portal_user(
            email,
            request.data.get('password'),
            {'BUSINESS_OWNER'},
        )
        audit_auth_event('owner_login', user or email, request, bool(user))
        return build_auth_response(user) if user else _credentials_response(reason)


class StaffLoginView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'staff_auth'
    roles = set()
    require_bank = True

    def post(self, request):
        email = _email(request.data.get('email') or request.data.get('username'))
        user, reason = authenticate_portal_user(
            email,
            request.data.get('password'),
            self.roles,
            require_bank=self.require_bank,
        )
        audit_auth_event('staff_login', user or email, request, bool(user))
        return build_auth_response(user) if user else _credentials_response(reason)


class UnderwriterLoginView(StaffLoginView):
    roles = {'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER'}


class BankAdminLoginView(StaffLoginView):
    roles = {'BANK_ADMIN'}


class PlatformAdminLoginView(StaffLoginView):
    roles = {'PLATFORM_ADMIN'}
    require_bank = False


class OwnerGoogleLoginView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'owner_auth'

    def post(self, request):
        credential = request.data.get('credential')
        client_id = (getattr(django_settings, 'GOOGLE_CLIENT_ID', '') or '').strip()
        if not client_id:
            audit_auth_event('owner_google_login', '', request, False)
            return _auth_error(
                'GOOGLE_NOT_CONFIGURED',
                'Google sign-in is temporarily unavailable (server not configured). '
                'Use email and password instead.',
                status.HTTP_503_SERVICE_UNAVAILABLE)
        if not credential:
            return _auth_error(
                'GOOGLE_CREDENTIAL_MISSING',
                'Google did not return a sign-in token. Please try again.',
                status.HTTP_400_BAD_REQUEST)
        try:
            claims = id_token.verify_oauth2_token(credential, Request(), client_id)
        except ValueError as exc:
            audit_auth_event('owner_google_login', '', request, False)
            return _auth_error(
                'GOOGLE_TOKEN_INVALID',
                'Google could not verify this sign-in '
                f'({exc or "invalid token"}). Close the popup and try again, '
                'or use email and password.',
                status.HTTP_401_UNAUTHORIZED)
        if not claims.get('email_verified'):
            audit_auth_event('owner_google_login', _email(claims.get('email')), request, False)
            return _auth_error(
                'GOOGLE_NOT_VERIFIED',
                'Your Google email address is not verified. Verify it in your '
                'Google account settings, then try again.',
                status.HTTP_403_FORBIDDEN)

        email = _email(claims.get('email'))
        user = _find_user(email)
        if user:
            if user.profile.role != 'BUSINESS_OWNER':
                audit_auth_event('owner_google_login', user, request, False)
                return _auth_error(
                    'WRONG_PORTAL',
                    'This Google account is linked to a staff account. '
                    'Use your staff portal login instead.',
                    status.HTTP_403_FORBIDDEN)
            if user.is_active:
                audit_auth_event('owner_google_login', user, request, True)
                return build_auth_response(user)
            audit_auth_event('owner_google_login', user, request, False)
            return _credentials_response('ACCOUNT_INACTIVE')

        user = User.objects.create(
            username=email,
            email=email,
            first_name=claims.get('given_name', ''),
            last_name=claims.get('family_name', ''),
        )
        user.set_unusable_password()
        user.save(update_fields=['password'])
        Profile.objects.create(user=user, role='BUSINESS_OWNER')
        audit_auth_event('owner_google_login', user, request, True)
        return build_auth_response(user)


def _csrf_header_ok(request):
    return request.headers.get('X-Requested-With') == 'XMLHttpRequest'


class RefreshView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        if not _csrf_header_ok(request):
            return _auth_error(
                'CSRF_REQUIRED',
                'Request blocked: missing anti-CSRF header.',
                status.HTTP_403_FORBIDDEN)
        raw_token = request.COOKIES.get('refresh_token')
        try:
            old_refresh = RefreshToken(raw_token)
            user = User.objects.select_related('profile', 'profile__bank').get(
                pk=old_refresh['user_id'],
            )
            profile = user.profile
            if not user.is_active or (
                profile.role in {'BANK_ADMIN', 'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER'}
                and (not profile.bank or not profile.bank.is_active)
            ):
                raise TokenError('Inactive account')
            old_refresh.blacklist()
            response = build_auth_response(user)
            audit_auth_event('refresh', user, request, True)
            return response
        except (TokenError, User.DoesNotExist, KeyError, TypeError):
            audit_auth_event('refresh', '', request, False)
            return _auth_error(
                'SESSION_EXPIRED',
                'Your session has expired or is no longer valid. Please sign in again.',
                status.HTTP_401_UNAUTHORIZED)


class LogoutView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        if not _csrf_header_ok(request):
            return _auth_error(
                'CSRF_REQUIRED',
                'Request blocked: missing anti-CSRF header.',
                status.HTTP_403_FORBIDDEN)
        raw_token = request.COOKIES.get('refresh_token')
        try:
            if raw_token:
                RefreshToken(raw_token).blacklist()
            response = Response(status=status.HTTP_204_NO_CONTENT)
            clear_refresh_cookie(response)
            audit_auth_event('logout', '', request, True)
            return response
        except TokenError:
            response = _auth_error(
                'SESSION_EXPIRED',
                'Your session has expired. Please sign in again.',
                status.HTTP_401_UNAUTHORIZED)
            clear_refresh_cookie(response)
            audit_auth_event('logout', '', request, False)
            return response


class MeView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({'user': user_payload(request.user)})


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        current_password = request.data.get('current_password') or ''
        new_password = request.data.get('new_password') or ''
        user = request.user
        if not user.check_password(current_password):
            audit_auth_event('change_password', user, request, False)
            return _credentials_response('WRONG_PASSWORD')
        if not new_password or new_password == current_password:
            return Response({'error': 'New password must be different'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(new_password, user)
        except ValidationError as exc:
            return Response({'error': exc.messages}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            user.set_password(new_password)
            user.save(update_fields=['password'])
            profile = user.profile
            profile.must_change_password = False
            profile.temp_password_expires_at = None
            profile.save(update_fields=['must_change_password', 'temp_password_expires_at'])
            blacklist_user_tokens(user)
        audit_auth_event('change_password', user, request, True)
        return build_auth_response(user)
