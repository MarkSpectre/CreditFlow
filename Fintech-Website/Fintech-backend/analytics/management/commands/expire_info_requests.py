"""Expire overdue information requests and return idle applications to review."""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from analytics.models import AuditLog, InfoRequest
from analytics.notifications import notify_users
from analytics.state_machine import InvalidTransitionError, transition


class Command(BaseCommand):
    help = 'Mark overdue OPEN information requests as EXPIRED.'

    def handle(self, *args, **options):
        now = timezone.now()
        overdue = list(InfoRequest.objects.filter(
            status='OPEN', due_date__lt=now,
        ).select_related('application', 'application__user'))
        for info in overdue:
            with transaction.atomic():
                info.status = 'EXPIRED'
                info.save(update_fields=['status'])
                AuditLog.objects.create(
                    actor=None, action='INFO_REQUEST_EXPIRED', entity='InfoRequest',
                    entity_id=str(info.pk), bank=info.application.bank,
                    reason=f'Due date passed at {now.isoformat()}.',
                )
                notify_users(
                    [info.application.user], 'INFO_REQUEST_EXPIRED',
                    'Information request expired',
                    'The deadline for the extra information has passed. Your application '
                    'has returned to review.',
                    'LoanApplication', info.application_id,
                )
                app = info.application
                if app.status == 'INFO_REQUESTED' and not InfoRequest.objects.filter(
                    application=app, status='OPEN',
                ).exists():
                    try:
                        transition(app, 'UNDER_REVIEW', None, 'Information request expired.')
                    except InvalidTransitionError:
                        pass
        self.stdout.write(f'Expired {len(overdue)} information request(s).')
