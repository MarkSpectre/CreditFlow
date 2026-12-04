from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import path
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.test import APIClient
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from authentication.models import Bank, Profile
from core.urls import urlpatterns as _core_urlpatterns


class RoleBankConstraintTests(TestCase):
    def test_bank_admin_requires_bank(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Profile.objects.create(user=User.objects.create_user('admin'), role='BANK_ADMIN')

    def test_business_owner_rejects_bank(self):
        bank = Bank.objects.create(name='Test Bank', code='TEST')
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Profile.objects.create(
                    user=User.objects.create_user('owner'), role='BUSINESS_OWNER', bank=bank
                )


class AuthRoleEndpointTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_owner_signup_ignores_role(self):
        response = self.client.post('/api/auth/owner/signup/', {
            'email': 'OWNER@Example.com', 'password': 'Strong-password-123!',
            'role': 'PLATFORM_ADMIN',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Profile.objects.get().role, 'BUSINESS_OWNER')

    def test_owner_cannot_use_staff_logins(self):
        User.objects.create_user(
            'owner@example.com', email='owner@example.com', password='Strong-password-123!'
        )
        Profile.objects.create(user=User.objects.get(), role='BUSINESS_OWNER')
        responses = [
            self.client.post(path, {'email': 'owner@example.com', 'password': 'Strong-password-123!'})
            for path in ('/api/auth/underwriter/login/', '/api/auth/bank-admin/login/',
                         '/api/auth/platform-admin/login/')
        ]
        self.assertEqual({response.status_code for response in responses}, {401})
        self.assertEqual(
            {response.json()['error']['code'] for response in responses}, {'WRONG_PORTAL'})

    def test_underwriter_cannot_use_owner_login(self):
        user = User.objects.create_user('underwriter@example.com', password='Strong-password-123!')
        Profile.objects.create(user=user, role='SENIOR_UNDERWRITER', bank=Bank.objects.create(
            name='Staff Bank', code='STAFF'))
        response = self.client.post('/api/auth/owner/login/', {
            'email': user.email, 'password': 'Strong-password-123!',
        })
        self.assertEqual(response.status_code, 401)

    @patch('authentication.new_auth_views.id_token.verify_oauth2_token')
    def test_google_underwriter_is_forbidden_without_tokens(self, verify):
        user = User.objects.create_user('staff@example.com')
        Profile.objects.create(user=user, role='SENIOR_UNDERWRITER', bank=Bank.objects.create(
            name='Google Bank', code='GOOG'))
        verify.return_value = {'email': user.email, 'email_verified': True}
        response = self.client.post('/api/auth/owner/google/', {'credential': 'token'})
        self.assertEqual(response.status_code, 403)
        self.assertNotIn(b'access', response.content)


class AuthLockoutAndSessionTests(TestCase):
    EMAIL = 'owner@example.com'
    PASSWORD = 'Strong-password-123!'

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(self.EMAIL, email=self.EMAIL, password=self.PASSWORD)
        Profile.objects.create(user=self.user, role='BUSINESS_OWNER')

    def _login(self, password):
        return self.client.post('/api/auth/owner/login/', {'email': self.EMAIL, 'password': password})

    def test_five_failures_lock_account(self):
        for _ in range(5):
            self.assertEqual(self._login('wrong-password').status_code, 401)
        self.user.profile.refresh_from_db()
        self.assertIsNotNone(self.user.profile.locked_until)
        response = self._login(self.PASSWORD)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['error']['code'], 'ACCOUNT_LOCKED')

    def test_refresh_requires_csrf_header(self):
        self.assertEqual(self.client.post('/api/auth/refresh/').status_code, 403)

    def test_logout_blacklists_refresh(self):
        login = self._login(self.PASSWORD)
        self.assertEqual(login.status_code, 200)
        token = login.cookies['refresh_token'].value
        self.assertEqual(
            self.client.post('/api/auth/logout/', HTTP_X_REQUESTED_WITH='XMLHttpRequest').status_code,
            204,
        )
        self.client.cookies['refresh_token'] = token
        response = self.client.post('/api/auth/refresh/', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(response.status_code, 401)


class _GateProbeView(APIView):
    """Authenticated endpoint relying on the project's default auth class."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({'ok': True})


urlpatterns = [path('api/gate-probe/', _GateProbeView.as_view())] + _core_urlpatterns


class TempPasswordAndGateTests(TestCase):
    EMAIL = 'staff@example.com'
    PASSWORD = 'Strong-password-123!'
    NEW_PASSWORD = 'Brand-new-passphrase-9!'

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(self.EMAIL, email=self.EMAIL, password=self.PASSWORD)
        self.profile = Profile.objects.create(user=self.user, role='BUSINESS_OWNER')

    def _login(self):
        return self.client.post('/api/auth/owner/login/', {'email': self.EMAIL, 'password': self.PASSWORD})

    def test_expired_temp_password_names_the_problem(self):
        self.profile.must_change_password = True
        self.profile.temp_password_expires_at = timezone.now() - timedelta(minutes=1)
        self.profile.save(update_fields=['must_change_password', 'temp_password_expires_at'])
        response = self._login()
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['error']['code'], 'TEMP_PASSWORD_EXPIRED')

    @override_settings(ROOT_URLCONF='tests.security.test_auth_roles')
    def test_password_change_gate(self):
        self.profile.must_change_password = True
        self.profile.save(update_fields=['must_change_password'])
        access = str(RefreshToken.for_user(self.user).access_token)
        auth = {'HTTP_AUTHORIZATION': f'Bearer {access}'}
        blocked = self.client.get('/api/gate-probe/', **auth)
        self.assertEqual(blocked.status_code, 403)
        self.assertEqual(blocked.json()['code'], 'PASSWORD_CHANGE_REQUIRED')
        self.assertEqual(self.client.get('/api/auth/me/', **auth).status_code, 200)
        self.assertEqual(
            self.client.post('/api/auth/logout/', HTTP_X_REQUESTED_WITH='XMLHttpRequest').status_code,
            204,
        )

    def test_change_password_blacklists_old_refresh(self):
        self.profile.must_change_password = True
        self.profile.save(update_fields=['must_change_password'])
        login = self._login()
        self.assertEqual(login.status_code, 200)
        old_refresh = login.cookies['refresh_token'].value
        response = self.client.post(
            '/api/auth/change-password/',
            {'current_password': self.PASSWORD, 'new_password': self.NEW_PASSWORD},
            HTTP_AUTHORIZATION=f"Bearer {login.json()['access']}",
        )
        self.assertEqual(response.status_code, 200)
        self.client.cookies['refresh_token'] = old_refresh
        refresh = self.client.post('/api/auth/refresh/', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(refresh.status_code, 401)

    def test_command_refuses_third_platform_admin(self):
        for index in range(2):
            admin = User.objects.create_user(f'pa{index}@example.com', email=f'pa{index}@example.com')
            Profile.objects.create(user=admin, role='PLATFORM_ADMIN')
        with self.assertRaises(CommandError):
            call_command('create_platform_admin', email='pa3@example.com', name='Third')


class PortalAdminScopeTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def _make_user(self, email, role, bank=None):
        user = User.objects.create_user(email, email=email)
        Profile.objects.create(user=user, role=role, bank=bank)
        return user

    def test_bank_admin_limit_and_reactivation(self):
        bank = Bank.objects.create(name='Limit Bank', code='LIM')
        self.client.force_authenticate(self._make_user('pa@example.com', 'PLATFORM_ADMIN'))
        url = f'/api/platform/banks/{bank.id}/admins/'
        for index in range(2):
            created = self.client.post(url, {'name': 'Admin', 'email': f'a{index}@example.com'}, format='json')
            self.assertEqual(created.status_code, 201)
        self.assertEqual(
            self.client.post(url, {'name': 'Admin', 'email': 'a2@example.com'}, format='json').status_code, 409
        )
        admin = Profile.objects.filter(bank=bank, role='BANK_ADMIN').first()
        self.assertEqual(
            self.client.patch(
                f'/api/platform/admins/{admin.user_id}/', {'is_active': False}, format='json'
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(url, {'name': 'Admin', 'email': 'a3@example.com'}, format='json').status_code, 201
        )

    def test_bank_admin_scope_isolation(self):
        bank_a = Bank.objects.create(name='Bank A', code='BA')
        bank_b = Bank.objects.create(name='Bank B', code='BB')
        self.client.force_authenticate(self._make_user('admina@example.com', 'BANK_ADMIN', bank=bank_a))
        staff_b = self._make_user('staffb@example.com', 'JUNIOR_UNDERWRITER', bank=bank_b)
        self.assertEqual(
            self.client.patch(f'/api/bank/staff/{staff_b.id}/', {'is_active': False}).status_code, 404
        )
        self.assertEqual(
            self.client.post(
                '/api/bank/staff/', {'name': 'X', 'email': 'x@example.com', 'role': 'BANK_ADMIN'}
            ).status_code,
            400,
        )

    def test_owner_forbidden_on_admin_portals(self):
        self.client.force_authenticate(self._make_user('owner@example.com', 'BUSINESS_OWNER'))
        self.assertEqual(self.client.get('/api/bank/staff/').status_code, 403)
        self.assertEqual(self.client.get('/api/platform/banks/').status_code, 403)
