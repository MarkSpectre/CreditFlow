"""Send a test email through the configured backend (Brevo)."""
from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Verify that staff credential emails can be delivered.'

    def add_arguments(self, parser):
        parser.add_argument('email')

    def handle(self, *args, **options):
        email = options['email'].strip()
        if not email:
            raise CommandError('email is required')
        try:
            send_mail(
                'CreditFlow email test',
                'If you received this, staff credential emails will reach this inbox.',
                settings.DEFAULT_FROM_EMAIL,
                [email],
                fail_silently=False,
            )
        except Exception as exc:
            raise CommandError(f'Email delivery failed: {exc}') from exc
        self.stdout.write(self.style.SUCCESS(f'Test email sent to {email}'))
