from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from authentication.models import Profile
from .models import Notification
from .notifications import notify_users


class NotificationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='senior@example.com')
        Profile.objects.create(user=self.user, role='SENIOR_UNDERWRITER')
        self.client = APIClient()
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(self.user).access_token}',
        )

    def test_notification_feed_and_read_actions(self):
        notify_users([self.user], 'ASSIGNMENT', 'New assignment', 'Review application #1.')
        feed = self.client.get('/api/notifications/')
        self.assertEqual(feed.status_code, 200)
        self.assertEqual(feed.data['unread_count'], 1)
        notification_id = feed.data['notifications'][0]['id']
        read = self.client.patch(f'/api/notifications/{notification_id}/', {}, format='json')
        self.assertEqual(read.status_code, 200)
        self.assertTrue(read.data['notification']['read'])

    def test_read_all(self):
        notify_users([self.user], 'SLA_BREACH', 'SLA breach', 'Application is overdue.')
        response = self.client.post('/api/notifications/read-all/', {}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Notification.objects.filter(read_at__isnull=True).count(), 0)
