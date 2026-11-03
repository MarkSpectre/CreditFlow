from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('authentication', '0002_profile_role'),
    ]

    operations = [
        migrations.AlterField(
            model_name='profile',
            name='role',
            field=models.CharField(
                choices=[
                    ('business_owner', 'Business Owner'),
                    ('loan_officer', 'Loan Officer'),
                    ('JUNIOR_UNDERWRITER', 'Junior Underwriter'),
                    ('SENIOR_UNDERWRITER', 'Senior Underwriter'),
                    ('ADMIN', 'Administrator'),
                ],
                default='business_owner',
                max_length=30,
            ),
        ),
    ]
