from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [('analytics', '0005_disbursement')]

    operations = [
        migrations.RunSQL(
            sql="""
                CREATE OR REPLACE VIEW analytics_vw_application_funnel AS
                SELECT status, COUNT(*) AS application_count
                FROM analytics_loanapplication GROUP BY status;
                CREATE OR REPLACE VIEW analytics_vw_weekly_decisions AS
                SELECT DATE_TRUNC('week', created_at)::date AS week_start,
                       COUNT(*) AS application_count,
                       COUNT(*) FILTER (WHERE status IN ('APPROVED','DISBURSING','DISBURSED')) AS approved_count
                FROM analytics_loanapplication GROUP BY 1;
                CREATE OR REPLACE VIEW analytics_vw_capital_flow AS
                SELECT DATE_TRUNC('month', created_at)::date AS month_start,
                       SUM(CASE WHEN status IN ('APPROVED','DISBURSING','DISBURSED') THEN approved_amount ELSE 0 END) AS approved_amount,
                       SUM(CASE WHEN status = 'DISBURSED' THEN approved_amount ELSE 0 END) AS disbursed_amount
                FROM analytics_loanapplication GROUP BY 1;
            """,
            reverse_sql="""
                DROP VIEW IF EXISTS analytics_vw_capital_flow;
                DROP VIEW IF EXISTS analytics_vw_weekly_decisions;
                DROP VIEW IF EXISTS analytics_vw_application_funnel;
            """,
        ),
    ]
