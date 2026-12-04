import csv
import io
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from authentication.models import Profile
from .models import AuditLog, LoanApplication, BusinessProfile


class AuditEndpointTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='admin@example.com')
        Profile.objects.create(user=self.user, role='ADMIN')
        applicant = User.objects.create_user(username='borrower@example.com')
        BusinessProfile.objects.create(user=applicant)
        self.application = LoanApplication.objects.create(
            user=applicant, requested_amount=50000, loan_purpose='Working capital',
            tenure_months=24, monthly_income=20000, status='APPROVED',
        )
        AuditLog.objects.create(
            actor=self.user, action='DECISION_APPROVE', entity='LoanApplication',
            entity_id=str(self.application.pk), before_json={'status': 'UNDER_REVIEW'},
            after_json={'status': 'APPROVED'}, reason='Policy passed',
        )
        self.client = APIClient()
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(self.user).access_token}',
        )

    def test_audit_filter_and_csv_export(self):
        response = self.client.get('/api/audit-logs/?action=DECISION_APPROVE')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['audit_logs']), 1)
        export = self.client.get('/api/audit-logs/?export=csv')
        self.assertEqual(export.status_code, 200)
        self.assertEqual(next(csv.reader(io.StringIO(export.content.decode())))[0], 'id')

    def test_decision_report_is_pdf(self):
        response = self.client.get(f'/api/applications/{self.application.pk}/decision-report/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(response.content.startswith(b'%PDF-1.4'))
