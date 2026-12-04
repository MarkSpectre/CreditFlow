from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ('analytics', '0023_notification_link_and_more'),
    ]

    operations = [
        migrations.RenameField(
            model_name='loanapplication',
            old_name='assignee',
            new_name='assigned_to',
        ),
    ]
