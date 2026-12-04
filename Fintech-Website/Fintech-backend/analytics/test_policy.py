from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from authentication.models import Profile
from .models import BusinessProfile, Decision, LoanApplication, ModelInfo, Policy


class PolicyModelTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username='admin@example.com')
        Profile.objects.create(user=self.admin, role='ADMIN')
        borrower = User.objects.create_user(username='borrower@example.com')
        BusinessProfile.objects.create(user=borrower)
        self.application = LoanApplication.objects.create(
            user=borrower, requested_amount=50000, loan_purpose='Working capital',
            tenure_months=24, monthly_income=20000, risk_tier='Tier B - Moderate Risk',
        )
        self.client = APIClient()
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(self.admin).access_token}',
        )

    def test_admin_can_publish_versioned_policy(self):
        response = self.client.post('/api/policy/', {
            'version': 'policy-test-1', 'min_score': 700, 'min_dscr': '1.20',
            'max_amount': '90000', 'sla_hours': 24, 'maker_checker_threshold': '75000',
            'tier_rules': {'B': {'rate': '11.5', 'max_amount': '90000'}},
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertTrue(Policy.objects.get(version='policy-test-1').is_active)

    def test_decision_records_active_policy_version(self):
        Policy.objects.create(
            version='policy-test-2', min_score=660, min_dscr=1, max_amount=100000,
            maker_checker_threshold=75000, tier_rules={'B': {'rate': '11.5'}},
            is_active=True, created_by=self.admin,
        )
        response = self.client.post(f'/api/applications/{self.application.pk}/decision/', {
            'action': 'APPROVE', 'approved_amount': 50000, 'tenure_months': 24,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decision.objects.get().policy_version, 'policy-test-2')
        self.application.refresh_from_db()
        self.assertEqual(Decimal(str(self.application.interest_rate)), Decimal('11.5'))

    def test_model_info_requires_active_admin_record(self):
        ModelInfo.objects.create(version='model-test', auc='0.9', ks='0.7', is_active=True)
        response = self.client.get('/api/model/info/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['model']['version'], 'model-test')
