import os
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


INVALID_CREDENTIALS = {'error': 'Invalid credentials'}
_DUMMY_PASSWORD_HASH = (
    'pbkdf2_sha256$720000$dummy$'
    'f8a5c4d2a4b8c2f4d0b1a0d8c6f5e3b2a1c9d8e7f6a5b4c3d2e1f0a9b8c7d6e5'
)


def _email(value):
    return (value or '').strip().lower()


def _credentials_response():
    return Response(INVALID_CREDENTIALS, status=status.HTTP_401_UNAUTHORIZED)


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
        if not email or not password or User.objects.filter(email__iexact=email).exists():
            return Response({'error': 'Unable to create account'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(password)
        except ValidationError:
            return Response({'error': 'Invalid password'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            with transaction.atomic():
                user = User.objects.create_user(username=email, email=email, password=password)
                Profile.objects.create(user=user, role='BUSINESS_OWNER')
        except IntegrityError:
            return Response({'error': 'Unable to create account'}, status=status.HTTP_400_BAD_REQUEST)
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
        user = authenticate_portal_user(
            email,
            request.data.get('password'),
            {'BUSINESS_OWNER'},
        )
        audit_auth_event('owner_login', user or email, request, bool(user))
        return build_auth_response(user) if user else _credentials_response()


class StaffLoginView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'staff_auth'
    roles = set()
    require_bank = True

    def post(self, request):
        email = _email(request.data.get('email') or request.data.get('username'))
        user = authenticate_portal_user(
            email,
            request.data.get('password'),
            self.roles,
            require_bank=self.require_bank,
        )
        audit_auth_event('staff_login', user or email, request, bool(user))
        return build_auth_response(user) if user else _credentials_response()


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
        try:
            claims = id_token.verify_oauth2_token(
                credential,
                Request(),
                os.getenv('GOOGLE_CLIENT_ID'),
            )
        except (ValueError, TypeError):
            audit_auth_event('owner_google_login', _email(claims.get('email') if 'claims' in locals() else ''), request, False)
            return _credentials_response()
        if not claims.get('email_verified'):
            audit_auth_event('owner_google_login', _email(claims.get('email')), request, False)
            return _credentials_response()

        email = _email(claims.get('email'))
        user = _find_user(email)
        if user:
            if user.profile.role != 'BUSINESS_OWNER':
                audit_auth_event('owner_google_login', user, request, False)
                return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)
            if user.is_active:
                audit_auth_event('owner_google_login', user, request, True)
                return build_auth_response(user)
            audit_auth_event('owner_google_login', user, request, False)
            return _credentials_response()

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
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)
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
            return Response({'error': 'Invalid credentials'}, status=status.HTTP_401_UNAUTHORIZED)


class LogoutView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        if not _csrf_header_ok(request):
            return Response({'error': 'Forbidden'}, status=status.HTTP_403_FORBIDDEN)
        raw_token = request.COOKIES.get('refresh_token')
        try:
            if raw_token:
                RefreshToken(raw_token).blacklist()
            response = Response(status=status.HTTP_204_NO_CONTENT)
            clear_refresh_cookie(response)
            audit_auth_event('logout', '', request, True)
            return response
        except TokenError:
            response = Response({'error': 'Invalid credentials'}, status=status.HTTP_401_UNAUTHORIZED)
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
            return _credentials_response()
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
