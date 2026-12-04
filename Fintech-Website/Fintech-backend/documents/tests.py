from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from analytics.models import LoanApplication
from authentication.models import Bank, Profile
from .models import Document


class DocumentAccessTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='owner@example.com', email='owner@example.com')
        Profile.objects.create(user=self.owner, role='BUSINESS_OWNER')
        self.client = APIClient()
        self.client.force_authenticate(user=self.owner)

    def test_wrong_signature_rejected(self):
        response = self.client.post('/api/documents/', {
            'file': SimpleUploadedFile('evil.csv', b'%PDF-1.4 not really a csv'),
        }, format='multipart')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['error']['code'], 'INVALID_SIGNATURE')

    def test_cross_owner_access_returns_404(self):
        other = User.objects.create_user(username='other@example.com', email='other@example.com')
        Profile.objects.create(user=other, role='BUSINESS_OWNER')
        document = Document.objects.create(owner=other, storage_path='9/a.pdf', original_name='a.pdf')
        response = self.client.get(f'/api/documents/{document.pk}/url/')
        self.assertEqual(response.status_code, 404)

    def test_same_bank_underwriter_only_when_attached(self):
        bank = Bank.objects.create(name='HDFC', code='HDFC01')
        underwriter = User.objects.create_user(username='uw@example.com', email='uw@example.com')
        Profile.objects.create(user=underwriter, role='SENIOR_UNDERWRITER', bank=bank)
        application = LoanApplication.objects.create(
            user=self.owner, bank=bank, requested_amount=50000,
            loan_purpose='Working capital', tenure_months=12, monthly_income=20000,
        )
        attached = Document.objects.create(
            owner=self.owner, application=application, storage_path='1/b.pdf', original_name='b.pdf',
        )
        loose = Document.objects.create(owner=self.owner, storage_path='1/c.pdf', original_name='c.pdf')
        client = APIClient()
        client.force_authenticate(user=underwriter)
        with patch('documents.views.storage.create_signed_url', return_value='https://signed'):
            self.assertEqual(client.get(f'/api/documents/{attached.pk}/url/').status_code, 200)
            self.assertEqual(client.get(f'/api/documents/{loose.pk}/url/').status_code, 404)
