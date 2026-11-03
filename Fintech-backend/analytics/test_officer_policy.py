from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from authentication.models import Profile

from .models import LoanApplication


class OfficerPolicyPermissionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='owner', password='pass')
        Profile.objects.create(user=self.owner, role='business_owner')
        self.officer = User.objects.create_user(username='officer', password='pass')
        Profile.objects.create(user=self.officer, role='loan_officer')
        self.application = LoanApplication.objects.create(
            user=self.owner, requested_amount=100000, loan_purpose='Working capital',
            tenure_months=12, monthly_income=25000,
        )
        self.client = APIClient()

    def test_owner_cannot_use_officer_assistant_or_policy_check(self):
        self.client.force_authenticate(self.owner)
        response = self.client.post('/api/officer/policy-assistant', {'question': 'What is the policy?'}, format='json')
        self.assertEqual(response.status_code, 403)
        response = self.client.post(f'/api/officer/applications/{self.application.id}/policy-check', {}, format='json')
        self.assertEqual(response.status_code, 403)

    @patch('analytics.officer_policy_views.retrieve', return_value=[
        {'clause_id': 'P-01', 'heading': 'Debt review', 'text': 'Review debt.', 'similarity': 0.91},
    ])
    @patch('analytics.officer_policy_views.rag_answer', return_value={
        'answer': 'Review debt.', 'citations': ['P-01'], 'confidence': 'high',
        'used_application_context': False, 'reason': 'ok', 'message': 'ok',
    })
    def test_officer_gets_clauses_and_owner_chunks_are_not_used(self, answer, retrieve):
        self.client.force_authenticate(self.officer)
        response = self.client.post('/api/officer/policy-assistant', {'question': 'Debt review'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['clauses'][0]['clause_id'], 'P-01')
        retrieve.assert_called_once_with('Debt review', 'officer')
        answer.assert_called_once()

    def test_missing_application_returns_not_found(self):
        self.client.force_authenticate(self.officer)
        response = self.client.post('/api/officer/policy-assistant', {
            'question': 'What applies?', 'application_id': 999999,
        }, format='json')
        self.assertEqual(response.status_code, 404)
