"""
Underwriting decision endpoint.

Security invariants enforced here:
  • state machine (state_machine.transition) gates every status change
  • optimistic locking: stale `version` → 409
  • maker-checker: second approver ≠ first decider
  • junior underwriter above junior_approval_limit → ESCALATED
  • bank admins cannot decide
  • ML-override justification required server-side
"""
from decimal import Decimal, InvalidOperation

import logging

from django.db import transaction
from django.contrib.auth.models import User
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from authentication.models import Profile, bank_settings
from authentication.permissions import IsUnderwriter

from .decision_reasons import REJECTION_REASON_TEXTS, reason_texts
from .loan_math import emi
from .models import AuditLog, Decision, InfoRequest, LoanApplication, Policy
from .notifications import notify_owner_event, notify_users
from .scoping import user_bank
from .state_machine import InvalidTransitionError, transition

logger = logging.getLogger(__name__)


def _parse_info_request(data):
    """Return (fields, error) for the REQUEST_INFO payload."""
    from documents.models import Document

    message = str(data.get('message') or data.get('notes') or '').strip()
    if not message:
        return None, 'A message describing what is needed is required.'
    types = data.get('requested_document_types', [])
    if isinstance(types, str):
        types = [item.strip() for item in types.split(',') if item.strip()]
    if not isinstance(types, list):
        return None, 'requested_document_types must be a list.'
    types = [str(item).upper().strip() for item in types]
    valid = set(dict(Document.TYPE_CHOICES))
    if any(item not in valid for item in types):
        return None, 'Unknown document type requested.'
    due = None
    if data.get('due_date'):
        try:
            due = parse_datetime(str(data['due_date']))
        except (TypeError, ValueError):
            due = None
        if due is None:
            return None, 'due_date must be an ISO date or datetime.'
        if timezone.is_naive(due):
            due = timezone.make_aware(due)
    return {'message': message, 'requested_document_types': types, 'due_date': due}, None


class ApplicationDecisionView(APIView):
    """
    Handles loan underwriting decisions:
    Approve, Counter-Offer, Reject, Request Info, Escalate, Second-Approve.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsUnderwriter]

    TIER_RATES = {
        'A': Decimal('10.5'), 'B': Decimal('12.5'),
        'C': Decimal('14.5'), 'D': Decimal('17.5'),
    }
    ACTIONS = {'APPROVE', 'COUNTER_OFFER', 'REJECT', 'REQUEST_INFO', 'ESCALATE', 'SECOND_APPROVE'}

    @staticmethod
    def _role(user):
        try:
            return Profile.objects.get(user=user).role
        except Profile.DoesNotExist:
            return None

    @staticmethod
    def _emi(amount, rate, tenure):
        return emi(amount, rate, tenure)

    def post(self, request, pk):
        action = str(request.data.get('action', '')).upper()
        if action not in self.ACTIONS:
            return Response(
                {'error': {'code': 'INVALID_ACTION', 'message': 'Unsupported decision action.'}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        role = self._role(request.user)

        # Task 3: bank admins have read-only oversight — they cannot decide
        if role == 'BANK_ADMIN':
            return Response(
                {'error': {'code': 'BANK_ADMIN_READ_ONLY', 'message': 'Bank admins cannot make underwriting decisions.'}},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            with transaction.atomic():
                # Task 2: select_for_update() prevents concurrent decisions
                app = LoanApplication.objects.select_for_update().select_related('user').get(
                    pk=pk, bank=user_bank(request.user),
                )

                # Task 2: optimistic locking — client must echo back current version
                client_version = request.data.get('version')
                if client_version is not None:
                    try:
                        client_version = int(client_version)
                    except (TypeError, ValueError):
                        client_version = None
                if client_version is not None and client_version != app.version:
                    return Response(
                        {'error': {
                            'code': 'STALE_VERSION',
                            'message': 'This application was updated by someone else. Reload.',
                        }},
                        status=status.HTTP_409_CONFLICT,
                    )

                policy = Policy.objects.filter(is_active=True).order_by('-created_at').first()
                policy_version = policy.version if policy else 'policy-default'
                bank_cfg = bank_settings(app.bank)
                max_amount = bank_cfg.max_loan_amount
                checker_limit = bank_cfg.junior_approval_limit
                tier_rules = policy.tier_rules if policy else {}

                reason_codes = request.data.get('reason_codes', [])
                if not isinstance(reason_codes, list):
                    return Response(
                        {'error': {'code': 'INVALID_REASON_CODES', 'message': 'Reason codes must be a list.'}},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                reason_codes = [str(code).upper().strip() for code in reason_codes]
                unknown = [code for code in reason_codes if code not in REJECTION_REASON_TEXTS]
                if unknown:
                    return Response(
                        {'error': {'code': 'INVALID_REASON_CODES',
                                   'message': f'Unknown reason codes: {", ".join(unknown)}.'}},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                notes = str(request.data.get('notes', '')).strip()
                justification = str(request.data.get('ml_override_justification', '')).strip()

                info_fields = None
                if action == 'REQUEST_INFO':
                    info_fields, error = _parse_info_request(request.data)
                    if error:
                        return Response(
                            {'error': {'code': 'INVALID_INFO_REQUEST', 'message': error}},
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                tier_letter = (app.risk_tier or 'B').upper().split('TIER ')[-1][:1]

                # Task 5: ML override requires written justification (server-side)
                override = (
                    (action == 'APPROVE' and tier_letter == 'D') or
                    (action == 'REJECT' and tier_letter == 'A')
                )
                if override and not justification:
                    return Response(
                        {'error': {
                            'code': 'OVERRIDE_JUSTIFICATION_REQUIRED',
                            'message': 'A written ML override justification is required.',
                        }},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                if action in {'REJECT', 'COUNTER_OFFER'} and (not reason_codes or not notes):
                    return Response(
                        {'error': {
                            'code': 'REJECTION_DETAILS_REQUIRED',
                            'message': 'At least one reason code and a note are required.',
                        }},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                # ── SECOND APPROVE path ──────────────────────────────────────
                if action == 'SECOND_APPROVE':
                    if app.status != 'PENDING_SECOND_APPROVAL':
                        return Response(
                            {'error': {'code': 'INVALID_STATE', 'message': 'Application is not awaiting second approval.'}},
                            status=status.HTTP_409_CONFLICT,
                        )
                    original = app.decisions.filter(
                        action='APPROVE', requires_second_approval=True,
                    ).first()
                    # Task 3: second approver must differ from first decider
                    if not original or original.actor_id == request.user.id:
                        return Response(
                            {'error': {
                                'code': 'MAKER_CHECKER_REQUIRED',
                                'message': 'A different approver must complete this decision.',
                            }},
                            status=status.HTTP_403_FORBIDDEN,
                        )
                    original.second_approver = request.user
                    original.save(update_fields=['second_approver'])
                    approved_amount = original.approved_amount
                    tenure = original.tenure_months
                    rate = original.interest_rate
                    decision = Decision.objects.create(
                        application=app, actor=request.user, action=action,
                        approved_amount=approved_amount, tenure_months=tenure, interest_rate=rate,
                        notes=notes, requires_second_approval=False, policy_version=policy_version,
                    )
                    # State machine transition
                    before_status = app.status
                    transition(app, 'APPROVED', request.user, reason=f'Second approval by {request.user}')

                # ── PRIMARY DECISION path ────────────────────────────────────
                else:
                    try:
                        approved_amount = Decimal(str(request.data.get('approved_amount', app.requested_amount)))
                        tenure = int(request.data.get('tenure_months', app.tenure_months))
                    except (InvalidOperation, TypeError, ValueError):
                        return Response(
                            {'error': {'code': 'INVALID_TERMS', 'message': 'Amount and tenure must be valid.'}},
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                    if action in {'APPROVE', 'COUNTER_OFFER'}:
                        if approved_amount <= 0 or approved_amount > Decimal(str(app.requested_amount)):
                            return Response(
                                {'error': {'code': 'INVALID_AMOUNT',
                                           'message': 'Amount must be positive and no greater than requested amount.'}},
                                status=status.HTTP_400_BAD_REQUEST,
                            )
                        if approved_amount > max_amount:
                            return Response(
                                {'error': {'code': 'POLICY_MAX_AMOUNT',
                                           'message': 'Amount exceeds the active policy maximum.'}},
                                status=status.HTTP_400_BAD_REQUEST,
                            )
                        if tenure < bank_cfg.min_tenure_months or tenure > bank_cfg.max_tenure_months:
                            return Response(
                                {'error': {'code': 'INVALID_TENURE',
                                           'message': f'Tenure must be between {bank_cfg.min_tenure_months} and {bank_cfg.max_tenure_months} months.'}},
                                status=status.HTTP_400_BAD_REQUEST,
                            )
                        tier_rule = tier_rules.get(tier_letter, {})
                        rate = Decimal(str(
                            tier_rule.get('rate', self.TIER_RATES.get(tier_letter, self.TIER_RATES['C']))
                        ))
                        tier_max = tier_rule.get('max_amount')
                        if tier_max is not None and approved_amount > Decimal(str(tier_max)):
                            return Response(
                                {'error': {'code': 'POLICY_TIER_MAX_AMOUNT',
                                           'message': f'Amount exceeds the {tier_letter} tier policy maximum.'}},
                                status=status.HTTP_400_BAD_REQUEST,
                            )

                        # Task 3: junior above limit → ESCALATED (not finalized)
                        if role == 'JUNIOR_UNDERWRITER' and action == 'APPROVE' and approved_amount > checker_limit:
                            decision = Decision.objects.create(
                                application=app, actor=request.user, action='ESCALATE',
                                approved_amount=approved_amount, tenure_months=tenure, interest_rate=rate,
                                notes=notes or 'Auto-escalated: amount exceeds junior approval limit.',
                                ml_override_justification=justification,
                                reason_codes=reason_codes,
                                owner_reason_texts=reason_texts(reason_codes),
                                requires_second_approval=False, policy_version=policy_version,
                            )
                            transition(app, 'ESCALATED', request.user,
                                       reason='Amount exceeds junior_approval_limit; auto-escalated.')
                            app.refresh_from_db(fields=['version'])
                            return Response({
                                'status': 'escalated',
                                'application_id': app.pk,
                                'decision_id': decision.pk,
                                'new_status': 'ESCALATED',
                                'requires_second_approval': False,
                                'message': 'Amount exceeds your approval limit. Application escalated to a senior underwriter.',
                                'version': app.version,
                            }, status=status.HTTP_200_OK)

                        # Task 2: maker-checker via requires_second flag
                        requires_second = (action == 'APPROVE' and approved_amount > checker_limit)
                        emi_val = self._emi(approved_amount, rate, tenure)
                    else:
                        rate, emi_val, requires_second = None, None, False

                    # Map action → target status (state machine validates legality)
                    status_map = {
                        'APPROVE': 'PENDING_SECOND_APPROVAL' if requires_second else 'APPROVED',
                        'COUNTER_OFFER': 'COUNTER_OFFERED',
                        'REJECT': 'REJECTED',
                        'REQUEST_INFO': 'INFO_REQUESTED',
                        'ESCALATE': 'ESCALATED',
                    }
                    target_status = status_map[action]

                    decision = Decision.objects.create(
                        application=app, actor=request.user, action=action,
                        approved_amount=approved_amount if action in {'APPROVE', 'COUNTER_OFFER'} else None,
                        tenure_months=tenure if action in {'APPROVE', 'COUNTER_OFFER'} else None,
                        interest_rate=rate,
                        conditions=request.data.get('conditions', []) or [],
                        reason_codes=reason_codes,
                        owner_reason_texts=reason_texts(reason_codes), notes=notes,
                        ml_override_justification=justification,
                        requires_second_approval=requires_second,
                        policy_version=policy_version,
                    )

                    # Task 1: use state machine (writes AuditLog internally)
                    transition(app, target_status, request.user,
                               reason=justification or notes or ', '.join(reason_codes))

                    info_request = None
                    if action == 'REQUEST_INFO':
                        info_request = InfoRequest.objects.create(
                            application=app, decision=decision, requested_by=request.user,
                            message=info_fields['message'],
                            requested_document_types=info_fields['requested_document_types'],
                            due_date=info_fields['due_date'],
                        )
                        notify_owner_event(
                            app.user, 'INFO_REQUESTED', 'More information requested',
                            info_fields['message'], '/dashboard/loan', entity_id=app.pk,
                            email_body='Your underwriter has requested more information '
                                       'for your loan application.',
                        )

                    if action in {'APPROVE', 'COUNTER_OFFER'}:
                        app.approved_amount = float(approved_amount)
                        app.tenure_months = tenure
                        app.interest_rate = float(rate)
                        app.monthly_installment = float(emi_val)
                        app.save(update_fields=['approved_amount', 'tenure_months', 'interest_rate', 'monthly_installment'])

                # Task 2: bump version after every successful decision
                LoanApplication.objects.filter(pk=app.pk).update(version=app.version + 1)
                app.refresh_from_db(fields=['version', 'status', 'approved_amount',
                                            'interest_rate', 'monthly_installment'])

                if action in {'APPROVE', 'COUNTER_OFFER', 'REJECT'}:
                    outcome = {'APPROVE': 'approved', 'COUNTER_OFFER': 'given a counter-offer',
                               'REJECT': 'rejected'}[action]
                    reasons = ', '.join(reason_texts(reason_codes))
                    detail = f' Reasons given: {reasons}.' if reasons else ''
                    notify_owner_event(
                        app.user, 'DECISION', 'Decision on your loan application',
                        f'Application #{app.pk} has been {outcome}.{detail}',
                        '/dashboard/loan', entity_id=app.pk,
                        email_body=f'Your loan application has been {outcome}.{detail}',
                    )

                if decision.requires_second_approval:
                    approvers = User.objects.filter(
                        profile__role__in=['SENIOR_UNDERWRITER'],
                        profile__bank=app.bank,
                    ).exclude(pk=request.user.pk)
                    notify_users(
                        approvers, 'SECOND_APPROVAL', 'Second approval required',
                        f'Application #{app.pk} is awaiting second approval for {app.approved_amount:.2f}.',
                        'LoanApplication', app.pk,
                    )

                return Response({
                    'status': 'success',
                    'application_id': app.pk,
                    'decision_id': decision.pk,
                    'new_status': app.status,
                    'requires_second_approval': decision.requires_second_approval,
                    'emi_preview': float(app.monthly_installment),
                    'interest_rate': float(rate) if rate is not None else None,
                    'reason_texts': reason_texts(reason_codes),
                    'info_request_id': info_request.pk if info_request else None,
                    'version': app.version,  # client echoes this back on the next request
                }, status=status.HTTP_200_OK)

        except InvalidTransitionError as exc:
            return Response(
                {'error': {'code': 'INVALID_TRANSITION', 'message': str(exc)}},
                status=status.HTTP_409_CONFLICT,
            )
        except LoanApplication.DoesNotExist:
            return Response(
                {'error': {'code': 'NOT_FOUND', 'message': 'Loan application not found.'}},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as exc:
            logger.error(f"Decision processing failed for app #{pk}: {exc}")
            return Response(
                {'error': {'code': 'DECISION_FAILED', 'message': 'Unable to record decision.'}},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
