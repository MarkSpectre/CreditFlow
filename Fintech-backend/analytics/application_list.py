import csv
import io
from django.contrib.auth.models import User
from django.db import models
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from authentication.permissions import IsUnderwriterOrBankAdmin
from .loan_math import dscr as _dscr
from .models import LoanApplication, SavedFilter
from .scoping import user_bank
from .services import calculate_credit_score


APPLICATION_ACCESS_ROLES = {'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER', 'BANK_ADMIN'}
PENDING_STATUSES = {'SUBMITTED', 'UNDER_REVIEW', 'PRE_APPROVED', 'INFO_REQUESTED'}
APPROVED_STATUSES = {'APPROVED', 'DISBURSING', 'DISBURSED'}
SORT_FIELDS = {
    'created_at': 'created_at',
    'submitted_date': 'created_at',
    'requested_amount': 'requested_amount',
    'status': 'status',
    'risk_tier': 'risk_tier',
}


def _role(user):
    return getattr(getattr(user, 'profile', None), 'role', None)


def _sla(application):
    if not application.sla_due_at:
        return {'status': 'GREEN', 'hours_left': None}
    hours = (application.sla_due_at - timezone.now()).total_seconds() / 3600
    return {
        'status': 'RED' if hours <= 0 else 'AMBER' if hours <= 8 else 'GREEN',
        'hours_left': round(hours, 1),
    }


def _serialize(application):
    profile = getattr(application.user, 'business_profile', None)
    score = calculate_credit_score(profile).get('score', 0) if profile else 0
    income = application.monthly_income or (profile.monthly_cashflow if profile else 0)
    dscr = float(_dscr(income, application.existing_emi + application.monthly_installment))
    sla = _sla(application)
    return {
        'id': application.id,
        'applicant': {
            'id': application.user_id,
            'name': application.user.get_full_name() or application.user.username,
            'email': application.user.email,
            'company_name': profile.company_name if profile else 'N/A',
            'industry': profile.industry if profile else 'N/A',
        },
        'requested_amount': application.requested_amount,
        'approved_amount': application.approved_amount,
        'loan_purpose': application.loan_purpose,
        'tenure_months': application.tenure_months,
        'status': application.status,
        'risk_tier': application.risk_tier,
        'applicant_credit_score': score,
        'dscr': dscr,
        'submitted_date': application.created_at.isoformat(),
        'assignee': application.assignee.get_full_name() if application.assignee else None,
        'assignee_id': application.assignee_id,
        'sla_status': sla['status'],
        'sla_hours_left': sla['hours_left'],
    }


def _queryset(request):
    query = LoanApplication.objects.select_related('user__business_profile', 'assignee').filter(
        bank=user_bank(request.user),
    )
    status_filter = request.query_params.get('status')
    if status_filter and status_filter != 'ALL':
        query = query.filter(status=status_filter)
    search = request.query_params.get('search', '').strip()
    if search:
        query = query.filter(
            models.Q(user__first_name__icontains=search)
            | models.Q(user__last_name__icontains=search)
            | models.Q(user__email__icontains=search)
            | models.Q(user__business_profile__company_name__icontains=search)
        )
    assignee = request.query_params.get('assignee')
    if assignee == 'me':
        query = query.filter(assignee=request.user)
    elif assignee == 'unassigned':
        query = query.filter(assignee__isnull=True)
    sort = SORT_FIELDS.get(request.query_params.get('sort', 'created_at'), 'created_at')
    if request.query_params.get('order') == 'asc':
        query = query.order_by(sort)
    else:
        query = query.order_by(f'-{sort}')
    return query


class ApplicationListView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsUnderwriterOrBankAdmin]

    def _authorize(self, request):
        return _role(request.user) in APPLICATION_ACCESS_ROLES

    def get(self, request):
        if not self._authorize(request):
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Underwriting role required.'}}, status=403)
        if request.query_params.get('export') == 'csv':
            response = HttpResponse(content_type='text/csv')
            response['Content-Disposition'] = 'attachment; filename="creditflow-applications.csv"'
            writer = csv.writer(response)
            writer.writerow(['id', 'company', 'applicant', 'amount', 'status', 'score', 'dscr', 'submitted_date', 'assignee', 'sla'])
            for application in _queryset(request):
                row = _serialize(application)
                writer.writerow([
                    row['id'], row['applicant']['company_name'], row['applicant']['name'],
                    row['requested_amount'], row['status'], row['applicant_credit_score'],
                    row['dscr'], row['submitted_date'], row['assignee'] or '', row['sla_status'],
                ])
            return response
        try:
            page = max(1, int(request.query_params.get('page', 1)))
            page_size = min(100, max(1, int(request.query_params.get('page_size', 25))))
        except ValueError:
            return Response({'error': {'code': 'INVALID_PAGINATION', 'message': 'Page and page_size must be integers.'}}, status=400)
        query = _queryset(request)
        total = query.count()
        start = (page - 1) * page_size
        applications = list(query[start:start + page_size])
        return Response({
            'applications': [_serialize(application) for application in applications],
            'pagination': {'page': page, 'page_size': page_size, 'total': total, 'pages': (total + page_size - 1) // page_size},
            'last_synced_at': timezone.now().isoformat(),
        })

    def post(self, request):
        if _role(request.user) != 'SENIOR_UNDERWRITER':
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Senior underwriting role required.'}}, status=403)
        ids = request.data.get('application_ids', [])
        assignee_id = request.data.get('assignee_id', request.user.id)
        if not isinstance(ids, list) or not ids:
            return Response({'error': {'code': 'INVALID_APPLICATIONS', 'message': 'application_ids must be a non-empty list.'}}, status=400)
        try:
            assignee = User.objects.get(pk=assignee_id)
        except (User.DoesNotExist, TypeError, ValueError):
            return Response({'error': {'code': 'INVALID_ASSIGNEE', 'message': 'Assignee not found.'}}, status=400)
        updated = LoanApplication.objects.filter(pk__in=ids).update(assignee=assignee, updated_at=timezone.now())
        return Response({'updated_count': updated, 'assignee_id': assignee.id})


class ApplicationStatsView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsUnderwriterOrBankAdmin]

    def get(self, request):
        if _role(request.user) not in APPLICATION_ACCESS_ROLES:
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Underwriting role required.'}}, status=403)
        query = _queryset(request)
        pending = query.filter(status__in=PENDING_STATUSES).count()
        approved = query.filter(status__in=APPROVED_STATUSES)
        profiles = query.select_related('user__business_profile')
        scores = []
        for application in profiles:
            profile = getattr(application.user, 'business_profile', None)
            if profile:
                scores.append(calculate_credit_score(profile).get('score', 0))
        return Response({
            'total': query.count(),
            'pending_review': pending,
            'capital_approved': sum(application.approved_amount or 0 for application in approved),
            'avg_score': round(sum(scores) / len(scores), 2) if scores else None,
        })


class SavedFilterView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({'presets': [
            {'id': item.id, 'name': item.name, 'filters': item.filters}
            for item in request.user.saved_filters.all()
        ]})

    def post(self, request):
        name = str(request.data.get('name', '')).strip()
        filters = request.data.get('filters', {})
        if not name or not isinstance(filters, dict):
            return Response({'error': {'code': 'INVALID_PRESET', 'message': 'A name and filter object are required.'}}, status=400)
        preset, _ = SavedFilter.objects.update_or_create(
            user=request.user, name=name, defaults={'filters': filters},
        )
        return Response({'id': preset.id, 'name': preset.name, 'filters': preset.filters}, status=201)
