import django.db.models.deletion
from django.db import migrations, models


def backfill_banks_and_roles(apps, schema_editor):
    User = apps.get_model('auth', 'User')
    Bank = apps.get_model('authentication', 'Bank')
    Profile = apps.get_model('authentication', 'Profile')
    LoanApplication = apps.get_model('analytics', 'LoanApplication')

    platform_ids = list(
        Profile.objects.filter(role='ADMIN').order_by('pk').values_list('pk', flat=True)[:2]
    )
    for profile in Profile.objects.all().iterator():
        if profile.role in ('business_owner', 'owner'):
            profile.role = 'BUSINESS_OWNER'
        elif profile.role == 'loan_officer':
            profile.role = 'SENIOR_UNDERWRITER'
        elif profile.role == 'ADMIN':
            profile.role = 'PLATFORM_ADMIN' if profile.pk in platform_ids else 'BANK_ADMIN'
        profile.save(update_fields=['role'])

    bank, _ = Bank.objects.get_or_create(name='Demo Bank', defaults={'code': 'DEMO'})
    if bank.code != 'DEMO':
        bank.code = 'DEMO'
        bank.save(update_fields=['code'])

    Profile.objects.filter(
        role__in=('BANK_ADMIN', 'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER'),
    ).update(bank=bank)
    LoanApplication.objects.all().update(bank=bank)


class Migration(migrations.Migration):
    dependencies = [
        ('analytics', '0012_policydocument_policychunk'),
        ('authentication', '0004_bank_profile_fields'),
    ]

    operations = [
        migrations.AddField(
            model_name='loanapplication',
            name='bank',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name='loan_applications', to='authentication.bank',
            ),
        ),
        migrations.RunPython(backfill_banks_and_roles, migrations.RunPython.noop),
    ]
