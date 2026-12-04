import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from authentication.permissions import IsOwnerOrUnderwriter
from .explanation_service import LANGUAGES, get_latest_memo, rate_limit_ai_request
from .jobs import enqueue_job
from .models import LoanApplication
from .scoping import user_bank

logger = logging.getLogger(__name__)


def _scoped_application(request, pk):
    """The application, scoped to the requester's tenant (owner or bank)."""
    role = getattr(getattr(request.user, 'profile', None), 'role', None)
    if role == 'BUSINESS_OWNER':
        return LoanApplication.objects.get(pk=pk, user=request.user)
    return LoanApplication.objects.get(pk=pk, bank=user_bank(request.user))


class ExplanationView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsOwnerOrUnderwriter]

    def post(self, request, pk):
        if not rate_limit_ai_request(request.user.id, 'memo'):
            return Response({'error': 'AI rate limit exceeded.'}, status=429)
        try:
            _scoped_application(request, pk)
        except LoanApplication.DoesNotExist:
            return Response({'error': 'Application not found.'}, status=404)
        audience = 'business_owner' if getattr(request.user.profile, 'role', '') == 'BUSINESS_OWNER' else 'loan_officer'
        job = enqueue_job(
            request.user, 'memo', 'analytics.jobs.memo_task',
            pk, request.user.id, audience, request.path,
        )
        return Response({'job_id': job.pk, 'status': 'PENDING'}, status=status.HTTP_202_ACCEPTED)

    def get(self, request, pk):
        if not rate_limit_ai_request(request.user.id, 'memo-read'):
            return Response({'error': 'AI rate limit exceeded.'}, status=429)
        try:
            _scoped_application(request, pk)
        except LoanApplication.DoesNotExist:
            return Response({'error': 'Application not found.'}, status=404)
        try:
            return Response(get_latest_memo(pk))
        except (LookupError, RuntimeError) as exc:
            return Response({'error': str(exc)}, status=404)


class LocalizedExplanationView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsOwnerOrUnderwriter]

    def get(self, request, pk):
        if not rate_limit_ai_request(request.user.id, 'translation'):
            return Response({'error': 'AI rate limit exceeded.'}, status=429)
        language = request.query_params.get('lang')
        if language not in LANGUAGES or language == 'en-IN':
            return Response({'error': 'lang must be hi-IN or mr-IN.'}, status=400)
        try:
            _scoped_application(request, pk)
        except LoanApplication.DoesNotExist:
            return Response({'error': 'Application not found.'}, status=404)
        audience = 'business_owner' if getattr(request.user.profile, 'role', '') == 'BUSINESS_OWNER' else 'loan_officer'
        job = enqueue_job(
            request.user, 'translation', 'analytics.jobs.translation_task',
            pk, request.user.id, audience, language, request.path,
        )
        return Response({'job_id': job.pk, 'status': 'PENDING'}, status=status.HTTP_202_ACCEPTED)


class ExplanationAudioView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsOwnerOrUnderwriter]

    def get(self, request, pk):
        if not rate_limit_ai_request(request.user.id, 'audio'):
            return Response({'error': 'AI rate limit exceeded.'}, status=429)
        language = request.query_params.get('lang')
        if language not in LANGUAGES or language == 'en-IN':
            return Response({'error': 'lang must be hi-IN or mr-IN.'}, status=400)
        try:
            _scoped_application(request, pk)
        except LoanApplication.DoesNotExist:
            return Response({'error': 'Application not found.'}, status=404)
        job = enqueue_job(
            request.user, 'audio', 'analytics.jobs.audio_task',
            pk, request.user.id, language, request.path,
        )
        return Response({'job_id': job.pk, 'status': 'PENDING'}, status=status.HTTP_202_ACCEPTED)
