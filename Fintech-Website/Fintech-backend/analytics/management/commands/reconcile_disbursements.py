"""
Management command to reconcile disbursements stuck in DISBURSING for > 30 minutes.
Moves application to RETRYING (if attempt_count < max_attempts) or DISBURSEMENT_FAILED,
updates the Disbursement record, and writes an AuditLog row.
"""
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.db import models, transaction
from django.utils import timezone

from analytics.models import AuditLog, Disbursement, LoanApplication
from analytics.notifications import notify_owner_event
from analytics.state_machine import transition as sm_transition


class Command(BaseCommand):
    help = 'Reconcile disbursements stuck in DISBURSING for more than 30 minutes.'

    def add_arguments(self, parser):
        parser.add_argument('--minutes', type=int, default=30, help='Inactivity threshold in minutes (default: 30)')

    def handle(self, *args, **options):
        minutes = options.get('minutes', 30)
        cutoff = timezone.now() - timedelta(minutes=minutes)

        stuck_apps = (
            LoanApplication.objects.filter(status='DISBURSING')
            .filter(
                models.Q(updated_at__lte=cutoff)
                | models.Q(disbursement__started_at__lte=cutoff)
                | models.Q(disbursement__updated_at__lte=cutoff)
            )
            .distinct()
        )

        reconciled_count = 0
        for app in stuck_apps:
            with transaction.atomic():
                locked_app = (
                    LoanApplication.objects.select_for_update()
                    .filter(pk=app.pk, status='DISBURSING')
                    .first()
                )
                if not locked_app:
                    continue

                disbursement = (
                    Disbursement.objects.select_for_update()
                    .filter(application=locked_app)
                    .first()
                )

                if disbursement:
                    if disbursement.attempt_count >= disbursement.max_attempts:
                        disbursement.status = 'FAILED_FINAL'
                        target_status = 'DISBURSEMENT_FAILED'
                        reason = (
                            f'Reconciliation: Stuck in DISBURSING > {minutes}m; '
                            f'retry limit ({disbursement.max_attempts}) reached.'
                        )
                    else:
                        disbursement.status = 'RETRYING'
                        target_status = 'RETRYING'
                        reason = (
                            f'Reconciliation: Stuck in DISBURSING > {minutes}m; '
                            f'moved to RETRYING (attempt {disbursement.attempt_count}/{disbursement.max_attempts}).'
                        )
                    disbursement.failure_reason = reason
                    disbursement.save(update_fields=['status', 'failure_reason', 'updated_at'])
                else:
                    target_status = 'DISBURSEMENT_FAILED'
                    reason = f'Reconciliation: Stuck in DISBURSING > {minutes}m without a disbursement record.'

                sm_transition(locked_app, target_status, actor=None, reason=reason)
                retrying = target_status == 'RETRYING'
                notify_owner_event(
                    locked_app.user, 'DISBURSEMENT',
                    'Payment being retried' if retrying else 'Disbursement needs attention',
                    'We are retrying the payment automatically.'
                    if retrying else 'The payment could not be completed. Your loan is back under review.',
                    '/dashboard/loan', entity_id=locked_app.pk,
                    email_body='We are retrying your payment automatically.'
                    if retrying else 'Your payment could not be completed and the loan is back under review.',
                )
                reconciled_count += 1

        self.stdout.write(
            self.style.SUCCESS(f'Reconciled {reconciled_count} stuck disbursement(s).')
        )
