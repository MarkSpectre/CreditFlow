from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from authentication.models import bank_settings
from authentication.permissions import IsApplicationViewer, IsUnderwriter
from .loan_math import dscr as _dscr
from .models import (
    ActivityEvent, AuditLog, CreditScore, Document, FinancialSnapshot,
    LoanApplication, Note,
)
from .scoping import IsApplicationParticipant, user_bank
from .services import calculate_credit_score


APPLICATION_ACCESS_ROLES = {'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER', 'BANK_ADMIN'}


def _banked(request):
    return LoanApplication.objects.filter(bank=user_bank(request.user))


def _visible(request):
    """Applications the requester may see: their own, or their bank's."""
    role = getattr(getattr(request.user, 'profile', None), 'role', None)
    if role == 'BUSINESS_OWNER':
        return LoanApplication.objects.filter(user=request.user)
    return _banked(request)


def _authorized(request):
    return getattr(getattr(request.user, 'profile', None), 'role', None) in APPLICATION_ACCESS_ROLES


def _masked(value):
    value = str(value or '')
    if len(value) <= 4:
        return '••••'
    return f'{value[:2]}{"•" * max(4, len(value) - 4)}{value[-2:]}'


def _score_for(application, rerun=False):
    profile = getattr(application.user, 'business_profile', None)
    result = calculate_credit_score(profile)
    score = result.get('score', 0)
    tier = 'Tier A - Low Risk' if score >= 760 else 'Tier B - Moderate Risk' if score >= 680 else 'Tier C - Standard Risk'
    contributions = [{
        'feature': item.get('name', item.get('id', 'Feature')),
        'impact': item.get('impact', 0),
        'direction': item.get('type', 'positive'),
        'plain_text': item.get('tooltip', 'Model contribution recorded.'),
        'value': item.get('value'),
    } for item in result.get('drivers', [])[:8]]
    shap = {
        'contributions': contributions,
        'rule_adjustments': result.get('rule_adjustments', []),
        'pd': result.get('pd'),
        'model_version': result.get('model_version', 'rules-v1'),
    }
    version = result.get('model_version', 'rules-v1')
    latest_score = CreditScore.objects.filter(application=application).first()
    if rerun or latest_score is None:
        return CreditScore.objects.create(
            application=application, score=score, model_version=version,
            tier=tier, shap_json=shap,
        )
    if latest_score.score != score or latest_score.tier != tier or latest_score.shap_json != shap:
        latest_score.score = score
        latest_score.tier = tier
        latest_score.model_version = version
        latest_score.shap_json = shap
        latest_score.save(update_fields=['score', 'tier', 'model_version', 'shap_json'])
    return latest_score


def _ensure_financials(application):
    existing = FinancialSnapshot.objects.filter(application=application)
    if existing.exists():
        return list(existing)
    profile = getattr(application.user, 'business_profile', None)
    base = Decimal(str(getattr(profile, 'monthly_cashflow', application.monthly_income) or application.monthly_income))
    start = date.today().replace(day=1)
    rows = []
    for offset in range(11, -1, -1):
        month = start - timedelta(days=offset * 30)
        revenue = (base * Decimal('1.45') * (Decimal('0.96') + Decimal(str((application.pk + offset) % 9)) / Decimal('100'))).quantize(Decimal('0.01'))
        expenses = (revenue * Decimal('0.58')).quantize(Decimal('0.01'))
        noi = revenue - expenses
        rows.append(FinancialSnapshot(
            application=application, month=month, revenue=revenue,
            operating_expenses=expenses, net_operating_income=noi,
            debt_service=Decimal(str(application.existing_emi or 0)) + Decimal(str(application.monthly_installment or 0)),
        ))
    FinancialSnapshot.objects.bulk_create(rows, ignore_conflicts=True)
    return list(FinancialSnapshot.objects.filter(application=application))


def _serialize(application, score):
    profile = getattr(application.user, 'business_profile', None)
    snapshots = _ensure_financials(application)
    debt_service = Decimal(str(application.existing_emi or 0)) + Decimal(str(application.monthly_installment or 0))
    income = Decimal(str(application.monthly_income or getattr(profile, 'monthly_cashflow', 0) or 0))
    dscr = _dscr(income, debt_service)
    policy_min = bank_settings(application.bank).min_dscr_auto_approve
    documents = [{
        'id': item.id, 'name': item.name, 'type': item.document_type, 'size': item.size,
        'verified': item.status == 'VERIFIED', 'status': item.status, 'source': 'application',
        'rejection_reason': item.rejection_reason,
    } for item in application.documents.all()]
    for uploaded_file in getattr(profile, 'uploaded_files_json', []) if profile else []:
        file_data = uploaded_file if isinstance(uploaded_file, dict) else {'name': str(uploaded_file)}
        documents.append({
            'id': None,
            'name': file_data.get('name', 'Applicant upload'),
            'type': file_data.get('type', 'OTHER'),
            'size': file_data.get('size', 'Size unavailable'),
            'verified': False,
            'status': 'PENDING',
            'source': 'business_profile',
            'rejection_reason': '',
        })
    notes = [{
        'id': item.id, 'author': item.author.get_full_name() or item.author.username,
        'text': item.text, 'timestamp': item.created_at.isoformat(),
    } for item in application.notes.select_related('author').all()]
    timeline = [{
        'action': item.action, 'actor': item.actor.get_full_name() if item.actor else 'System',
        'timestamp': item.created_at.isoformat(),
    } for item in application.activity_events.select_related('actor').all()]
    comparable = []
    if profile:
        for item in LoanApplication.objects.select_related('user__business_profile').filter(
            bank=application.bank, user__business_profile__industry=profile.industry,
        ).exclude(pk=application.pk).order_by('-created_at')[:5]:
            comparable.append({
                'id': item.id, 'company': item.user.business_profile.company_name,
                'amount': item.requested_amount, 'score': _score_for(item).score, 'outcome': item.status,
            })
    return {
        'id': application.id, 'status': application.status,
        'requested_amount': application.requested_amount, 'approved_amount': application.approved_amount,
        'currency': 'INR', 'tenure_months': application.tenure_months, 'loan_purpose': application.loan_purpose,
        'applicant': {
            'id': application.user_id, 'name': application.user.get_full_name() or application.user.username,
            'email': application.user.email, 'company_name': profile.company_name if profile else 'N/A',
            'industry': profile.industry if profile else 'N/A',
            'gst_pan_masked': f'GSTIN: {_masked(profile.tax_id if profile else "")}',
            'annual_revenue': profile.annual_revenue if profile else 0,
            'monthly_cashflow': profile.monthly_cashflow if profile else 0,
        },
        'credit_score_data': {
            'score': score.score, 'max_score': 850, 'tier': score.tier,
            'model_version': score.model_version,
            'history': [{
                'version': item.model_version, 'score': item.score, 'date': item.created_at.date().isoformat(),
            } for item in CreditScore.objects.filter(application=application)],
        },
        'shap_factors': score.shap_json,
        'financials': [{
            'month': item.month.isoformat(), 'revenue': float(item.revenue),
            'operating_expenses': float(item.operating_expenses),
            'net_operating_income': float(item.net_operating_income),
            'debt_service': float(item.debt_service),
        } for item in snapshots],
        'dscr_breakdown': {
            'current_dscr': float(dscr), 'policy_minimum': float(policy_min),
            'net_operating_income': float(snapshots[-1].net_operating_income if snapshots else income),
            'total_debt_service': float(debt_service),
            'status': 'PASS' if dscr >= policy_min else 'FAIL',
        },
        'data_provenance': {
            'verified_total': float(sum(t.amount for t in application.user.transactions.filter(is_verified=True))),
            'unverified_total': float(sum(t.amount for t in application.user.transactions.filter(is_verified=False))),
            'verified_count': application.user.transactions.filter(is_verified=True).count(),
            'unverified_count': application.user.transactions.filter(is_verified=False).count(),
            'months_covered': len({str(t.date)[:7] for t in application.user.transactions.filter(is_verified=True) if len(str(t.date)) >= 7}),
            'is_verified': len({str(t.date)[:7] for t in application.user.transactions.filter(is_verified=True) if len(str(t.date)) >= 7}) >= 3,
        },
        'documents': documents, 'notes': notes, 'timeline': timeline,
        'comparable_applications': comparable,
    }


class ApplicationDetailView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsApplicationViewer, IsApplicationParticipant]

    def get(self, request, pk):
        application = get_object_or_404(
            _visible(request).select_related('user__business_profile').prefetch_related(
                'credit_scores', 'documents', 'notes__author', 'activity_events__actor', 'financial_snapshots',
            ),
            pk=pk,
        )
        self.check_object_permissions(request, application)
        score = _score_for(application)
        return Response(_serialize(application, score))


class ApplicationScoreView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsUnderwriter]

    def post(self, request, pk):
        if not _authorized(request):
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Underwriting role required.'}}, status=403)
        application = get_object_or_404(_banked(request), pk=pk)
        score = _score_for(application, rerun=True)
        ActivityEvent.objects.create(application=application, action='Credit score re-run', actor=request.user)
        return Response({'score': score.score, 'tier': score.tier, 'model_version': score.model_version})


class ApplicationDocumentView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsUnderwriter]

    def patch(self, request, pk, document_id):
        if not _authorized(request) or getattr(getattr(request.user, 'profile', None), 'role', '') == 'JUNIOR_UNDERWRITER':
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Senior underwriting or admin role required.'}}, status=403)
        document = get_object_or_404(Document, pk=document_id, application__in=_banked(request))
        decision = str(request.data.get('status', '')).upper()
        if decision not in {'VERIFIED', 'REJECTED'}:
            return Response({'error': {'code': 'INVALID_STATUS', 'message': 'Status must be VERIFIED or REJECTED.'}}, status=400)
        document.status = decision
        document.rejection_reason = str(request.data.get('rejection_reason', '')).strip() if decision == 'REJECTED' else ''
        document.verified_by = request.user
        document.save()
        ActivityEvent.objects.create(
            application=document.application, action=f'Document {decision.lower()}: {document.name}', actor=request.user,
        )
        return Response({'id': document.id, 'status': document.status, 'rejection_reason': document.rejection_reason})


class ApplicationNoteView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsUnderwriter]

    def post(self, request, pk):
        if not _authorized(request):
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Underwriting role required.'}}, status=403)
        text = str(request.data.get('text', '')).strip()
        if not text:
            return Response({'error': {'code': 'INVALID_NOTE', 'message': 'Note text is required.'}}, status=400)
        application = get_object_or_404(_banked(request), pk=pk)
        note = Note.objects.create(application=application, author=request.user, text=text)
        ActivityEvent.objects.create(application=application, action='Internal note added', actor=request.user)
        return Response({
            'id': note.id, 'author': request.user.get_full_name() or request.user.username,
            'text': note.text, 'timestamp': note.created_at.isoformat(),
        }, status=201)
