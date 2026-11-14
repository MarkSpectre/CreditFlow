import csv
import io
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from django.db.models import Count, Sum, Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from authentication.permissions import IsUnderwriterOrBankAdmin

from .models import Decision, Disbursement, LoanApplication
from .scoping import user_bank
from .services import calculate_credit_score


def _date_range(request):
    end = parse_date(request.query_params.get('to', '')) or timezone.localdate()
    start = parse_date(request.query_params.get('from', '')) or (end - timedelta(days=365))
    if start > end:
        raise ValueError('The start date must not be after the end date.')
    return start, end


def _applications(request, start, end):
    return LoanApplication.objects.select_related('user__business_profile').filter(
        bank=user_bank(request.user),
        created_at__date__gte=start, created_at__date__lte=end,
    )


def _week_label(value):
    return (value - timedelta(days=value.weekday())).isoformat()


def _analytics_payload(applications):
    applications = list(applications)
    status_counts = Counter(app.status for app in applications)
    approved_statuses = {'APPROVED', 'DISBURSING', 'DISBURSED'}
    approved = [app for app in applications if app.status in approved_statuses]
    disbursed = [app for app in applications if app.status == 'DISBURSED']

    weekly = defaultdict(lambda: {'applications': 0, 'approved': 0, 'decision_days': []})
    for app in applications:
        week = _week_label(app.created_at.date())
        weekly[week]['applications'] += 1
        if app.status in approved_statuses:
            weekly[week]['approved'] += 1
        decision = app.decisions.order_by('created_at').first()
        if decision:
            weekly[week]['decision_days'].append(
                max(0, (decision.created_at - app.created_at).total_seconds() / 86400)
            )
    weekly_rows = [{
        'week': week,
        'applications': row['applications'],
        'approved': row['approved'],
        'approval_rate': round(row['approved'] / row['applications'] * 100, 2) if row['applications'] else 0,
        'avg_decision_days': round(sum(row['decision_days']) / len(row['decision_days']), 2)
        if row['decision_days'] else None,
    } for week, row in sorted(weekly.items())]

    tiers = Counter((app.risk_tier or 'Unknown').split(' - ')[0] for app in applications)
    scores = [calculate_credit_score(getattr(app.user, 'business_profile', None)).get('score', 0) for app in applications]
    histogram = Counter((score // 50) * 50 for score in scores)

    industry = defaultdict(lambda: {'applications': 0, 'approved': 0})
    bands = defaultdict(lambda: {'applications': 0, 'approved': 0})
    for app in applications:
        profile = getattr(app.user, 'business_profile', None)
        industry_name = profile.industry if profile else 'Unknown'
        band = '0-50k' if app.requested_amount < 50000 else '50k-100k' if app.requested_amount < 100000 else '100k+'
        for target, key in ((industry, industry_name), (bands, band)):
            target[key]['applications'] += 1
            if app.status in approved_statuses:
                target[key]['approved'] += 1

    approved_total = sum(app.approved_amount or 0 for app in approved)
    disbursed_total = sum(app.approved_amount or 0 for app in disbursed)
    return {
        'funnel': [{'status': status, 'count': status_counts.get(status, 0)} for status, _ in LoanApplication.STATUS_CHOICES],
        'weekly_decisions': weekly_rows,
        'tier_distribution': [{'tier': key, 'count': value} for key, value in sorted(tiers.items())],
        'score_histogram': [{'bucket': f'{bucket}-{bucket + 49}', 'count': histogram[bucket]} for bucket in sorted(histogram)],
        'capital_trend': {'approved_amount': approved_total, 'disbursed_amount': disbursed_total},
        'approval_by_industry': [{'name': key, **value, 'approval_rate': round(value['approved'] / value['applications'] * 100, 2)}
                                 for key, value in sorted(industry.items())],
        'approval_by_loan_band': [{'name': key, **value, 'approval_rate': round(value['approved'] / value['applications'] * 100, 2)}
                                  for key, value in sorted(bands.items())],
        'totals': {'applications': len(applications), 'approved': len(approved), 'disbursed': len(disbursed)},
    }


class AnalyticsReportingView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsUnderwriterOrBankAdmin]

    def get(self, request):
        try:
            start, end = _date_range(request)
        except ValueError as exc:
            return Response({'error': {'code': 'INVALID_DATE_RANGE', 'message': str(exc)}}, status=400)
        payload = _analytics_payload(_applications(request, start, end))
        if request.query_params.get('export') != 'csv':
            return Response({'date_from': start.isoformat(), 'date_to': end.isoformat(), **payload})
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['section', 'name', 'count', 'approved', 'approval_rate'])
        for row in payload['funnel']:
            writer.writerow(['funnel', row['status'], row['count'], '', ''])
        for row in payload['approval_by_industry'] + payload['approval_by_loan_band']:
            writer.writerow(['approval_breakdown', row['name'], row['applications'], row['approved'], row['approval_rate']])
        response = HttpResponse(output.getvalue(), content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="creditflow-analytics.csv"'
        return response
