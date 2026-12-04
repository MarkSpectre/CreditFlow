from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from authentication.models import Profile
from .explanation_service import check_number_preservation, _validate_memo
from .models import AIAuditLog, AIMemo, BusinessProfile, CreditScore, LoanApplication
from .voice_service import parse_spoken_amount


class ExplanationServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='owner@example.com')
        Profile.objects.create(user=self.user, role='BUSINESS_OWNER')
        BusinessProfile.objects.create(user=self.user)
        self.application = LoanApplication.objects.create(
            user=self.user, requested_amount=500000, loan_purpose='Working capital',
            tenure_months=24, monthly_income=50000,
        )
        CreditScore.objects.create(
            application=self.application, score=700, model_version='XGBoost_v3.4_SHAP',
            tier='Tier B', shap_json=[{'feature': 'Revenue', 'impact': 18, 'value': '₹18,00,000'}],
        )
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(self.user).access_token}')

    def test_schema_validation_and_template_fallback(self):
        with patch('analytics.explanation_service._gemini_memo', side_effect=ValueError('bad json')):
            response = self.client.post(f'/api/applications/{self.application.pk}/explanation/', {}, format='json')
        self.assertEqual(response.status_code, 202)
        job = self.client.get(f"/api/jobs/{response.data['job_id']}/")
        self.assertEqual(job.status_code, 200)
        self.assertIn('decision_summary', job.data['result'])
        self.assertEqual(AIMemo.objects.filter(application=self.application).count(), 1)
        self.assertEqual(AIAuditLog.objects.filter(application=self.application).count(), 1)

    def test_number_preservation_normalizes_devanagari_digits(self):
        english = {'decision_summary': 'Score 700 and revenue ₹18,00,000.'}
        hindi = {'decision_summary': 'स्कोर ७०० और राजस्व ₹१८,००,०००।'}
        self.assertEqual(check_number_preservation(english, hindi), {'numbers_preserved': True, 'missing': []})

    def test_spoken_amounts(self):
        self.assertEqual(parse_spoken_amount('annual turnover 18 lakh'), 1800000)
        self.assertEqual(parse_spoken_amount('loan amount 2 crore'), 20000000)
        self.assertEqual(parse_spoken_amount('dedh lakh loan'), 150000)
        self.assertEqual(parse_spoken_amount('pachas hazaar'), 50000)
        self.assertEqual(parse_spoken_amount('पन्नास हजार'), 50000)
        self.assertEqual(parse_spoken_amount('दीड लाख'), 150000)

    def test_explanation_endpoint_does_not_change_score(self):
        before = CreditScore.objects.get(application=self.application).score
        with patch('analytics.explanation_service._gemini_memo', return_value={
            'decision_summary': 'Score is 700.', 'risk_factors': [],
            'improvement_tips': ['Maintain stable cash flow.'],
        }):
            self.client.post(f'/api/applications/{self.application.pk}/explanation/', {}, format='json')
        self.assertEqual(CreditScore.objects.get(application=self.application).score, before)

    def test_schema_rejects_extra_fields(self):
        with self.assertRaises(ValueError):
            _validate_memo({'decision_summary': '', 'risk_factors': [], 'improvement_tips': [], 'extra': 1})
