from django.conf import settings
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404
from django.core.mail import send_mail
from django.utils import timezone
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from authentication.models import Profile

from .models import LoanApplication, Notification


def notify_users(users, notification_type, title, message, entity='', entity_id='', link=''):
    recipients = {user.pk: user for user in users if user and user.is_active}
    Notification.objects.bulk_create([
        Notification(
            recipient=user, notification_type=notification_type, title=title,
            message=message, entity=entity, entity_id=str(entity_id), link=link,
        )
        for user in recipients.values()
    ])


def notify_owner_event(user, notification_type, title, message, link,
                       entity='LoanApplication', entity_id='', email_body=None):
    """Owner in-app notification plus an opt-out-able plain-text email."""
    notify_users([user], notification_type, title, message, entity, entity_id, link)
    profile = Profile.objects.filter(user_id=user.pk).first()
    if not profile or profile.role != 'BUSINESS_OWNER' or not user.email:
        return
    if not getattr(profile, 'email_notifications', True):
        return
    send_mail(
        f'CreditFlow: {title}',
        f'{email_body or message}\n\nOpen CreditFlow to view the update: {link}\n'
        'Manage email notifications in your profile menu.',
        settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True,
    )


def notify_sla_breaches():
    """One notification per overdue application; bank admins only (called by B17)."""
    pending = ['SUBMITTED', 'UNDER_REVIEW', 'PRE_APPROVED', 'INFO_REQUESTED',
               'PENDING_SECOND_APPROVAL', 'ESCALATED']
    overdue = LoanApplication.objects.filter(sla_due_at__lt=timezone.now(), status__in=pending)
    for app in overdue:
        admins = User.objects.filter(profile__role='BANK_ADMIN', profile__bank=app.bank)
        for admin in admins:
            if Notification.objects.filter(
                recipient=admin, notification_type='SLA_BREACH',
                entity='LoanApplication', entity_id=str(app.pk),
            ).exists():
                continue
            notify_users(
                [admin], 'SLA_BREACH', 'Application SLA breached',
                f'Application #{app.pk} has passed its review deadline.',
                'LoanApplication', app.pk, f'/applications/{app.pk}',
            )


def _serialize(notification):
    return {
        'id': notification.id,
        'type': notification.notification_type,
        'title': notification.title,
        'message': notification.message,
        'link': notification.link,
        'entity': notification.entity,
        'entity_id': notification.entity_id,
        'read': notification.read_at is not None,
        'created_at': notification.created_at.isoformat(),
    }


class NotificationView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        paginator = PageNumberPagination()
        paginator.page_size = 20
        paginator.page_size_query_param = 'page_size'
        paginator.max_page_size = 100
        page = paginator.paginate_queryset(request.user.notifications.all(), request, view=self)
        return Response({
            'notifications': [_serialize(notification) for notification in page],
            'unread_count': request.user.notifications.filter(read_at__isnull=True).count(),
            'pagination': {
                'page': paginator.page.number,
                'page_size': len(page),
                'total': paginator.page.paginator.count,
                'pages': paginator.page.paginator.num_pages,
            },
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


class UnreadNotificationCountView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({'unread_count': request.user.notifications.filter(read_at__isnull=True).count()})


class MarkNotificationReadView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        notification = get_object_or_404(request.user.notifications, pk=pk)
        notification.read_at = timezone.now()
        notification.save(update_fields=['read_at'])
        return Response({'notification': _serialize(notification)})


class EmailNotificationPreferenceView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = get_object_or_404(Profile, user=request.user)
        return Response({'email_notifications': profile.email_notifications})

    def patch(self, request):
        enabled = request.data.get('enabled')
        if not isinstance(enabled, bool):
            return Response(
                {'error': {'code': 'INVALID_PREFERENCE', 'message': 'enabled must be true or false.'}},
                status=400,
            )
        profile = get_object_or_404(Profile, user=request.user)
        profile.email_notifications = enabled
        profile.save(update_fields=['email_notifications'])
        return Response({'email_notifications': enabled})
