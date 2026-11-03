from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import Notification


def notify_users(users, notification_type, title, message, entity='', entity_id=''):
    recipients = {user.pk: user for user in users if user and user.is_active}
    Notification.objects.bulk_create([
        Notification(
            recipient=user, notification_type=notification_type, title=title,
            message=message, entity=entity, entity_id=str(entity_id),
        )
        for user in recipients.values()
    ])


def _serialize(notification):
    return {
        'id': notification.id,
        'type': notification.notification_type,
        'title': notification.title,
        'message': notification.message,
        'entity': notification.entity,
        'entity_id': notification.entity_id,
        'read': notification.read_at is not None,
        'created_at': notification.created_at.isoformat(),
    }


class NotificationView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        notifications = request.user.notifications.all()[:100]
        unread = request.user.notifications.filter(read_at__isnull=True).count()
        return Response({
            'notifications': [_serialize(notification) for notification in notifications],
            'unread_count': unread,
        })

    def patch(self, request, pk):
        try:
            notification = request.user.notifications.get(pk=pk)
        except Notification.DoesNotExist:
            return Response({'error': {'code': 'NOT_FOUND', 'message': 'Notification not found.'}}, status=404)
        notification.read_at = timezone.now()
        notification.save(update_fields=['read_at'])
        return Response({'notification': _serialize(notification)})


class MarkNotificationsReadView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        updated = request.user.notifications.filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response({'marked_read': updated})
