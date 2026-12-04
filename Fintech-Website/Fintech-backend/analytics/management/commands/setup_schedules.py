"""Register the recurring django-q schedules.

Later parts add their own commands to this same file; update_or_create keeps
repeated runs idempotent. Requires no system cron — qcluster enqueues these.
"""
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django_q.models import Schedule


def run_reconcile_disbursements():
    """Entry point for the scheduler (django-q passes no positional args)."""
    call_command('reconcile_disbursements')


def run_expire_info_requests():
    call_command('expire_info_requests')


def run_check_sla():
    call_command('check_sla')


SCHEDULES = {
    'reconcile_disbursements': {
        'func': 'analytics.management.commands.setup_schedules.run_reconcile_disbursements',
        'args': '',
        'kwargs': '',
        'schedule_type': Schedule.MINUTES,
        'minutes': 10,
        'repeats': -1,
    },
    'expire_info_requests': {
        'func': 'analytics.management.commands.setup_schedules.run_expire_info_requests',
        'args': '',
        'kwargs': '',
        'schedule_type': Schedule.DAILY,
        'repeats': -1,
    },
    'check_sla': {
        'func': 'analytics.management.commands.setup_schedules.run_check_sla',
        'args': '',
        'kwargs': '',
        'schedule_type': Schedule.HOURLY,
        'repeats': -1,
    },
}


class Command(BaseCommand):
    help = 'Create or update recurring django-q schedules (idempotent).'

    def handle(self, *args, **options):
        for name, defaults in SCHEDULES.items():
            _, created = Schedule.objects.update_or_create(name=name, defaults=defaults)
            cadence = (f"every {defaults['minutes']} minutes"
                       if defaults['schedule_type'] == Schedule.MINUTES else 'hourly/daily')
            self.stdout.write(
                f"{'Created' if created else 'Updated'} schedule {name} ({cadence})"
            )
