from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from authentication.models import Bank, Profile
from .models import AuditLog, LoanApplication, Decision, BusinessProfile
from .decisions import ApplicationDecisionView


class DecisionRulesTests(TestCase):
    def setUp(self):
        self.bank = Bank.objects.create(name='Decision Bank', code='DB')
        self.user = User.objects.create_user('senior@example.com', email='senior@example.com')
        Profile.objects.create(user=self.user, role='SENIOR_UNDERWRITER', bank=self.bank)
        applicant = User.objects.create_user('borrower@example.com', email='borrower@example.com')
        BusinessProfile.objects.create(user=applicant)
        self.application = LoanApplication.objects.create(
            user=applicant, bank=self.bank, requested_amount=150000, loan_purpose='Working capital',
            tenure_months=36, monthly_income=50000, risk_tier='Tier B - Moderate Risk',
        )
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(self.user).access_token}')

    def test_approval_uses_tier_rate_and_creates_audit(self):
        response = self.client.post(f'/api/applications/{self.application.pk}/decision/', {
            'action': 'APPROVE', 'approved_amount': 50000, 'tenure_months': 24,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, 'APPROVED')
        self.assertEqual(Decimal(str(self.application.interest_rate)), Decimal('12.5'))
        self.assertEqual(Decision.objects.count(), 1)
        self.assertEqual(AuditLog.objects.count(), 1)

    def test_amount_above_threshold_waits_for_checker(self):
        response = self.client.post(f'/api/applications/{self.application.pk}/decision/', {
            'action': 'APPROVE', 'approved_amount': 120000, 'tenure_months': 36,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, 'PENDING_SECOND_APPROVAL')
        self.assertTrue(response.data['requires_second_approval'])

    def test_rejection_requires_reason_and_note(self):
        response = self.client.post(f'/api/applications/{self.application.pk}/decision/', {
            'action': 'REJECT', 'reason_codes': [],
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_emi_calculation(self):
        self.assertEqual(ApplicationDecisionView._emi(Decimal('100000'), Decimal('12'), 12), Decimal('8884.88'))
