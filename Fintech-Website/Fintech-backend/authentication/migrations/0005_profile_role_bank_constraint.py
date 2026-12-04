from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('authentication', '0004_bank_profile_fields'),
        ('analytics', '0013_bank_backfill'),
    ]

    operations = [
        migrations.AddConstraint(
            model_name='profile',
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(role='BUSINESS_OWNER', bank__isnull=True)
                    | models.Q(role='PLATFORM_ADMIN', bank__isnull=True)
                    | models.Q(
                        role__in=[
                            'BANK_ADMIN',
                            'JUNIOR_UNDERWRITER',
                            'SENIOR_UNDERWRITER',
                        ],
                        bank__isnull=False,
                    )
                ),
                name='profile_role_bank_consistency',
            ),
        ),
    ]
