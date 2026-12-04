"""Enable Row Level Security on every table in the ``public`` schema.

Supabase auto-exposes the public schema through its Data API, so any table
without RLS is readable by anyone holding the project's anon key.  Django
connects as the table-owning role, and a table owner bypasses its own RLS
policies, so enabling RLS here closes the Data-API hole without affecting the
application.
"""
from django.core.management.base import BaseCommand
from django.db import connection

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


class Command(BaseCommand):
    help = 'Enable RLS on every table in the public schema (idempotent).'

    def handle(self, *args, **options):
        if connection.vendor != 'postgresql':
            self.stdout.write('Not a PostgreSQL backend; skipping.')
            return
        with connection.cursor() as cursor:
            cursor.execute(ENABLE_RLS_SQL)
        self.stdout.write(self.style.SUCCESS('Row Level Security enabled on all public tables.'))
        self.stdout.write(
            'Reminder: review Supabase Dashboard > Advisors > Security Advisor, and '
            'disable the Data API for any table the browser never queries directly.'
        )
