from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404

from authentication.models import Profile

from .explanation_service import _application_input
from .models import LoanApplication
from .rag_service import rag_answer, retrieve

OFFICER_ROLES = {'loan_officer', 'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER', 'ADMIN'}


def _is_officer(user):
    try:
        return Profile.objects.get(user=user).role in OFFICER_ROLES
    except Profile.DoesNotExist:
        return False


class PolicyAssistantView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not _is_officer(request.user):
            return Response({'error': 'Loan officer role required.'}, status=403)
        question = str(request.data.get('question', '')).strip()
        if not question:
            return Response({'error': 'question is required.'}, status=400)
        application_context = None
        if request.data.get('application_id'):
            application = get_object_or_404(LoanApplication, pk=request.data['application_id'])
            application_context = _application_input(application)
        try:
            chunks = retrieve(question, 'officer')
        except Exception:
            chunks = None
        answer = rag_answer(
            question,
            'officer',
            application_context=application_context,
            retrieved_chunks=chunks,
        )
        answer['clauses'] = chunks or []
        return Response(answer)


class ApplicationPolicyCheckView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if not _is_officer(request.user):
            return Response({'error': 'Loan officer role required.'}, status=403)
        application = get_object_or_404(LoanApplication, pk=pk)
        context = _application_input(application)
        query = ' '.join(item['feature'] for item in context['shap_contributions'])
        chunks = retrieve(query, 'officer')
        return Response({
            'matched_clauses': chunks,
            'suggested_review_flags': [chunk['heading'] for chunk in chunks],
            'disclaimer': 'Suggestions only. The decision is made by the officer and the scoring model.',
        })
