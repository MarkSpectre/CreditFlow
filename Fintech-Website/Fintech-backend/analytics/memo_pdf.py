from io import BytesIO
from xml.sax.saxutils import escape as _esc

from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from authentication.permissions import IsUnderwriterOrBankAdmin
from .explanation_service import generate_and_save
from .models import AIMemo, AuditLog, LoanApplication
from .scoping import user_bank
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


class MemoPdfView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsUnderwriterOrBankAdmin]

    def get(self, request, pk):
        application = LoanApplication.objects.filter(pk=pk, bank=user_bank(request.user)).first()
        if application is None:
            return Response({'error': {'code': 'NOT_FOUND',
                                       'message': 'Application not found.'}}, status=404)
        try:
            memo_row = AIMemo.objects.filter(
                application=application, language='en-IN',
            ).order_by('-created_at').first()
            if memo_row is None:
                generate_and_save(pk, request.user.id, 'loan_officer')
                memo_row = AIMemo.objects.filter(
                    application=application, language='en-IN',
                ).order_by('-created_at').first()
            memo = memo_row.memo
        except (LookupError, RuntimeError, ValueError) as exc:
            return Response({'error': {'code': 'MEMO_UNAVAILABLE', 'message': str(exc)}}, status=404)
        styles = getSampleStyleSheet()
        story = [
            Paragraph(f'Credit Memo - Application #{pk}', styles['Title']),
            Spacer(1, 12),
            Paragraph('Decision summary', styles['Heading2']),
            Paragraph(_esc(str(memo.get('decision_summary', ''))), styles['BodyText']),
            Paragraph('Top factors', styles['Heading2']),
        ]
        for factor in memo.get('risk_factors', [])[:5]:
            story.append(Paragraph(
                f"<b>{_esc(str(factor.get('feature', '')))}</b> "
                f"({_esc(str(factor.get('impact', '')))}) - "
                f"{_esc(str(factor.get('explanation', '')))}", styles['BodyText'],
            ))
        story.append(Paragraph('Policy citations', styles['Heading2']))
        citations = memo.get('policy_citations', [])
        for item in citations or []:
            label = item if isinstance(item, str) else item.get('clause_id', '')
            heading = '' if isinstance(item, str) else item.get('heading', '')
            story.append(Paragraph(f'{_esc(str(label))} - {_esc(str(heading))}', styles['BodyText']))
        if not citations:
            story.append(Paragraph('No policy citations recorded.', styles['BodyText']))
        events = AuditLog.objects.filter(entity='LoanApplication', entity_id=str(pk)).count()
        provenance = (
            f"Source: stored model output ({_esc(str(memo_row.model_name or 'template'))}) "
            f"generated {memo_row.created_at:%d %b %Y %H:%M}. "
            f"Source documents parsed: {application.stored_documents.count()}. "
            f"Audit events: {events}. Personal identifiers and contact details are omitted."
        )
        story += [Paragraph('Data provenance', styles['Heading2']),
                  Paragraph(provenance, styles['BodyText'])]
        buffer = BytesIO()
        SimpleDocTemplate(buffer, pagesize=A4, title=f'Credit memo {pk}').build(story)
        response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="credit-memo-{pk}.pdf"'
        return response
