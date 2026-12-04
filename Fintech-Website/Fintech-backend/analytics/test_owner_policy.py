from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from authentication.models import Profile

from .models import LoanApplication, PolicyChunk, PolicyDocument


class OwnerPolicyTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='owner', password='pass')
        Profile.objects.create(user=self.user, role='business_owner')
        self.other = User.objects.create_user(username='other', password='pass')
        Profile.objects.create(user=self.other, role='business_owner')
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.document = PolicyDocument.objects.create(
            title='Test', source='synthetic', version='1', audience='both',
        )

    def test_owner_retrieval_excludes_officer_chunks_and_respects_top_k(self):
        vector = [1.0] + [0.0] * 1535
        PolicyChunk.objects.create(
            document=self.document, clause_id='P-OWNER', heading='Owner',
            text='Owner guidance', audience='owner', embedding=vector,
        )
        PolicyChunk.objects.create(
            document=self.document, clause_id='P-OFFICER', heading='Officer',
            text='Internal threshold', audience='officer', embedding=vector,
        )
        from .rag_service import retrieve
        result = retrieve('question', 'owner', top_k=1, min_similarity=0.9,
                          embedder=lambda text, task: vector)
        self.assertEqual([item['clause_id'] for item in result], ['P-OWNER'])

    @patch('analytics.owner_policy_views.retrieve', return_value=[])
    @patch('analytics.owner_policy_views.rag_answer', return_value={
        'answer': 'No specific policy found.', 'citations': [], 'confidence': 'low',
        'used_application_context': False,
    })
    def test_owner_endpoint_requires_owner_role_and_returns_audited_answer(self, answer, retrieve):
        response = self.client.post('/api/owner/assistant', {'question': 'How can I improve?'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['answer'], 'No specific policy found.')

        officer = User.objects.create_user(username='officer', password='pass')
        Profile.objects.create(user=officer, role='loan_officer')
        self.client.force_authenticate(officer)
        response = self.client.post('/api/owner/assistant', {'question': 'How can I improve?'}, format='json')
        self.assertEqual(response.status_code, 403)

    def test_owner_cannot_query_another_users_application(self):
        application = LoanApplication.objects.create(
            user=self.other, requested_amount=1000, loan_purpose='Working capital',
            tenure_months=12, monthly_income=5000,
        )
        response = self.client.post(
            '/api/owner/assistant',
            {'question': 'What is my application status?', 'application_id': application.id},
            format='json',
        )
        self.assertEqual(response.status_code, 404)
