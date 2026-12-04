from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from authentication.models import Bank, Profile
from .models import LoanApplication, Notification

@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class NotificationEmailTests(TestCase):
    def setUp(self):
        bank = Bank.objects.create(name='Notify Bank', code='NB', is_active=True)
        self.officer, self.owner = [User.objects.create_user(f'{n}@notify.com', email=f'{n}@notify.com') for n in ('officer', 'owner')]
        for user, role, b in ((self.officer, 'SENIOR_UNDERWRITER', bank), (self.owner, 'BUSINESS_OWNER', None)): Profile.objects.create(user=user, role=role, bank=b)
        self.app = LoanApplication.objects.create(user=self.owner, bank=bank, requested_amount=100000, loan_purpose='WC', tenure_months=24, monthly_income=50000, status='UNDER_REVIEW')
        self.owner_client, self.officer_client = APIClient(), APIClient()
        for user, client in ((self.owner, self.owner_client), (self.officer, self.officer_client)): client.force_authenticate(user=user)
    def test_cannot_read_or_mark_another_users_notification(self):
        other = Notification.objects.create(recipient=self.officer, notification_type='DECISION', title='Decision', message='Approved')
        self.assertEqual((len(self.owner_client.get('/api/notifications/').data['notifications']), self.owner_client.post(f'/api/notifications/{other.pk}/read/').status_code, self.owner_client.patch(f'/api/notifications/{other.pk}/', {}, format='json').status_code), (0, 404, 404))
    def test_decision_notifies_owner_and_email_respects_opt_out(self):
        payload = {'action': 'REJECT', 'reason_codes': ['LOW_DSCR'], 'notes': 'Cash flow', 'version': self.app.version}
        res = self.officer_client.post(f'/api/applications/{self.app.pk}/decision/', payload, format='json')
        self.assertEqual((res.status_code, Notification.objects.filter(recipient=self.owner, notification_type='DECISION').exists(), len(mail.outbox)), (200, True, 1))
        Profile.objects.filter(user=self.owner).update(email_notifications=False)
        self.app.status, self.app.version = 'UNDER_REVIEW', 1; self.app.save(update_fields=['status', 'version'])
        mail.outbox.clear(); self.officer_client.post(f'/api/applications/{self.app.pk}/decision/', {**payload, 'version': 1}, format='json')
        self.assertEqual(len(mail.outbox), 0)
