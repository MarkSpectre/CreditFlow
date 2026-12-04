from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from authentication.models import Bank, Profile
from documents.models import Document
from .models import InfoRequest, LoanApplication

class InfoRequestTests(TestCase):
    def setUp(self):
        bank = Bank.objects.create(name='Info Bank', code='IB', is_active=True)
        self.officer, self.owner, other = [User.objects.create_user(f'{n}@test.com', email=f'{n}@test.com') for n in ('officer', 'owner', 'other')]
        for u, r, b in ((self.officer, 'SENIOR_UNDERWRITER', bank), (self.owner, 'BUSINESS_OWNER', None), (other, 'BUSINESS_OWNER', None)): Profile.objects.create(user=u, role=r, bank=b)
        self.app = LoanApplication.objects.create(user=self.owner, bank=bank, requested_amount=100000, loan_purpose='Working capital', tenure_months=24, monthly_income=50000, status='UNDER_REVIEW')
        self.info = InfoRequest.objects.create(application=self.app, requested_by=self.officer, message='Upload statements')
        self.client, self.other_client = self._as(self.owner), self._as(other)

    def _as(self, user):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}')
        return client
    def test_reject_without_code_returns_400(self):
        res = self._as(self.officer).post(f'/api/applications/{self.app.pk}/decision/', {'action': 'REJECT', 'notes': 'No code'}, format='json')
        self.assertEqual(res.status_code, 400)
    def test_fulfill_returns_application_to_review(self):
        self.app.status = 'INFO_REQUESTED'; self.app.save(update_fields=['status'])
        Document.objects.create(owner=self.owner, application=self.app, info_request=self.info, storage_path='info-1.pdf', original_name='statement.pdf')
        res = self.client.post(f'/api/owner/info-requests/{self.info.pk}/fulfill/')
        self.assertEqual(res.status_code, 200)
        self.app.refresh_from_db(); self.info.refresh_from_db()
        self.assertEqual((self.app.status, self.info.status), ('UNDER_REVIEW', 'FULFILLED'))
    def test_owner_cannot_fulfil_another_owners_request(self):
        self.assertEqual(self.other_client.post(f'/api/owner/info-requests/{self.info.pk}/fulfill/').status_code, 404)
    def test_owner_tracker_shows_plain_language_reason(self):
        officer = self._as(self.officer)
        officer.post(f'/api/applications/{self.app.pk}/decision/', {'action': 'REJECT', 'reason_codes': ['LOW_DSCR'], 'notes': 'Cash flow', 'version': self.app.version}, format='json')
        res = self.client.get('/api/analytics/loan/applications/')
        entry = next(e for e in res.data['applications'][0]['timeline'] if e['status'] == 'REJECTED')
        self.assertIn('projected cash flow', entry['reason_texts'][0])
