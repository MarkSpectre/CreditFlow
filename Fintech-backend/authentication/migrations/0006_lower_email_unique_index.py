from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ('authentication', '0005_profile_role_bank_constraint'),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                DO $$
                DECLARE duplicate_emails text;
                BEGIN
                    SELECT string_agg(email, ', ' ORDER BY email)
                    INTO duplicate_emails
                    FROM (
                        SELECT lower(email) AS email
                        FROM auth_user
                        WHERE email IS NOT NULL AND email <> ''
                        GROUP BY lower(email)
                        HAVING COUNT(*) > 1
                    ) duplicates;
                    IF duplicate_emails IS NOT NULL THEN
                        RAISE EXCEPTION 'Duplicate case-insensitive emails prevent unique index: %',
                            duplicate_emails;
                    END IF;
                END $$;
            """,
            reverse_sql="DROP INDEX IF EXISTS auth_user_lower_email_unique;",
        ),
        migrations.RunSQL(
            sql=(
                "CREATE UNIQUE INDEX IF NOT EXISTS auth_user_lower_email_unique "
                "ON auth_user (LOWER(email));"
            ),
            reverse_sql="DROP INDEX IF EXISTS auth_user_lower_email_unique;",
        ),
    ]
