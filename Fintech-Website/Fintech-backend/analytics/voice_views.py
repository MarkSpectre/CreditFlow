import logging
import time

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser

from authentication.permissions import IsBusinessOwner

from .ai_gateway import AIError, transcribe, translate
from .consent import has_consent
from .explanation_service import audit_ai_request, rate_limit_ai_request
from .voice_service import extract_application_fields, missing_fields

logger = logging.getLogger(__name__)


class VoiceApplicationExtractView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsBusinessOwner]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    MAX_BYTES = 8 * 1024 * 1024

    def post(self, request):
        started = time.monotonic()
        if not has_consent(request.user, 'VOICE_RECORDING'):
            return Response({'error': {'code': 'CONSENT_REQUIRED',
                                       'message': 'Grant voice recording consent first.'}}, status=403)
        if not rate_limit_ai_request(request.user.id, 'voice'):
            return Response({'error': 'AI rate limit exceeded.'}, status=429)
        uploaded = request.FILES.get('audio')
        if not uploaded or uploaded.size > self.MAX_BYTES:
            return Response({'error': 'Audio is required and must be at most 8 MB.'}, status=400)
        if uploaded.content_type not in {'audio/wav', 'audio/x-wav', 'audio/ogg', 'audio/webm', 'audio/opus'}:
            return Response({
                'error_code': 'unsupported_format', 'stage': 'upload',
                'message': 'Please use a WAV, OGG, or WebM recording.',
            }, status=400)
        audio_bytes = uploaded.read()
        try:
            transcript_data = transcribe(audio_bytes)
            transcript = transcript_data['text'].strip()
            if not transcript:
                return Response({'stage': 'transcribe', 'code': 'empty_transcript',
                                 'message': 'We could not hear anything. Please speak closer to the microphone.',
                                 'request_id': transcript_data.get('request_id')}, status=422)
            english_translation = translate(
                transcript, transcript_data.get('detected_language') or 'en-IN', 'en-IN',
            )
            extracted = extract_application_fields(transcript)
            response = {
                'transcript': transcript,
                'detected_language': transcript_data.get('detected_language'),
                'english_translation': english_translation,
                'fields': extracted['fields'],
                'confidence': extracted['confidence'],
                'field_details': extracted.get('field_details', {}),
                'method': extracted.get('method', 'rules'),
                'missing_fields': missing_fields(extracted['fields']),
            }
            audit_ai_request(
                request.user.id, request.path, transcript_data.get('detected_language', ''),
                None, {'audio_bytes': uploaded.size},
                {'fields': list(extracted['fields']), 'missing_fields': response['missing_fields']},
                (time.monotonic() - started) * 1000, 'success',
            )
            return Response(response, status=status.HTTP_200_OK)
        except AIError as exc:
            logger.warning('Voice application extraction failed class=%s request_id=%s',
                           type(exc).__name__, exc.request_id)
            return Response({
                'stage': 'transcribe', 'code': type(exc).__name__,
                'message': str(exc), 'request_id': exc.request_id,
            }, status=502)


class VoiceTranscribeView(VoiceApplicationExtractView):
    def post(self, request):
        if not has_consent(request.user, 'VOICE_RECORDING'):
            return Response({'error': {'code': 'CONSENT_REQUIRED',
                                       'message': 'Grant voice recording consent first.'}}, status=403)
        uploaded = request.FILES.get('audio')
        if not uploaded or uploaded.size > self.MAX_BYTES:
            return Response({'stage': 'upload', 'code': 'invalid_audio',
                             'message': 'Audio is required and must be at most 8 MB.'}, status=400)
        try:
            result = transcribe(uploaded.read())
            if not result['text'].strip():
                return Response({'stage': 'transcribe', 'code': 'empty_transcript',
                                 'message': 'We could not hear anything. Please speak closer to the microphone.',
                                 'request_id': result.get('request_id')}, status=422)
            return Response({'transcript': result['text'], 'language': result.get('detected_language'),
                             'request_id': result.get('request_id')})
        except AIError as exc:
            return Response({'stage': 'transcribe', 'code': type(exc).__name__,
                             'message': str(exc), 'request_id': exc.request_id}, status=502)


class VoiceApplicationExtractTextView(APIView):
    permission_classes = [IsBusinessOwner]

    def post(self, request):
        transcript = str(request.data.get('transcript', '')).strip()
        if not transcript:
            return Response({'stage': 'extract', 'code': 'empty_transcript',
                             'message': 'Please provide what was heard.'}, status=400)
        extracted = extract_application_fields(transcript)
        return Response({
            'transcript': transcript,
            'fields': extracted['fields'],
            'field_details': extracted.get('field_details', {}),
            'confidence': extracted['confidence'],
            'method': extracted.get('method', 'rules'),
            'missing_fields': missing_fields(extracted['fields']),
        })
