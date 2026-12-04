import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('analytics', '0013_bank_backfill'),
        ('authentication', '0004_bank_profile_fields'),
    ]

    operations = [
        migrations.AddField(
            model_name='auditlog',
            name='bank',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name='audit_events', to='authentication.bank',
            ),
        ),
    ]
