-- Replace the placeholder before running this file manually.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_roles
        WHERE rolname = 'powerbi_reader'
    ) THEN
        CREATE ROLE powerbi_reader LOGIN;
    END IF;
END
$$;

ALTER ROLE powerbi_reader
    LOGIN
    PASSWORD '<POWERBI_READER_PASSWORD>';

REVOKE ALL PRIVILEGES ON DATABASE postgres FROM powerbi_reader;
REVOKE ALL PRIVILEGES ON SCHEMA public FROM powerbi_reader;
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM powerbi_reader;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM powerbi_reader;
REVOKE ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public FROM powerbi_reader;

GRANT CONNECT ON DATABASE postgres TO powerbi_reader;
GRANT USAGE ON SCHEMA public TO powerbi_reader;
GRANT SELECT ON
    public.analytics_vw_application_funnel,
    public.analytics_vw_weekly_decisions,
    public.analytics_vw_capital_flow
TO powerbi_reader;
