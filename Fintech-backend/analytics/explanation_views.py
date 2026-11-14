import logging
import time

from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from authentication.permissions import IsOwnerOrUnderwriter
from .explanation_service import (
    LANGUAGES, audit_ai_request, generate_and_save, get_latest_memo,
    localize_memo, save_localized_memo, synthesize_cached, rate_limit_ai_request,
)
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
        started = time.monotonic()
        audience = 'business_owner' if getattr(request.user.profile, 'role', '') == 'BUSINESS_OWNER' else 'loan_officer'
        memo = generate_and_save(pk, request.user.id, audience)
        audit_ai_request(
            request.user.id, request.path, 'en-IN', pk,
            {'application_id': pk}, {'memo_fields': list(memo)}, (time.monotonic() - started) * 1000, 'success',
        )
        return Response(memo, status=status.HTTP_201_CREATED)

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
            started = time.monotonic()
            result = localize_memo(pk, language)
            audience = 'business_owner' if getattr(request.user.profile, 'role', '') == 'BUSINESS_OWNER' else 'loan_officer'
            save_localized_memo(pk, request.user.id, audience, result)
            audit_ai_request(
                request.user.id, request.path, language, pk, {'application_id': pk},
                {'warning': result['warning'], 'fidelity': result['fidelity']},
                (time.monotonic() - started) * 1000, 'success',
            )
            return Response(result)
        except LoanApplication.DoesNotExist:
            return Response({'error': 'Application not found.'}, status=404)
        except (LookupError, RuntimeError) as exc:
            return Response({'error': str(exc)}, status=404)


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
            started = time.monotonic()
            localized = localize_memo(pk, language)
            text = ' '.join([localized['memo']['decision_summary']] + localized['memo']['improvement_tips'])
            audio = synthesize_cached(pk, language, text)
            audit_ai_request(
                request.user.id, request.path, language, pk, {'application_id': pk},
                {'warning': localized['warning'], 'fidelity': localized['fidelity']},
                (time.monotonic() - started) * 1000, 'success',
            )
            return HttpResponse(audio, content_type='audio/wav')
        except LoanApplication.DoesNotExist:
            return Response({'error': 'Application not found.'}, status=404)
        except (LookupError, RuntimeError) as exc:
            return Response({'error': str(exc)}, status=404)
