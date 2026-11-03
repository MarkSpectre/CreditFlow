import hashlib
import hmac
import json
import os
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from authentication.models import Profile
from .models import Disbursement, DisbursementEvent, LoanApplication


class DisbursementStateMachineTests(TestCase):
    def setUp(self):
        self.officer = User.objects.create_user(username='admin@example.com')
        Profile.objects.create(user=self.officer, role='ADMIN')
        borrower = User.objects.create_user(username='borrower@example.com')
        self.application = LoanApplication.objects.create(
            user=borrower, requested_amount=50000, approved_amount=50000,
            loan_purpose='Working capital', tenure_months=24, monthly_income=20000,
            status='APPROVED',
        )
        self.client = APIClient()
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(self.officer).access_token}',
        )

    def test_start_is_idempotent_and_transitions_to_processing(self):
        path = f'/api/applications/{self.application.pk}/disburse/'
        first = self.client.post(path, {}, format='json', HTTP_IDEMPOTENCY_KEY='loan-1')
        second = self.client.post(path, {}, format='json', HTTP_IDEMPOTENCY_KEY='loan-1')
        self.assertEqual(first.status_code, 202)
        self.assertEqual(second.status_code, 202)
        self.assertEqual(Disbursement.objects.count(), 1)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, 'DISBURSING')

    def test_signed_webhook_is_idempotent_and_marks_disbursed(self):
        path = f'/api/applications/{self.application.pk}/disburse/'
        self.client.post(path, {}, format='json', HTTP_IDEMPOTENCY_KEY='loan-2')
        payload = {
            'idempotency_key': 'loan-2', 'event': 'DISBURSED',
            'event_id': 'evt-1', 'gateway_reference': 'sandbox-ref-1',
        }
        body = json.dumps(payload).encode()
        signature = hmac.new(b'test-secret', body, hashlib.sha256).hexdigest()
        webhook = APIClient()
        os.environ['PAYMENT_WEBHOOK_SECRET'] = 'test-secret'
        try:
            response = webhook.post(
                '/api/webhooks/payments/', body, content_type='application/json',
                HTTP_X_PAYMENT_SIGNATURE=signature,
            )
            duplicate = webhook.post(
                '/api/webhooks/payments/', body, content_type='application/json',
                HTTP_X_PAYMENT_SIGNATURE=signature,
            )
        finally:
            os.environ.pop('PAYMENT_WEBHOOK_SECRET', None)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(duplicate.status_code, 200)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, 'DISBURSED')

    def test_retry_limit_marks_application_failed_final(self):
        path = f'/api/applications/{self.application.pk}/disburse/'
        self.client.post(path, {}, format='json', HTTP_IDEMPOTENCY_KEY='loan-retry')
        disbursement = Disbursement.objects.get(application=self.application)
        disbursement.status = 'RETRYING'
        disbursement.attempt_count = disbursement.max_attempts
        disbursement.save(update_fields=['status', 'attempt_count'])

        response = self.client.post(
            f'/api/applications/{self.application.pk}/disburse/retry/',
            {},
            format='json',
        )

        self.assertEqual(response.status_code, 409)
        disbursement.refresh_from_db()
        self.application.refresh_from_db()
        self.assertEqual(disbursement.status, 'FAILED_FINAL')
        self.assertEqual(self.application.status, 'DISBURSEMENT_FAILED')
        self.assertTrue(
            DisbursementEvent.objects.filter(
                disbursement=disbursement,
                event_type='FAILED_FINAL',
            ).exists()
        )
