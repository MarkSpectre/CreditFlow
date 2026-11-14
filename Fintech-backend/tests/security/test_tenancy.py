"""Cross-tenant / cross-role regression tests (CREDIT-SAVING RULES, part 8)."""
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from analytics.models import LoanApplication
from authentication.models import Bank, Profile

PUBLIC_ROUTES = ['/api/auth/owner/signup/', '/api/auth/owner/login/',
                 '/api/auth/underwriter/login/', '/api/auth/bank-admin/login/',
                 '/api/auth/platform-admin/login/', '/api/auth/owner/google/']
PROTECTED_ROUTES = ['/api/auth/me/', '/api/user/profile/', '/api/applications/',
                    '/api/applications/stats/', '/api/audit-logs/', '/api/policy/',
                    '/api/model/info/', '/api/notifications/', '/api/saved-filters/',
                    '/api/analytics/overview/', '/api/analytics/score/',
                    '/api/analytics/transactions/', '/api/analytics/settings/',
                    '/api/analytics/reporting/', '/api/officer/policy-assistant',
                    '/api/owner/assistant', '/api/banks/public/']


class TenancyTests(TestCase):
    def setUp(self):
        self.bank_a = Bank.objects.create(name='Bank A', code='BA')
        self.bank_b = Bank.objects.create(name='Bank B', code='BB')
        self.owner_a = self._user('owner-a@example.com', 'BUSINESS_OWNER')
        self.owner_b = self._user('owner-b@example.com', 'BUSINESS_OWNER')
        self.uw_a = self._user('uw-a@example.com', 'SENIOR_UNDERWRITER', self.bank_a)
        self.admin_a = self._user('admin-a@example.com', 'BANK_ADMIN', self.bank_a)
        self.platform = self._user('platform@example.com', 'PLATFORM_ADMIN')
        self.app_b = self._application(self.owner_b, self.bank_b)

    def _user(self, email, role, bank=None):
        user = User.objects.create_user(email, email=email, password='Strong-password-123!')
        Profile.objects.create(user=user, role=role, bank=bank)
        return user

    def _application(self, owner, bank):
        return LoanApplication.objects.create(
            user=owner, bank=bank, requested_amount=100000, loan_purpose='Working capital',
            tenure_months=12, monthly_income=20000,
        )

    def _client(self, user=None):
        client = APIClient()
        if user is not None:
            client.force_authenticate(user)
        return client

    def test_owner_cannot_read_another_owners_application(self):
        response = self._client(self.owner_a).get(f'/api/applications/{self.app_b.id}/')
        self.assertEqual(response.status_code, 404)

    def test_underwriter_gets_404_for_other_bank_application(self):
        response = self._client(self.uw_a).get(f'/api/applications/{self.app_b.id}/')
        self.assertEqual(response.status_code, 404)

    def test_bank_admin_cannot_post_a_decision(self):
        response = self._client(self.admin_a).post(
            f'/api/applications/{self.app_b.id}/decision/', {'action': 'APPROVE'}, format='json')
        self.assertEqual(response.status_code, 403)

    def test_platform_admin_forbidden_on_applicant_endpoints(self):
        client = self._client(self.platform)
        for route in ('/api/applications/', f'/api/applications/{self.app_b.id}/',
                      '/api/analytics/overview/', '/api/analytics/reporting/'):
            with self.subTest(route=route):
                self.assertEqual(client.get(route).status_code, 403)

    def test_anonymous_gets_401_on_every_protected_route(self):
        client = self._client()
        for route in PROTECTED_ROUTES:
            with self.subTest(route=route):
                self.assertEqual(client.get(route).status_code, 401)

    def test_public_routes_are_not_permission_blocked(self):
        client = self._client()
        for route in PUBLIC_ROUTES:
            with self.subTest(route=route):
                self.assertNotEqual(client.post(route, {}, format='json').status_code, 403)
