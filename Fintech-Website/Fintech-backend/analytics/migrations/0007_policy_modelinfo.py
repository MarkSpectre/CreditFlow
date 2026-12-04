from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def seed_policy_and_model(apps, schema_editor):
    User = apps.get_model('auth', 'User')
    Policy = apps.get_model('analytics', 'Policy')
    ModelInfo = apps.get_model('analytics', 'ModelInfo')
    user = User.objects.order_by('id').first()
    if not user:
        return
    Policy.objects.create(
        version='policy-2026.01', min_score=660, min_dscr='1.00',
        max_amount='1000000', maker_checker_threshold='100000',
        sla_hours=48, is_active=True, created_by=user,
        tier_rules={
            'A': {'min_score': 760, 'rate': '10.5', 'max_amount': '1000000'},
            'B': {'min_score': 680, 'rate': '12.5', 'max_amount': '750000'},
            'C': {'min_score': 620, 'rate': '14.5', 'max_amount': '500000'},
            'D': {'min_score': 300, 'rate': '17.5', 'max_amount': '250000'},
        },
        auto_decision_rules={'enabled': False},
    )
    ModelInfo.objects.create(
        version='XGBoost_v3.4_SHAP', auc='0.9120', ks='0.7340', is_active=True,
        feature_importances=[
            {'feature': 'payment_history', 'importance': 0.24},
            {'feature': 'debt_to_income', 'importance': 0.19},
            {'feature': 'gst_compliance', 'importance': 0.16},
            {'feature': 'cashflow_stability', 'importance': 0.14},
        ],
        drift=[{'period': '2026-Q1', 'psi': 0.08}, {'period': '2026-Q2', 'psi': 0.11}],
    )


class Migration(migrations.Migration):
    dependencies = [('analytics', '0006_reporting_views')]
    operations = [
        migrations.AddField(
            model_name='decision', name='policy_version',
            field=models.CharField(blank=True, max_length=40),
        ),
        migrations.CreateModel(
            name='Policy',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('version', models.CharField(max_length=40, unique=True)),
                ('min_score', models.PositiveIntegerField(default=660)),
                ('min_dscr', models.DecimalField(decimal_places=2, default=1.0, max_digits=6)),
                ('max_amount', models.DecimalField(decimal_places=2, default=1000000, max_digits=14)),
                ('tier_rules', models.JSONField(default=dict)),
                ('sla_hours', models.PositiveIntegerField(default=48)),
                ('maker_checker_threshold', models.DecimalField(decimal_places=2, default=100000, max_digits=14)),
                ('auto_decision_rules', models.JSONField(blank=True, default=dict)),
                ('is_active', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('created_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='created_policies', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-created_at']},
        ),
        migrations.CreateModel(
            name='ModelInfo',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('version', models.CharField(max_length=40, unique=True)),
                ('auc', models.DecimalField(blank=True, decimal_places=4, max_digits=5, null=True)),
                ('ks', models.DecimalField(blank=True, decimal_places=4, max_digits=5, null=True)),
                ('feature_importances', models.JSONField(default=list)),
                ('drift', models.JSONField(default=list)),
                ('is_active', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.RunPython(seed_policy_and_model, migrations.RunPython.noop),
    ]
