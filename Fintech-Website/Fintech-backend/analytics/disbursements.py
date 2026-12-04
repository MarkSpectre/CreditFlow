import hashlib
import hmac
import json
import os
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from authentication.permissions import IsUnderwriter
from .models import AuditLog, Disbursement, DisbursementEvent, LoanApplication
from .notifications import notify_owner_event, notify_users
from .scoping import user_bank
from .state_machine import InvalidTransitionError, transition as sm_transition


MAX_ATTEMPTS = int(os.getenv('DISBURSEMENT_MAX_ATTEMPTS', '3'))


class PaymentGateway:
    name = 'SANDBOX'

    def disburse(self, application, amount, idempotency_key):
        raise NotImplementedError


class SandboxPaymentGateway(PaymentGateway):
    name = 'SANDBOX'

    def disburse(self, application, amount, idempotency_key):
        return {
            'status': 'PROCESSING',
            'gateway_reference': f'SANDBOX-TX-{idempotency_key}',
        }


def get_payment_gateway():
    mode = os.getenv('PAYMENT_MODE', 'sandbox').lower()
    if mode == 'sandbox':
        return SandboxPaymentGateway()
    return SandboxPaymentGateway()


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


def start_disbursement(application, actor, idempotency_key=None, amount=None):
    key = idempotency_key or f'loan-{application.pk}'
    with transaction.atomic():
        # Verify disbursement amount == approved amount
        if amount is not None:
            try:
                disb_amount = Decimal(str(amount))
            except (InvalidOperation, TypeError, ValueError):
                raise ValueError('Invalid disbursement amount.')
            if disb_amount != Decimal(str(application.approved_amount)):
                raise ValueError(
                    f'Disbursement amount ({disb_amount}) must match approved amount ({application.approved_amount}).'
                )
        else:
            disb_amount = Decimal(str(application.approved_amount))

        if disb_amount <= 0:
            raise ValueError('Approved amount must be greater than zero to disburse.')

        # Verify application is APPROVED and not already disbursing/disbursed
        if application.status in ('DISBURSING', 'DISBURSED'):
            raise ValueError(f'Application is already {application.status.lower()}.')
        if application.status != 'APPROVED':
            raise ValueError(f'Only approved applications can be disbursed (current: {application.status}).')

        # Verify idempotency key is unique
        if Disbursement.objects.filter(idempotency_key=key).exists():
            raise ValueError(f'Idempotency key {key} already exists.')
        if Disbursement.objects.filter(application=application).exists():
            raise ValueError(f'Disbursement record already exists for application #{application.pk}.')

        gateway = get_payment_gateway()
        gw_response = gateway.disburse(application, disb_amount, key)
        gateway_name = getattr(gateway, 'name', 'SANDBOX')
        gateway_ref = gw_response.get('gateway_reference', f'SANDBOX-TX-{key}')

        disbursement = Disbursement.objects.create(
            application=application,
            idempotency_key=key,
            gateway=gateway_name,
            gateway_reference=gateway_ref,
            max_attempts=MAX_ATTEMPTS,
            status='PROCESSING',
        )
        sm_transition(application, 'DISBURSING', actor, reason='Sandbox disbursement initiated.')
        DisbursementEvent.objects.create(
            disbursement=disbursement,
            event_type='PROCESSING',
            payload={'attempt': disbursement.attempt_count, 'amount': str(disb_amount)},
            gateway_reference=gateway_ref,
        )
        return disbursement


class ApplicationDisbursementView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsUnderwriter]

    def get(self, request, pk):
        try:
            disbursement = Disbursement.objects.prefetch_related('events').filter(
                application__bank=user_bank(request.user),
            ).get(application_id=pk)
        except Disbursement.DoesNotExist:
            return Response({'disbursement': None}, status=status.HTTP_200_OK)
        return Response({'disbursement': _serialize(disbursement)})

    def post(self, request, pk):
        role = getattr(getattr(request.user, 'profile', None), 'role', None)
        if role != 'SENIOR_UNDERWRITER':
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Senior underwriting role required.'}},
                            status=status.HTTP_403_FORBIDDEN)
        application = get_object_or_404(LoanApplication, pk=pk, bank=user_bank(request.user))
        idempotency_key = (
            request.headers.get('Idempotency-Key')
            or (request.data.get('idempotency_key') if isinstance(request.data, dict) else None)
        )
        amount = request.data.get('amount') if isinstance(request.data, dict) else None
        try:
            disbursement = start_disbursement(
                application, request.user, idempotency_key=idempotency_key, amount=amount,
            )
        except ValueError as exc:
            msg = str(exc)
            if 'match approved amount' in msg or 'amount' in msg.lower():
                return Response({'error': {'code': 'AMOUNT_MISMATCH', 'message': msg}},
                                status=status.HTTP_400_BAD_REQUEST)
            return Response({'error': {'code': 'INVALID_STATE', 'message': msg}},
                            status=status.HTTP_409_CONFLICT)
        return Response({'disbursement': _serialize(disbursement)}, status=status.HTTP_202_ACCEPTED)


class DisbursementRetryView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsUnderwriter]

    def post(self, request, pk):
        if getattr(getattr(request.user, 'profile', None), 'role', None) != 'SENIOR_UNDERWRITER':
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Senior underwriting role required.'}},
                            status=status.HTTP_403_FORBIDDEN)
        try:
            with transaction.atomic():
                disbursement = Disbursement.objects.select_for_update().filter(
                    application__bank=user_bank(request.user),
                ).get(application_id=pk)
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
                    app = LoanApplication.objects.select_for_update().get(pk=disbursement.application_id)
                    sm_transition(app, 'DISBURSEMENT_FAILED', request.user, reason='Retry limit reached.')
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
                app = LoanApplication.objects.select_for_update().get(pk=disbursement.application_id)
                sm_transition(app, 'DISBURSING', request.user, reason='Retry disbursement.')
        except Disbursement.DoesNotExist:
            return Response({'error': {'code': 'NOT_FOUND', 'message': 'Disbursement not found.'}},
                            status=status.HTTP_404_NOT_FOUND)
        return Response({'disbursement': _serialize(disbursement)}, status=status.HTTP_202_ACCEPTED)


class PaymentWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        secret = os.getenv('PAYMENT_WEBHOOK_SECRET', 'test-secret')
        signature = request.headers.get('X-Payment-Signature', '')
        expected = hmac.new(
            secret.encode(), request.body, hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return Response({'error': {'code': 'INVALID_SIGNATURE', 'message': 'Webhook signature is invalid.'}},
                            status=status.HTTP_401_UNAUTHORIZED)
        try:
            payload = json.loads(request.body)
            key = payload['idempotency_key']
            event_type = payload['event']
        except (ValueError, KeyError, TypeError):
            return Response({'error': {'code': 'INVALID_PAYLOAD', 'message': 'Webhook payload is invalid.'}},
                            status=status.HTTP_400_BAD_REQUEST)

        raw_ts = payload.get('timestamp') or payload.get('created_at')
        if raw_ts is not None:
            event_dt = None
            if isinstance(raw_ts, (int, float)):
                event_dt = datetime.fromtimestamp(raw_ts, tz=dt_timezone.utc)
            elif isinstance(raw_ts, str):
                try:
                    event_dt = datetime.fromisoformat(raw_ts.replace('Z', '+00:00'))
                except ValueError:
                    try:
                        event_dt = datetime.fromtimestamp(float(raw_ts), tz=dt_timezone.utc)
                    except Exception:
                        pass
            if event_dt:
                age_seconds = (timezone.now() - event_dt).total_seconds()
                if age_seconds > 300:
                    return Response({'error': {'code': 'EVENT_EXPIRED', 'message': 'Webhook event is older than 5 minutes.'}},
                                    status=status.HTTP_400_BAD_REQUEST)

        try:
            with transaction.atomic():
                disbursement = Disbursement.objects.select_for_update().select_related('application').get(
                    idempotency_key=key,
                )
                app = disbursement.application
                event_id = payload.get('event_id')

                if event_id and disbursement.events.filter(payload__event_id=event_id).exists():
                    return Response({'status': 'ok', 'message': 'Duplicate event ignored.'})

                if app.status == 'DISBURSED':
                    return Response({'status': 'ok', 'message': 'Application already disbursed; event ignored.'})
                if app.status in ('DISBURSEMENT_FAILED', 'FAILED_FINAL') and event_type not in ('DISBURSED',):
                    return Response({'status': 'ok', 'message': 'Application failed; event ignored.'})

                if event_type == 'DISBURSED':
                    disbursement.status = 'DISBURSED'
                    disbursement.gateway_reference = payload.get('gateway_reference', disbursement.gateway_reference)
                    disbursement.processed_at = timezone.now()
                    disbursement.save(update_fields=['status', 'gateway_reference', 'processed_at', 'updated_at'])
                    try:
                        sm_transition(app, 'DISBURSED', None, reason='Gateway: DISBURSED event.')
                    except InvalidTransitionError:
                        return Response({'status': 'ok', 'message': 'Transition ignored due to current state.'})
                    notify_owner_event(
                        app.user, 'DISBURSEMENT', 'Loan disbursed',
                        'Your approved loan has been disbursed. Check your loan page for details.',
                        '/dashboard/loan', entity_id=app.pk,
                        email_body='Your loan has been disbursed successfully.',
                    )
                elif event_type == 'FAILED':
                    disbursement.failure_reason = payload.get('failure_reason', 'Gateway reported a failure.')
                    if disbursement.attempt_count < disbursement.max_attempts:
                        disbursement.status = 'RETRYING'
                        app_target = 'RETRYING'
                    else:
                        disbursement.status = 'FAILED_FINAL'
                        app_target = 'DISBURSEMENT_FAILED'
                    disbursement.save(update_fields=['status', 'failure_reason', 'updated_at'])
                    try:
                        sm_transition(app, app_target, None, reason=f'Gateway: FAILED event. {disbursement.failure_reason}')
                    except InvalidTransitionError:
                        return Response({'status': 'ok', 'message': 'Transition ignored due to current state.'})
                    if app_target == 'DISBURSEMENT_FAILED':
                        notify_users(
                            User.objects.filter(
                                profile__role__in=['SENIOR_UNDERWRITER'],
                                profile__bank=app.bank,
                            ),
                            'DISBURSEMENT_FAILED', 'Disbursement failed',
                            f'Application #{app.pk} failed disbursement: {disbursement.failure_reason}',
                            'LoanApplication', app.pk, f'/applications/{app.pk}',
                        )
                    retrying = app_target == 'RETRYING'
                    notify_owner_event(
                        app.user, 'DISBURSEMENT',
                        'Payment being retried' if retrying else 'Disbursement needs attention',
                        'We are retrying the payment automatically.'
                        if retrying else 'The payment could not be completed. Your loan is back under review.',
                        '/dashboard/loan', entity_id=app.pk,
                        email_body='We are retrying your payment automatically.'
                        if retrying else 'Your payment could not be completed and the loan is back under review.',
                    )
                else:
                    return Response({'error': {'code': 'INVALID_EVENT', 'message': 'Unsupported payment event.'}},
                                    status=status.HTTP_400_BAD_REQUEST)

                DisbursementEvent.objects.create(
                    disbursement=disbursement, event_type=event_type, payload=payload,
                    gateway_reference=payload.get('gateway_reference', disbursement.gateway_reference),
                )
        except Disbursement.DoesNotExist:
            return Response({'error': {'code': 'NOT_FOUND', 'message': 'Disbursement not found.'}},
                            status=status.HTTP_404_NOT_FOUND)
        return Response({'status': 'ok'})
