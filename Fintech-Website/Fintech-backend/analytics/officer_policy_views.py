from rest_framework.response import Response
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404

from authentication.permissions import IsUnderwriter

from .explanation_service import _application_input
from .models import LoanApplication
from .rag_service import rag_answer, retrieve
from .scoping import user_bank


class PolicyAssistantView(APIView):
    permission_classes = [IsUnderwriter]

    def post(self, request):
        question = str(request.data.get('question', '')).strip()
        if not question:
            return Response({'error': 'question is required.'}, status=400)
        application_context = None
        if request.data.get('application_id'):
            application = get_object_or_404(
                LoanApplication, pk=request.data['application_id'],
                bank=user_bank(request.user),
            )
            application_context = _application_input(application)
        bank = user_bank(request.user)
        try:
            chunks = retrieve(question, 'officer', bank=bank)
        except Exception:
            chunks = None
        answer = rag_answer(
            question,
            'officer',
            application_context=application_context,
            retrieved_chunks=chunks,
            bank=bank,
        )
        answer['clauses'] = chunks or []
        return Response(answer)


class ApplicationPolicyCheckView(APIView):
    permission_classes = [IsUnderwriter]

    def post(self, request, pk):
        application = get_object_or_404(
            LoanApplication, pk=pk, bank=user_bank(request.user),
        )
        context = _application_input(application)
        query = ' '.join(item['feature'] for item in context['shap_contributions'])
        chunks = retrieve(query, 'officer', bank=user_bank(request.user))
        return Response({
            'matched_clauses': chunks,
            'suggested_review_flags': [chunk['heading'] for chunk in chunks],
            'disclaimer': 'Suggestions only. The decision is made by the officer and the scoring model.',
        })
