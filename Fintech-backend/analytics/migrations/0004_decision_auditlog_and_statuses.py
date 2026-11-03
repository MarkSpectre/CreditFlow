from django.db import migrations, models
import django.db.models.deletion
from django.conf import settings


class Migration(migrations.Migration):
    dependencies = [('analytics', '0003_transaction')]

    operations = [
        migrations.AlterField(
            model_name='loanapplication', name='status',
            field=models.CharField(choices=[
                ('SUBMITTED', 'Submitted'), ('INFO_REQUESTED', 'More Information Requested'),
                ('COUNTER_OFFERED', 'Counter Offered'), ('PENDING_SECOND_APPROVAL', 'Pending Second Approval'),
                ('APPROVED', 'Approved'), ('DISBURSING', 'Disbursing'), ('DISBURSED', 'Disbursed'),
                ('DISBURSEMENT_FAILED', 'Disbursement Failed'), ('PRE_APPROVED', 'Pre-Approved with Adjustments'),
                ('UNDER_REVIEW', 'Under Review'), ('REJECTED', 'Rejected'), ('ESCALATED', 'Escalated'),
            ], default='UNDER_REVIEW', max_length=30),
        ),
        migrations.CreateModel(
            name='Decision',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('action', models.CharField(choices=[('APPROVE', 'Approve'), ('COUNTER_OFFER', 'Counter offer'), ('REJECT', 'Reject'), ('REQUEST_INFO', 'Request more information'), ('ESCALATE', 'Escalate'), ('SECOND_APPROVE', 'Second approval')], max_length=30)),
                ('approved_amount', models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ('tenure_months', models.PositiveIntegerField(blank=True, null=True)),
                ('interest_rate', models.DecimalField(blank=True, decimal_places=3, max_digits=6, null=True)),
                ('conditions', models.JSONField(blank=True, default=list)),
                ('reason_codes', models.JSONField(blank=True, default=list)),
                ('notes', models.TextField(blank=True)),
                ('ml_override_justification', models.TextField(blank=True)),
                ('requires_second_approval', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('actor', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='loan_decisions', to=settings.AUTH_USER_MODEL)),
                ('application', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='decisions', to='analytics.loanapplication')),
                ('second_approver', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='second_approved_decisions', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-created_at']},
        ),
        migrations.CreateModel(
            name='AuditLog',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('action', models.CharField(max_length=80)), ('entity', models.CharField(max_length=80)),
                ('entity_id', models.CharField(max_length=80)), ('before_json', models.JSONField(blank=True, default=dict)),
                ('after_json', models.JSONField(blank=True, default=dict)), ('reason', models.TextField(blank=True)),
                ('ip', models.GenericIPAddressField(blank=True, null=True)), ('created_at', models.DateTimeField(auto_now_add=True)),
                ('actor', models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='audit_events', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-created_at']},
        ),
    ]
