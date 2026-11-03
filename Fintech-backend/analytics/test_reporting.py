import csv
import io
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from authentication.models import Profile
from .models import BusinessProfile, LoanApplication


class ReportingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='admin@example.com')
        Profile.objects.create(user=self.user, role='ADMIN')
        borrower = User.objects.create_user(username='borrower@example.com')
        BusinessProfile.objects.create(user=borrower, industry='Logistics')
        LoanApplication.objects.create(
            user=borrower, requested_amount=50000, approved_amount=50000,
            loan_purpose='Working capital', tenure_months=24, monthly_income=20000,
            status='APPROVED', risk_tier='Tier A - Low Risk',
        )
        self.client = APIClient()
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(self.user).access_token}',
        )

    def test_reporting_payload_has_required_sections(self):
        response = self.client.get('/api/analytics/reporting/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('funnel', response.data)
        self.assertIn('weekly_decisions', response.data)
        self.assertIn('approval_by_industry', response.data)

    def test_reporting_date_validation_and_csv(self):
        invalid = self.client.get('/api/analytics/reporting/?from=2026-12-01&to=2026-01-01')
        self.assertEqual(invalid.status_code, 400)
        export = self.client.get('/api/analytics/reporting/?export=csv')
        self.assertEqual(export.status_code, 200)
        self.assertEqual(next(csv.reader(io.StringIO(export.content.decode())))[0], 'section')
