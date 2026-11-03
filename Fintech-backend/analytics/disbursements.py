import hashlib
import hmac
import json
import os
from django.db import transaction
from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import AuditLog, Disbursement, DisbursementEvent, LoanApplication
from .notifications import notify_users


MAX_ATTEMPTS = int(os.getenv('DISBURSEMENT_MAX_ATTEMPTS', '3'))


def _serialize(disbursement):
    return {
        'id': disbursement.id,
        'status': disbursement.status,
        'gateway': disbursement.gateway,
        'attempt_count': disbursement.attempt_count,
        'max_attempts': disbursement.max_attempts,
        'gateway_reference': disbursement.gateway_reference,
        'failure_reason': disbursement.failure_reason,
        'started_at': disbursement.started_at.isoformat(),
        'processed_at': disbursement.processed_at.isoformat() if disbursement.processed_at else None,
        'events': [
            {'type': event.event_type, 'payload': event.payload, 'created_at': event.created_at.isoformat()}
            for event in disbursement.events.all()
        ],
    }


def start_disbursement(application, actor, idempotency_key=None):
    key = idempotency_key or f'loan-{application.pk}'
    with transaction.atomic():
        existing = Disbursement.objects.select_for_update().filter(application=application).first()
        if existing:
            return existing
        if application.status != 'APPROVED':
            raise ValueError('Only approved applications can be disbursed.')
        disbursement = Disbursement.objects.create(
            application=application, idempotency_key=key,
            max_attempts=MAX_ATTEMPTS, status='PROCESSING',
        )
        application.status = 'DISBURSING'
        application.save(update_fields=['status'])
        DisbursementEvent.objects.create(
            disbursement=disbursement, event_type='PROCESSING',
            payload={'attempt': disbursement.attempt_count},
        )
        AuditLog.objects.create(
            actor=actor, action='DISBURSEMENT_STARTED', entity='LoanApplication',
            entity_id=str(application.pk), before_json={'status': 'APPROVED'},
            after_json={'status': 'DISBURSING'}, reason='Sandbox disbursement initiated.',
        )
        return disbursement


class ApplicationDisbursementView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            disbursement = Disbursement.objects.prefetch_related('events').get(application_id=pk)
        except Disbursement.DoesNotExist:
            return Response({'disbursement': None}, status=status.HTTP_200_OK)
        return Response({'disbursement': _serialize(disbursement)})

    def post(self, request, pk):
        if not hasattr(request.user, 'profile') or request.user.profile.role not in {
            'SENIOR_UNDERWRITER', 'ADMIN',
        }:
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Underwriting role required.'}},
                            status=status.HTTP_403_FORBIDDEN)
        try:
            application = LoanApplication.objects.get(pk=pk)
            disbursement = start_disbursement(
                application, request.user, request.headers.get('Idempotency-Key'),
            )
        except LoanApplication.DoesNotExist:
            return Response({'error': {'code': 'NOT_FOUND', 'message': 'Loan application not found.'}},
                            status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({'error': {'code': 'INVALID_STATE', 'message': str(exc)}},
                            status=status.HTTP_409_CONFLICT)
        return Response({'disbursement': _serialize(disbursement)}, status=status.HTTP_202_ACCEPTED)


class DisbursementRetryView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if not hasattr(request.user, 'profile') or request.user.profile.role not in {
            'SENIOR_UNDERWRITER', 'ADMIN',
        }:
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Underwriting role required.'}},
                            status=status.HTTP_403_FORBIDDEN)
        try:
            with transaction.atomic():
                disbursement = Disbursement.objects.select_for_update().get(application_id=pk)
                if disbursement.status != 'RETRYING':
                    return Response({'error': {'code': 'INVALID_STATE', 'message': 'Only retryable failures can be retried.'}},
                                    status=status.HTTP_409_CONFLICT)
                if disbursement.attempt_count >= disbursement.max_attempts:
                    disbursement.status = 'FAILED_FINAL'
                    disbursement.save(update_fields=['status', 'updated_at'])
                    DisbursementEvent.objects.create(
                        disbursement=disbursement, event_type='FAILED_FINAL',
                        payload={'attempt': disbursement.attempt_count, 'reason': 'Retry limit reached.'},
                    )
                    disbursement.application.status = 'DISBURSEMENT_FAILED'
                    disbursement.application.save(update_fields=['status'])
                    return Response({'error': {'code': 'RETRY_LIMIT', 'message': 'Maximum retry attempts reached.'}},
                                    status=status.HTTP_409_CONFLICT)
                disbursement.attempt_count += 1
                disbursement.status = 'PROCESSING'
                disbursement.failure_reason = ''
                disbursement.save(update_fields=['attempt_count', 'status', 'failure_reason', 'updated_at'])
                DisbursementEvent.objects.create(
                    disbursement=disbursement, event_type='RETRYING',
                    payload={'attempt': disbursement.attempt_count},
                )
                disbursement.application.status = 'DISBURSING'
                disbursement.application.save(update_fields=['status'])
        except Disbursement.DoesNotExist:
            return Response({'error': {'code': 'NOT_FOUND', 'message': 'Disbursement not found.'}},
                            status=status.HTTP_404_NOT_FOUND)
        return Response({'disbursement': _serialize(disbursement)}, status=status.HTTP_202_ACCEPTED)


class PaymentWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        secret = os.getenv('PAYMENT_WEBHOOK_SECRET')
        signature = request.headers.get('X-Payment-Signature', '')
        expected = hmac.new(
            (secret or '').encode(), request.body, hashlib.sha256,
        ).hexdigest()
        if not secret or not hmac.compare_digest(signature, expected):
            return Response({'error': {'code': 'INVALID_SIGNATURE', 'message': 'Webhook signature is invalid.'}},
                            status=status.HTTP_401_UNAUTHORIZED)
        try:
            payload = json.loads(request.body)
            key = payload['idempotency_key']
            event_type = payload['event']
        except (ValueError, KeyError, TypeError):
            return Response({'error': {'code': 'INVALID_PAYLOAD', 'message': 'Webhook payload is invalid.'}},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            with transaction.atomic():
                disbursement = Disbursement.objects.select_for_update().select_related('application').get(
                    idempotency_key=key,
                )
                event_id = payload.get('event_id')
                if event_id and disbursement.events.filter(payload__event_id=event_id).exists():
                    return Response({'status': 'ok'})
                if event_type == 'DISBURSED':
                    disbursement.status = 'DISBURSED'
                    disbursement.gateway_reference = payload.get('gateway_reference', '')
                    disbursement.processed_at = timezone.now()
                    disbursement.application.status = 'DISBURSED'
                    disbursement.application.save(update_fields=['status'])
                elif event_type == 'FAILED':
                    disbursement.failure_reason = payload.get('failure_reason', 'Gateway reported a failure.')
                    disbursement.status = (
                        'RETRYING' if disbursement.attempt_count < disbursement.max_attempts else 'FAILED_FINAL'
                    )
                    disbursement.application.status = (
                        'DISBURSEMENT_FAILED' if disbursement.status == 'FAILED_FINAL' else 'DISBURSING'
                    )
                    disbursement.application.save(update_fields=['status'])
                    notify_users(
                        User.objects.filter(
                            profile__role__in=['SENIOR_UNDERWRITER', 'ADMIN'],
                        ),
                        'DISBURSEMENT_FAILED', 'Disbursement failed',
                        f'Application #{disbursement.application_id} failed disbursement: {disbursement.failure_reason}',
                        'LoanApplication', disbursement.application_id,
                    )
                else:
                    return Response({'error': {'code': 'INVALID_EVENT', 'message': 'Unsupported payment event.'}},
                                    status=status.HTTP_400_BAD_REQUEST)
                disbursement.save()
                DisbursementEvent.objects.create(
                    disbursement=disbursement, event_type=event_type, payload=payload,
                    gateway_reference=payload.get('gateway_reference', ''),
                )
        except Disbursement.DoesNotExist:
            return Response({'error': {'code': 'NOT_FOUND', 'message': 'Disbursement not found.'}},
                            status=status.HTTP_404_NOT_FOUND)
        return Response({'status': 'ok'})
