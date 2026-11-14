from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from authentication.models import Bank, BankSettings, Profile
from analytics.models import BusinessProfile, LoanApplication
from analytics.state_machine import InvalidTransitionError, transition

def _mk(bank=None, status='UNDER_REVIEW', amt=50000, e='u1@x.com'):
    u = User.objects.create_user(e, email=e)
    BusinessProfile.objects.create(user=u)
    return LoanApplication.objects.create(
        user=u, bank=bank, requested_amount=amt, loan_purpose='WC',
        tenure_months=12, monthly_income=20000, risk_tier='Tier B', status=status,
    )

class DecisionGuardTests(TestCase):
    def setUp(self):
        self.bank = Bank.objects.create(name='B1', code='B1')
        BankSettings.objects.create(bank=self.bank, junior_approval_limit=100000)
        self.snr = User.objects.create_user('s@x.com', email='s@x.com')
        Profile.objects.create(user=self.snr, role='SENIOR_UNDERWRITER', bank=self.bank)
        self.jnr = User.objects.create_user('j@x.com', email='j@x.com')
        Profile.objects.create(user=self.jnr, role='JUNIOR_UNDERWRITER', bank=self.bank)
        self.app = _mk(self.bank, 'UNDER_REVIEW', 150000, 'app@x.com')
        self.client = APIClient()

    def test_invalid_transition_rejected(self):
        a = _mk(self.bank, 'DISBURSED', 10000, 'disb@x.com')
        with self.assertRaises(InvalidTransitionError):
            transition(a, 'APPROVED', self.snr)

    def test_stale_version_returns_409(self):
        self.client.force_authenticate(self.snr)
        r = self.client.post(f'/api/applications/{self.app.pk}/decision/',
                             {'action': 'APPROVE', 'approved_amount': 50000, 'version': 999})
        self.assertEqual(r.status_code, 409)

    def test_junior_above_limit_is_escalated(self):
        self.client.force_authenticate(self.jnr)
        r = self.client.post(f'/api/applications/{self.app.pk}/decision/',
                             {'action': 'APPROVE', 'approved_amount': 130000, 'version': 0})
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, 'ESCALATED')

    def test_same_user_cannot_do_both_approvals(self):
        self.client.force_authenticate(self.snr)
        r = self.client.post(f'/api/applications/{self.app.pk}/decision/',
                             {'action': 'APPROVE', 'approved_amount': 130000, 'version': 0})
        self.assertEqual(r.status_code, 200)
        self.app.refresh_from_db()
        r2 = self.client.post(f'/api/applications/{self.app.pk}/decision/',
                              {'action': 'SECOND_APPROVE', 'version': self.app.version})
        self.assertEqual(r2.status_code, 403)
