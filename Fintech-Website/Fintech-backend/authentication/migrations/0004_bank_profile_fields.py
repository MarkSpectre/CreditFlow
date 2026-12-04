import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('authentication', '0003_alter_profile_role'),
    ]

    operations = [
        migrations.CreateModel(
            name='Bank',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=255, unique=True)),
                ('code', models.CharField(max_length=20, unique=True)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('created_by', models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                    related_name='created_banks', to=settings.AUTH_USER_MODEL,
                )),
            ],
        ),
        migrations.AlterField(
            model_name='profile',
            name='role',
            field=models.CharField(
                choices=[
                    ('BUSINESS_OWNER', 'Business Owner'),
                    ('JUNIOR_UNDERWRITER', 'Junior Underwriter'),
                    ('SENIOR_UNDERWRITER', 'Senior Underwriter'),
                    ('BANK_ADMIN', 'Bank Admin'),
                    ('PLATFORM_ADMIN', 'Platform Admin'),
                ],
                default='BUSINESS_OWNER',
                max_length=30,
            ),
        ),
        migrations.AddField(
            model_name='profile',
            name='bank',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name='profiles', to='authentication.bank',
            ),
        ),
        migrations.AddField(
            model_name='profile',
            name='must_change_password',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='profile',
            name='temp_password_expires_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='profile',
            name='created_by',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name='created_profiles', to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name='profile',
            name='failed_login_count',
            field=models.IntegerField(default=0),
        ),
        migrations.AddField(
            model_name='profile',
            name='locked_until',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
