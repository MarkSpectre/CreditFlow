from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from authentication.models import Profile
from .models import BusinessProfile, LoanApplication, SavedFilter


class ApplicationListTests(TestCase):
    def setUp(self):
        self.officer = User.objects.create_user(username='senior@example.com', first_name='Senior')
        Profile.objects.create(user=self.officer, role='SENIOR_UNDERWRITER')
        borrower = User.objects.create_user(username='borrower@example.com', first_name='Asha')
        BusinessProfile.objects.create(user=borrower, company_name='Asha Logistics')
        self.application = LoanApplication.objects.create(
            user=borrower, requested_amount=50000, approved_amount=50000,
            loan_purpose='Working capital', tenure_months=24, monthly_income=20000,
            status='APPROVED', assigned_to=self.officer,
        )
        self.client = APIClient()
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(self.officer).access_token}',
        )

    def test_paginated_search_and_stats(self):
        response = self.client.get('/api/applications/?search=Asha&page=1&page_size=1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['pagination']['total'], 1)
        stats = self.client.get('/api/applications/stats/')
        self.assertEqual(stats.status_code, 200)
        self.assertEqual(stats.data['capital_approved'], 50000)

    def test_bulk_assign_and_saved_preset(self):
        admin = User.objects.create_user(username='admin@example.com', first_name='Admin')
        Profile.objects.create(user=admin, role='ADMIN')
        self.client.force_authenticate(user=admin)
        response = self.client.post('/api/applications/', {
            'application_ids': [self.application.pk], 'assignee_id': admin.pk,
        }, format='json')
        self.assertEqual(response.status_code, 200)
        preset = self.client.post('/api/saved-filters/', {
            'name': 'My active work', 'filters': {'status': 'UNDER_REVIEW'},
        }, format='json')
        self.assertEqual(preset.status_code, 201)
        self.assertEqual(SavedFilter.objects.count(), 1)

    def test_bulk_assign_forbidden_for_underwriter(self):
        response = self.client.post('/api/applications/', {
            'application_ids': [self.application.pk], 'assignee_id': self.officer.pk,
        }, format='json')
        self.assertEqual(response.status_code, 403)

    def test_loan_officer_can_view_application_list(self):
        loan_officer = User.objects.create_user(username='loan-officer@example.com')
        Profile.objects.create(user=loan_officer, role='loan_officer')
        self.client.force_authenticate(user=loan_officer)
        response = self.client.get('/api/applications/')
        self.assertEqual(response.status_code, 200)
