import csv
import io
import json
from django.http import HttpResponse
from django.utils.dateparse import parse_datetime
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from authentication.models import Profile
from .models import AuditLog, Decision, LoanApplication


def _can_view(user):
    try:
        return Profile.objects.get(user=user).role in {'SENIOR_UNDERWRITER', 'ADMIN'}
    except Profile.DoesNotExist:
        return False


def _queryset(request):
    query = AuditLog.objects.select_related('actor').all()
    for field in ('action', 'entity', 'entity_id'):
        value = request.query_params.get(field)
        if value:
            query = query.filter(**{field: value})
    actor = request.query_params.get('actor')
    if actor:
        query = query.filter(actor__username=actor)
    start = parse_datetime(request.query_params.get('start', ''))
    end = parse_datetime(request.query_params.get('end', ''))
    if start:
        query = query.filter(created_at__gte=start)
    if end:
        query = query.filter(created_at__lte=end)
    return query


class AuditLogView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _can_view(request.user):
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Audit access requires senior underwriting or admin access.'}},
                            status=403)
        records = list(_queryset(request)[:500])
        if request.query_params.get('export') == 'csv':
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(['id', 'actor', 'action', 'entity', 'entity_id', 'before', 'after', 'reason', 'ip', 'created_at'])
            for record in records:
                writer.writerow([
                    record.id, record.actor.username if record.actor else 'system',
                    record.action, record.entity, record.entity_id,
                    json.dumps(record.before_json, sort_keys=True),
                    json.dumps(record.after_json, sort_keys=True),
                    record.reason, record.ip or '', record.created_at.isoformat(),
                ])
            response = HttpResponse(output.getvalue(), content_type='text/csv')
            response['Content-Disposition'] = 'attachment; filename="creditflow-audit-log.csv"'
            return response
        return Response({'audit_logs': [{
            'id': record.id,
            'actor': record.actor.username if record.actor else 'system',
            'action': record.action,
            'entity': record.entity,
            'entity_id': record.entity_id,
            'before': record.before_json,
            'after': record.after_json,
            'reason': record.reason,
            'ip': record.ip,
            'created_at': record.created_at.isoformat(),
        } for record in records]})


def _pdf_response(title, lines, filename):
    safe_lines = [str(line).replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)') for line in lines]
    stream = 'BT /F1 11 Tf 50 760 Td\n'
    stream += f'({title}) Tj 0 -18 Td\n'
    for line in safe_lines:
        stream += f'({line[:115]}) Tj 0 -16 Td\n'
    stream += 'ET'
    objects = [
        '<< /Type /Catalog /Pages 2 0 R >>',
        '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
        '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        f'<< /Length {len(stream.encode("latin-1"))} >>\nstream\n{stream}\nendstream',
    ]
    pdf = '%PDF-1.4\n'
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(pdf.encode('latin-1')))
        pdf += f'{index} 0 obj\n{obj}\nendobj\n'
    xref = len(pdf.encode('latin-1'))
    pdf += f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'
    pdf += ''.join(f'{offset:010d} 00000 n \n' for offset in offsets[1:])
    pdf += f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF'
    response = HttpResponse(pdf.encode('latin-1'), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


class DecisionReportView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        if not _can_view(request.user):
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Decision reports require senior underwriting or admin access.'}},
                            status=403)
        try:
            application = LoanApplication.objects.select_related('user', 'user__business_profile').get(pk=pk)
        except LoanApplication.DoesNotExist:
            return Response({'error': {'code': 'NOT_FOUND', 'message': 'Loan application not found.'}}, status=404)
        decisions = application.decisions.select_related('actor').all()
        lines = [
            f'Application #{application.pk}',
            f'Applicant: {application.user.get_full_name() or application.user.username}',
            f'Status: {application.status}',
            f'Requested amount: {application.requested_amount:.2f}',
            f'Approved amount: {application.approved_amount:.2f}',
            f'Risk tier: {application.risk_tier}',
            f'Interest rate: {application.interest_rate:.3f}%',
            f'Monthly installment: {application.monthly_installment:.2f}',
            '',
            'Decision history:',
        ]
        for decision in decisions:
            lines.append(
                f'{decision.created_at.isoformat()} {decision.action} by {decision.actor.username}; '
                f'notes: {decision.notes or "-"}'
            )
        return _pdf_response(f'CreditFlow Decision Report - Application #{application.pk}', lines,
                            f'creditflow-decision-{application.pk}.pdf')
