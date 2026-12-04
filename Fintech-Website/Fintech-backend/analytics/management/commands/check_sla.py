from django.core.management.base import BaseCommand

from analytics.notifications import notify_sla_breaches


class Command(BaseCommand):
    help = 'Notify bank admins about applications past their SLA deadline.'

    def handle(self, *args, **options):
        notify_sla_breaches()
        self.stdout.write(self.style.SUCCESS('SLA check complete.'))
