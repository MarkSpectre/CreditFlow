import base64
import time

from django.core.cache import cache
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.models import Profile

from .explanation_service import (
    LANGUAGES, _application_input, _mask_pii, audit_ai_request,
    check_number_preservation, rate_limit_ai_request,
)
from .models import LoanApplication
from .rag_service import rag_answer, retrieve
from .sarvam_client import SarvamClient
from .ai_gateway import AIError, generate_json, transcribe


def _is_owner(user):
    try:
        return Profile.objects.get(user=user).role == 'business_owner'
    except Profile.DoesNotExist:
        return False


def _detect_language(text, requested):
    if requested in LANGUAGES:
        return requested
    if any('\u0900' <= char <= '\u097f' for char in text):
        return 'hi-IN'
    return 'en-IN'


def _rate_limited(user_id):
    key = f'ai-owner-assistant:{user_id}'
    try:
        count = cache.get(key, 0)
        if count >= 20:
            return True
        cache.set(key, count + 1, 60)
    except Exception:
        return False
    return False


class OwnerAssistantView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        started = time.monotonic()
        if not _is_owner(request.user):
            return Response({'error': 'Business owner role required.'}, status=403)
        if _rate_limited(request.user.id) or not rate_limit_ai_request(request.user.id, 'owner'):
            return Response({'error': 'AI assistant rate limit exceeded.'}, status=429)

        question = str(request.data.get('question', '')).strip()
        requested_language = request.data.get('language')
        audio = request.FILES.get('audio')
        application = None
        application_id = request.data.get('application_id')
        if application_id:
            try:
                application = LoanApplication.objects.get(pk=application_id, user=request.user)
            except LoanApplication.DoesNotExist:
                return Response({'error': 'Application not found.'}, status=404)
        if audio:
            if audio.size > 5 * 1024 * 1024:
                return Response({'error': 'Audio must be 5 MB or smaller.'}, status=400)
            try:
                transcript = transcribe(audio.read())
            except AIError as exc:
                return Response({'reason': 'transcribe_error', 'message': str(exc),
                                 'request_id': exc.request_id}, status=502)
            question = transcript['text'].strip()
            detected_language = transcript.get('detected_language', '')
        else:
            detected_language = ''
        if not question:
            return Response({'error': 'question or audio is required.'}, status=400)

        language = _detect_language(question, requested_language or detected_language)
        client = SarvamClient() if language != 'en-IN' else None
        english_question = _mask_pii(question)
        if client:
            try:
                rewrite = generate_json(
                    {'text': _mask_pii(question), 'task': 'Rewrite this code-mixed question in English for policy retrieval.',
                     'language': language},
                    {'language': 'string', 'english_query': 'string', 'intent': 'string'},
                )
                english_question = rewrite.get('english_query') or client.translate(_mask_pii(question), language, 'en-IN')
            except AIError:
                try:
                    english_question = client.translate(_mask_pii(question), language, 'en-IN')
                except AIError:
                    return Response({
                        'reason': 'translation_failed',
                        'message': 'We could not translate that question. Please try English or retry.',
                        'answer': '', 'citations': [], 'clauses': [],
                    }, status=502)

        context = _application_input(application) if application else None
        try:
            chunks = retrieve(english_question, 'owner')
        except AIError:
            chunks = []
        answer = rag_answer(
            english_question, 'owner', application_context=context,
            retrieved_chunks=chunks,
        )
        response = dict(answer)
        if audio:
            response['transcript'] = question
        response['translated_question'] = english_question if language != 'en-IN' else None
        response['clauses'] = chunks
        warning = False
        fidelity = {'numbers_preserved': True, 'missing': []}
        if language != 'en-IN' and answer.get('reason') == 'ok':
            try:
                translated = client.translate(answer['answer'], 'en-IN', language)
                fidelity = check_number_preservation(answer['answer'], translated)
                if fidelity['numbers_preserved']:
                    response['answer'] = translated
                else:
                    warning = True
                    response['reason'] = 'translation_failed'
                    response['message'] = 'The English answer is shown because number fidelity could not be verified.'
            except AIError:
                warning = True
                response['reason'] = 'translation_failed'
                response['message'] = 'The English answer is shown because translation is unavailable.'
        response.update({
            'language': language if not warning else 'en-IN',
            'warning': warning,
            'fidelity': fidelity,
            'citations': answer['citations'],
        })
        if request.data.get('include_audio') and response['answer'] and response.get('reason') == 'ok':
            response['audio_available'] = True

        audit_ai_request(
            request.user.id, request.path, language, application.id if application else None,
            {'question_length': len(question), 'retrieved_clause_ids': [c['clause_id'] for c in chunks],
             'similarities': [c['similarity'] for c in chunks]},
            {'citations': answer['citations'], 'grounded': bool(answer['citations'] or not chunks),
             'warning': warning, 'fidelity': fidelity},
            (time.monotonic() - started) * 1000, 'success',
        )
        return Response(response)


class OwnerVoiceTranscribeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not _is_owner(request.user):
            return Response({'error': 'Business owner role required.'}, status=403)
        audio = request.FILES.get('audio')
        if not audio:
            return Response({'stage': 'upload', 'code': 'audio_required',
                             'message': 'Audio is required.'}, status=400)
        try:
            result = transcribe(audio.read())
            if not result['text'].strip():
                return Response({'stage': 'transcribe', 'code': 'empty_transcript',
                                 'message': 'We could not hear anything. Please speak closer to the microphone.',
                                 'request_id': result.get('request_id')}, status=422)
            return Response({'transcript': result['text'], 'detected_language': result.get('detected_language'),
                             'request_id': result.get('request_id')})
        except AIError as exc:
            return Response({'stage': 'transcribe', 'code': type(exc).__name__,
                             'message': str(exc), 'request_id': exc.request_id}, status=502)
