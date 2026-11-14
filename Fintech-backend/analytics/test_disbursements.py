import hashlib
import hmac
import json
import os
from datetime import timedelta
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from authentication.models import Bank, Profile
from .disbursements import start_disbursement
from .models import Disbursement, DisbursementEvent, LoanApplication


class DisbursementStateMachineTests(TestCase):
    def setUp(self):
        self.bank = Bank.objects.create(name='DisbBank', code='DBK')
        self.officer = User.objects.create_user('admin@example.com', email='admin@example.com')
        Profile.objects.create(user=self.officer, role='SENIOR_UNDERWRITER', bank=self.bank)
        borrower = User.objects.create_user('borrower@example.com', email='borrower@example.com')
        self.application = LoanApplication.objects.create(
            user=borrower, bank=self.bank, requested_amount=50000, approved_amount=50000,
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
        self.assertEqual(second.status_code, 409)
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


class DisbursementGuardTests(TestCase):
    def setUp(self):
        self.bank = Bank.objects.create(name='GuardBank', code='GBK')
        self.snr = User.objects.create_user('snr@gb.com', email='snr@gb.com')
        Profile.objects.create(user=self.snr, role='SENIOR_UNDERWRITER', bank=self.bank)
        u = User.objects.create_user('borr@gb.com', email='borr@gb.com')
        self.app = LoanApplication.objects.create(
            user=u, bank=self.bank, requested_amount=50000, approved_amount=50000,
            loan_purpose='WC', tenure_months=12, monthly_income=20000, status='APPROVED',
        )
        self.client = APIClient()
        self.client.force_authenticate(self.snr)

    def test_amount_mismatch_blocked(self):
        r = self.client.post(f'/api/applications/{self.app.pk}/disburse/', {'amount': 30000}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_replayed_webhook_ignored(self):
        start_disbursement(self.app, self.snr, 'loan-rep')
        b = json.dumps({'idempotency_key': 'loan-rep', 'event': 'DISBURSED', 'event_id': 'evt-rep'}).encode()
        sig = hmac.new(b'test-secret', b, hashlib.sha256).hexdigest()
        self.client.post('/api/webhooks/payments/', b, content_type='application/json', HTTP_X_PAYMENT_SIGNATURE=sig)
        r = self.client.post('/api/webhooks/payments/', b, content_type='application/json', HTTP_X_PAYMENT_SIGNATURE=sig)
        self.assertEqual(r.status_code, 200)

    def test_old_webhook_rejected(self):
        start_disbursement(self.app, self.snr, 'loan-old')
        old_ts = (timezone.now() - timedelta(minutes=10)).isoformat()
        b = json.dumps({'idempotency_key': 'loan-old', 'event': 'DISBURSED', 'timestamp': old_ts}).encode()
        sig = hmac.new(b'test-secret', b, hashlib.sha256).hexdigest()
        r = self.client.post('/api/webhooks/payments/', b, content_type='application/json', HTTP_X_PAYMENT_SIGNATURE=sig)
        self.assertEqual(r.status_code, 400)

    def test_reconcile_moves_stuck_application(self):
        start_disbursement(self.app, self.snr, 'loan-stuck')
        LoanApplication.objects.filter(pk=self.app.pk).update(updated_at=timezone.now() - timedelta(minutes=35))
        call_command('reconcile_disbursements')
        self.app.refresh_from_db()
        self.assertIn(self.app.status, ('RETRYING', 'DISBURSEMENT_FAILED'))
