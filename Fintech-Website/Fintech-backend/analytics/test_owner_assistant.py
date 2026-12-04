from unittest.mock import patch
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from authentication.models import Profile
from .models import Decision, LoanApplication, PolicyChunk, PolicyDocument
from .rag_service import retrieve

class OwnerAssistantTests(TestCase):
    def setUp(self):
        self.owner, self.other = [User.objects.create_user(f'{n}@o.com', email=f'{n}@o.com') for n in ('a', 'b')]
        for u in (self.owner, self.other): Profile.objects.create(user=u, role='BUSINESS_OWNER', bank=None)
        self.apps = [LoanApplication.objects.create(user=u, requested_amount=1000, loan_purpose='WC', tenure_months=12, monthly_income=5000) for u in (self.owner, self.other)]
        self.client = APIClient(); self.client.force_authenticate(self.owner)
    def test_owner_retrieval_excludes_underwriter_chunks(self):
        doc = PolicyDocument.objects.create(title='P', source='synthetic', status='ACTIVE'); vector = [1.0] + [0.0] * 1535
        for cid, audience in (('P-OWNER', 'OWNER'), ('P-INTERNAL', 'UNDERWRITER')): PolicyChunk.objects.create(document=doc, clause_id=cid, heading=cid, text=cid, audience=audience, embedding=vector)
        result = retrieve('eligibility', 'owner', top_k=2, min_similarity=0.9, embedder=lambda text, task: vector)
        self.assertEqual([item['clause_id'] for item in result], ['P-OWNER'])
    @patch('analytics.owner_policy_views.rag_answer')
    @patch('analytics.owner_policy_views.retrieve', return_value=[])
    def test_context_only_contains_owners_own_application(self, chunks, answer):
        Decision.objects.create(application=self.apps[0], actor=self.owner, action='REJECT', reason_codes=['LOW_DSCR'], owner_reason_texts=['Cash flow too low'])
        self.assertEqual(self.client.post('/api/owner/assistant', {'question': 'why?', 'application_id': self.apps[1].pk}, format='json').status_code, 404)
        answer.return_value = {'answer': 'Guidance', 'citations': [], 'confidence': 'low', 'used_application_context': True, 'reason': 'ok'}
        response = self.client.post('/api/owner/assistant', {'question': 'why?'}, format='json')
        context = str(answer.call_args.kwargs['application_context'])
        self.assertEqual((str(self.apps[0].pk) in context, str(self.apps[1].pk) in context, 'Cash flow too low' in context, 'Guidance only' in response.data['disclaimer']), (True, False, True, True))
