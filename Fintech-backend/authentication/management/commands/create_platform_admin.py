import getpass

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from authentication.models import Profile

MAX_PLATFORM_ADMINS = 2


class Command(BaseCommand):
    help = 'Create a PLATFORM_ADMIN account (max 2 allowed).'

    def add_arguments(self, parser):
        parser.add_argument('--email', required=True)
        parser.add_argument('--name', required=True)

    def handle(self, *args, **options):
        email = options['email'].strip().lower()
        name = options['name'].strip()
        if User.objects.filter(email__iexact=email).exists():
            raise CommandError('That email is already in use.')
        if Profile.objects.filter(role='PLATFORM_ADMIN').count() >= MAX_PLATFORM_ADMINS:
            raise CommandError(f'Refusing to create more than {MAX_PLATFORM_ADMINS} platform admins.')

        password = getpass.getpass('Password: ')
        confirm = getpass.getpass('Confirm password: ')
        if password != confirm:
            raise CommandError('Passwords do not match.')
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(' '.join(exc.messages))

        with transaction.atomic():
            user = User.objects.create_user(
                username=email, email=email, password=password, first_name=name,
            )
            Profile.objects.create(user=user, role='PLATFORM_ADMIN', must_change_password=False)
        self.stdout.write(self.style.SUCCESS(f'Platform admin created: {email}'))
