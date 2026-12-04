import base64
import re
import time

from django.core.cache import cache
from rest_framework.response import Response
from rest_framework.views import APIView

from authentication.permissions import IsBusinessOwner

from .consent import has_consent
from .decision_reasons import reason_texts
from .explanation_service import (
    LANGUAGES, _mask_pii, audit_ai_request,
    check_negation_preservation, check_number_preservation, rate_limit_ai_request,
)
from .models import CreditScore, Decision, LoanApplication
from .rag_service import rag_answer, retrieve
from .sarvam_client import SarvamClient
from .ai_gateway import AIError, generate_json, transcribe


OWNER_DISCLAIMER = 'Guidance only — not a lending decision or an approval promise.'
_APPROVAL_PROMISE = re.compile(
    r'\b(guaranteed approval|approval is guaranteed|you will be approved|'
    r'your loan will be approved|definitely approved)\b', re.IGNORECASE,
)
_OWNER_ANSWER_SCHEMA = {
    'answer': 'string', 'citations': ['clause_id'],
    'confidence': 'high|medium|low', 'used_application_context': 'boolean',
}


def _owner_context(application):
    """Only the owner's own application facts; never another owner's data."""
    if application is None:
        return None
    score = CreditScore.objects.filter(application=application).first()
    decision = Decision.objects.filter(application=application).order_by('-created_at').first()
    codes = list(decision.reason_codes or []) if decision else []
    texts = list(decision.owner_reason_texts or []) if decision else []
    if not texts:
        texts = reason_texts(codes)
    shap = score.shap_json if score else None
    if isinstance(shap, dict):
        shap = shap.get('contributions', [])
    contributions = []
    for item in shap or []:
        try:
            contributions.append((str(item.get('feature') or item.get('name') or 'Other'),
                                  float(item.get('impact', 0))))
        except (AttributeError, TypeError, ValueError):
            continue
    contributions.sort(key=lambda item: abs(item[1]), reverse=True)
    return {
        'application_id': application.pk,
        'status': application.get_status_display(),
        'bank': application.bank.name if application.bank_id else '',
        'decision': decision.get_action_display() if decision else application.get_status_display(),
        'reason_codes': [str(code) for code in codes],
        'reason_explanations': [str(text) for text in texts],
        'credit_score': score.score if score else None,
        'top_contributions': [
            {'factor': name, 'impact': round(impact, 4)} for name, impact in contributions[:5]
        ],
    }


def _owner_llm(payload):
    data = generate_json({
        'instruction': (
            'You are a guidance assistant for business owners. Answer in plain language '
            'only from policy_chunks and application_context. Cover eligibility, document '
            'checklists and general score explanations from policy chunks. For rejection '
            'questions, explain reason_explanations and top_contributions in plain language '
            'and suggest what the owner can improve. Cite only clause_id values present in '
            'policy_chunks. Never make or promise an approval, amount, rate or lending '
            'decision, and never mention data of another applicant. Keep the answer short.'
        ),
        **payload,
    }, _OWNER_ANSWER_SCHEMA)
    if _APPROVAL_PROMISE.search(str(data.get('answer', ''))):
        raise ValueError('Owner guidance must not promise approval.')
    return data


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
    permission_classes = [IsBusinessOwner]

    def post(self, request):
        started = time.monotonic()
        if request.FILES.get('audio') and not has_consent(request.user, 'VOICE_RECORDING'):
            return Response({'error': {'code': 'CONSENT_REQUIRED',
                                       'message': 'Grant voice recording consent first.'}}, status=403)
        if _rate_limited(request.user.id) or not rate_limit_ai_request(request.user.id, 'owner'):
            return Response({'error': 'AI assistant rate limit exceeded.'}, status=429)

        question = str(request.data.get('question', '')).strip()
        requested_language = request.data.get('language')
        audio = request.FILES.get('audio')
        own_applications = LoanApplication.objects.filter(user=request.user)
        application = None
        application_id = request.data.get('application_id')
        if application_id:
            try:
                application = own_applications.filter(pk=int(application_id)).first()
            except (TypeError, ValueError):
                application = None
            if application is None:
                return Response({'error': 'Application not found.'}, status=404)
        bank_id = request.data.get('bank_id')
        if bank_id is not None:
            try:
                bank_applications = own_applications.filter(bank_id=int(bank_id))
            except (TypeError, ValueError):
                return Response({'error': 'Bank not found.'}, status=404)
            if not bank_applications.exists():
                return Response({'error': 'Bank not found.'}, status=404)
            if application is None:
                application = bank_applications.order_by('-created_at').first()
        if application is None:
            application = own_applications.order_by('-created_at').first()
        bank = application.bank_id if application else None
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

        context = _owner_context(application)
        try:
            chunks = retrieve(english_question, 'owner', bank=bank)
        except AIError:
            chunks = []
        answer = rag_answer(
            english_question, 'owner', application_context=context,
            retrieved_chunks=chunks, bank=bank, llm=_owner_llm,
        )
        response = dict(answer)
        response['disclaimer'] = OWNER_DISCLAIMER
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
                negation = check_negation_preservation(answer['answer'], translated, language)
                if fidelity['numbers_preserved'] and negation['negations_preserved']:
                    response['answer'] = translated
                else:
                    warning = True
                    response['reason'] = 'translation_failed'
                    response['message'] = 'The English answer is shown because translation fidelity could not be verified.'
                    response['negation'] = negation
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
    permission_classes = [IsBusinessOwner]

    def post(self, request):
        if not has_consent(request.user, 'VOICE_RECORDING'):
            return Response({'error': {'code': 'CONSENT_REQUIRED',
                                       'message': 'Grant voice recording consent first.'}}, status=403)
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
