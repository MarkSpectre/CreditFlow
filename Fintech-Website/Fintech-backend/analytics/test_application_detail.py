from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from authentication.models import Bank, Profile
from .models import BusinessProfile, CreditScore, Document, LoanApplication, Note


class ApplicationDetailTests(TestCase):
    def setUp(self):
        bank = Bank.objects.create(name='Senior Bank', code='SRB01')
        self.officer = User.objects.create_user(username='senior@example.com', first_name='Senior')
        Profile.objects.create(user=self.officer, role='SENIOR_UNDERWRITER', bank=bank)
        borrower = User.objects.create_user(username='borrower@example.com', email='borrower@example.com', first_name='Asha')
        BusinessProfile.objects.create(user=borrower, company_name='Asha Logistics', tax_id='27ABCDE1234F1Z5')
        self.application = LoanApplication.objects.create(
            user=borrower, requested_amount=50000, loan_purpose='Working capital',
            tenure_months=24, monthly_income=20000, status='UNDER_REVIEW',
        )
        self.document = Document.objects.create(
            application=self.application, name='bank.pdf', document_type='BANK_STATEMENT', size='1 MB',
        )
        self.client = APIClient()
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(self.officer).access_token}',
        )

    def test_detail_contains_persisted_score_financials_and_masked_pii(self):
        response = self.client.get(f'/api/applications/{self.application.pk}/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['financials']), 12)
        self.assertNotIn('27ABCDE1234F1Z5', response.data['applicant']['gst_pan_masked'])
        self.assertIn('credit_score_data', response.data)

    def test_score_rerun_note_and_document_review(self):
        score = self.client.post(f'/api/applications/{self.application.pk}/score/', {}, format='json')
        self.assertEqual(score.status_code, 200)
        note = self.client.post(f'/api/applications/{self.application.pk}/notes/', {'text': 'Reviewed bank statement.'}, format='json')
        self.assertEqual(note.status_code, 201)
        doc = self.client.patch(
            f'/api/applications/{self.application.pk}/documents/{self.document.pk}/',
            {'status': 'VERIFIED'}, format='json',
        )
        self.assertEqual(doc.status_code, 200)
        self.assertEqual(Note.objects.count(), 1)

    def test_loan_officer_can_view_application_detail(self):
        loan_officer = User.objects.create_user(username='loan-officer@example.com', email='loan-officer@example.com')
        Profile.objects.create(user=loan_officer, role='loan_officer')
        self.client.force_authenticate(user=loan_officer)
        response = self.client.get(f'/api/applications/{self.application.pk}/')
        self.assertEqual(response.status_code, 200)

    def test_detail_refreshes_persisted_score_when_profile_changes(self):
        first_response = self.client.get(f'/api/applications/{self.application.pk}/')
        first_score = first_response.data['credit_score_data']['score']
        profile = self.application.user.business_profile
        profile.debt_to_income_ratio = 90
        profile.save()

        second_response = self.client.get(f'/api/applications/{self.application.pk}/')

        self.assertEqual(second_response.status_code, 200)
        self.assertNotEqual(second_response.data['credit_score_data']['score'], first_score)
        self.assertEqual(
            second_response.data['credit_score_data']['score'],
            CreditScore.objects.get(application=self.application).score,
        )
