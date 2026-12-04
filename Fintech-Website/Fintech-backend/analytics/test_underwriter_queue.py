from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from authentication.models import Bank, Profile
from .models import AIMemo, LoanApplication

class QueueTests(TestCase):
    def setUp(self):
        self.b1, self.b2 = [Bank.objects.create(name=n, code=n, is_active=True) for n in ('B1', 'B2')]
        self.officer, self.other = [self.staff(f'o{n}@q.com', 'JUNIOR_UNDERWRITER', b) for n, b in enumerate((self.b1, self.b2))]
        self.owner = self.staff('owner@q.com', 'BUSINESS_OWNER', None)
        self.apps = [LoanApplication.objects.create(user=self.owner, bank=b, requested_amount=a, loan_purpose='WC', tenure_months=12, monthly_income=5000, risk_tier=t) for b, a, t in ((self.b1, 50000, 'Tier A'), (self.b1, 150000, 'Tier C'), (self.b2, 90000, 'Tier B'))]
        AIMemo.objects.create(application=self.apps[0], audience='loan_officer', language='en-IN', memo={'decision_summary': 'Under review', 'risk_factors': [], 'improvement_tips': [], 'policy_citations': [{'clause_id': 'score-explanation', 'heading': 'Score'}]}, fidelity={}, model_name='test'); self.client = APIClient(); self.client.force_authenticate(self.officer)
    def staff(self, email, role, bank):
        user = User.objects.create_user(email, email=email); Profile.objects.create(user=user, role=role, bank=bank); return user
    def test_claim_scoped_to_own_bank(self):
        self.assertEqual(self.client.post(f'/api/applications/{self.apps[2].pk}/claim/').status_code, 404)
        res = self.client.post(f'/api/applications/{self.apps[0].pk}/claim/')
        self.assertEqual((res.status_code, res.data['assigned_to_id']), (200, self.officer.pk))
    def test_filters(self):
        res = self.client.get('/api/applications/?min_amount=100000&risk_tier=Tier%20C&assignee=unassigned')
        self.assertEqual((res.data['pagination']['total'], res.data['applications'][0]['id']), (1, self.apps[1].pk))
    def test_pdf_only_for_permitted_users(self):
        res = self.client.get(f'/api/applications/{self.apps[0].pk}/memo/pdf/')
        self.assertEqual((res.status_code, res['Content-Type'], res.content[:4]), (200, 'application/pdf', b'%PDF'))
        self.client.force_authenticate(self.other); self.assertEqual(self.client.get(f'/api/applications/{self.apps[0].pk}/memo/pdf/').status_code, 404)
        self.client.force_authenticate(self.owner); self.assertEqual(self.client.get(f'/api/applications/{self.apps[0].pk}/memo/pdf/').status_code, 403)
