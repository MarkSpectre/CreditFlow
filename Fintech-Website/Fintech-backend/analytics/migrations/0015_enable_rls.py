from django.db import migrations

ENABLE_RLS_SQL = """
DO $$
DECLARE
    tbl RECORD;
BEGIN
    FOR tbl IN
        SELECT tablename
        FROM pg_tables
        WHERE schemaname = 'public'
    LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', tbl.tablename);
    END LOOP;
END
$$;
"""


def enable_rls(apps, schema_editor):
    """Enable RLS on every public table so Supabase's Data API exposes nothing.

    Django connects as the table owner, and an owner bypasses its own RLS
    policies, so the application keeps working unchanged.
    """
    if schema_editor.connection.vendor != 'postgresql':
        return
    # A raw cursor keeps psycopg from treating the ``%I`` in the DO block as a
    # parameter placeholder.
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(ENABLE_RLS_SQL)


class Migration(migrations.Migration):

    dependencies = [
        ('analytics', '0014_auditlog_bank'),
    ]

    operations = [
        migrations.RunPython(enable_rls, migrations.RunPython.noop),
    ]
