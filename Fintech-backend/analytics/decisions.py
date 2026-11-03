from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.db import transaction
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from django.contrib.auth.models import User
from .models import AuditLog, Decision, LoanApplication, Policy
from .notifications import notify_users
from authentication.models import Profile
from decimal import Decimal, InvalidOperation
import logging

logger = logging.getLogger(__name__)

class ApplicationDecisionView(APIView):
    """
    Handles loan underwriting decisions: Approve, Counter-Offer, Reject, Request Info, Escalate.
    Enforces ML-override justification and Maker-Checker thresholds.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    MAKER_CHECKER_LIMIT = Decimal('100000')
    ROLE_LIMITS = {'SENIOR_UNDERWRITER': MAKER_CHECKER_LIMIT, 'ADMIN': None}
    TIER_RATES = {'A': Decimal('10.5'), 'B': Decimal('12.5'), 'C': Decimal('14.5'), 'D': Decimal('17.5')}
    ACTIONS = {'APPROVE', 'COUNTER_OFFER', 'REJECT', 'REQUEST_INFO', 'ESCALATE', 'SECOND_APPROVE'}

    def _role(self, user):
        try:
            return Profile.objects.get(user=user).role
        except Profile.DoesNotExist:
            return None

    @staticmethod
    def _emi(amount, rate, tenure):
        principal = Decimal(amount)
        months = int(tenure)
        if months <= 0:
            raise ValueError('Tenure must be greater than zero.')
        monthly_rate = Decimal(rate) / Decimal('1200')
        if monthly_rate == 0:
            return (principal / months).quantize(Decimal('0.01'))
        factor = (Decimal('1') + monthly_rate) ** months
        return (principal * monthly_rate * factor / (factor - Decimal('1'))).quantize(Decimal('0.01'))

    def post(self, request, pk):
        action = str(request.data.get('action', '')).upper()
        if action not in self.ACTIONS:
            return Response({'error': {'code': 'INVALID_ACTION', 'message': 'Unsupported decision action.'}},
                            status=status.HTTP_400_BAD_REQUEST)
        role = self._role(request.user)
        if role not in {'loan_officer', 'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER', 'ADMIN'}:
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'An underwriting role is required.'}},
                            status=status.HTTP_403_FORBIDDEN)
        if role == 'JUNIOR_UNDERWRITER':
            return Response({'error': {'code': 'RECOMMEND_ONLY', 'message': 'Junior underwriters may recommend only.'}},
                            status=status.HTTP_403_FORBIDDEN)

        try:
            with transaction.atomic():
                app = LoanApplication.objects.select_for_update().select_related('user').get(pk=pk)
                policy = Policy.objects.filter(is_active=True).order_by('-created_at').first()
                policy_version = policy.version if policy else 'policy-default'
                max_amount = Decimal(str(policy.max_amount)) if policy else Decimal('1000000')
                checker_limit = Decimal(str(policy.maker_checker_threshold)) if policy else self.MAKER_CHECKER_LIMIT
                tier_rules = policy.tier_rules if policy else {}
                reason_codes = request.data.get('reason_codes', [])
                if not isinstance(reason_codes, list):
                    return Response({'error': {'code': 'INVALID_REASON_CODES', 'message': 'Reason codes must be a list.'}},
                                    status=status.HTTP_400_BAD_REQUEST)
                notes = str(request.data.get('notes', '')).strip()
                justification = str(request.data.get('ml_override_justification', '')).strip()
                tier_letter = (app.risk_tier or 'B').upper().split('TIER ')[-1][:1]
                override = (action == 'APPROVE' and tier_letter == 'D') or (action == 'REJECT' and tier_letter == 'A')
                if override and not justification:
                    return Response({'error': {'code': 'OVERRIDE_JUSTIFICATION_REQUIRED',
                                                'message': 'A written ML override justification is required.'}},
                                    status=status.HTTP_400_BAD_REQUEST)
                if action == 'REJECT' and (not reason_codes or not notes):
                    return Response({'error': {'code': 'REJECTION_DETAILS_REQUIRED',
                                                'message': 'Rejection reason codes and a note are required.'}},
                                    status=status.HTTP_400_BAD_REQUEST)
                if action == 'SECOND_APPROVE':
                    if app.status != 'PENDING_SECOND_APPROVAL':
                        return Response({'error': {'code': 'INVALID_STATE', 'message': 'Application is not awaiting second approval.'}},
                                        status=status.HTTP_409_CONFLICT)
                    original = app.decisions.filter(action='APPROVE', requires_second_approval=True).first()
                    if not original or original.actor_id == request.user.id:
                        return Response({'error': {'code': 'MAKER_CHECKER_REQUIRED',
                                                    'message': 'A different approver must complete this decision.'}},
                                        status=status.HTTP_403_FORBIDDEN)
                    original.second_approver = request.user
                    original.save(update_fields=['second_approver'])
                    action_status = 'APPROVED'
                    approved_amount = original.approved_amount
                    tenure = original.tenure_months
                    rate = original.interest_rate
                    decision = Decision.objects.create(
                        application=app, actor=request.user, action=action,
                        approved_amount=approved_amount, tenure_months=tenure, interest_rate=rate,
                        notes=notes, requires_second_approval=False, policy_version=policy_version,
                    )
                else:
                    try:
                        approved_amount = Decimal(str(request.data.get('approved_amount', app.requested_amount)))
                        tenure = int(request.data.get('tenure_months', app.tenure_months))
                    except (InvalidOperation, TypeError, ValueError):
                        return Response({'error': {'code': 'INVALID_TERMS', 'message': 'Amount and tenure must be valid.'}},
                                        status=status.HTTP_400_BAD_REQUEST)
                    if action in {'APPROVE', 'COUNTER_OFFER'}:
                        if approved_amount <= 0 or approved_amount > Decimal(str(app.requested_amount)):
                            return Response({'error': {'code': 'INVALID_AMOUNT',
                                                        'message': 'Amount must be positive and no greater than requested amount.'}},
                                            status=status.HTTP_400_BAD_REQUEST)
                        if approved_amount > max_amount:
                            return Response({'error': {'code': 'POLICY_MAX_AMOUNT',
                                                            'message': 'Amount exceeds the active policy maximum.'}},
                                                status=status.HTTP_400_BAD_REQUEST)
                        if tenure < 1 or tenure > 120:
                            return Response({'error': {'code': 'INVALID_TENURE', 'message': 'Tenure must be between 1 and 120 months.'}},
                                            status=status.HTTP_400_BAD_REQUEST)
                        tier_rule = tier_rules.get(tier_letter, {})
                        rate = Decimal(str(tier_rule.get('rate', self.TIER_RATES.get(tier_letter, self.TIER_RATES['C']))))
                        tier_max = tier_rule.get('max_amount')
                        if tier_max is not None and approved_amount > Decimal(str(tier_max)):
                            return Response({'error': {'code': 'POLICY_TIER_MAX_AMOUNT',
                                                        'message': f'Amount exceeds the {tier_letter} tier policy maximum.'}},
                                            status=status.HTTP_400_BAD_REQUEST)
                        requires_second = action == 'APPROVE' and approved_amount > checker_limit
                        emi = self._emi(approved_amount, rate, tenure)
                    else:
                        rate, emi, requires_second = None, None, False
                    status_map = {
                        'APPROVE': 'PENDING_SECOND_APPROVAL' if requires_second else 'APPROVED',
                        'COUNTER_OFFER': 'COUNTER_OFFERED', 'REJECT': 'REJECTED',
                        'REQUEST_INFO': 'INFO_REQUESTED', 'ESCALATE': 'ESCALATED',
                    }
                    action_status = status_map[action]
                    decision = Decision.objects.create(
                        application=app, actor=request.user, action=action,
                        approved_amount=approved_amount if action in {'APPROVE', 'COUNTER_OFFER'} else None,
                        tenure_months=tenure if action in {'APPROVE', 'COUNTER_OFFER'} else None,
                        interest_rate=rate, conditions=request.data.get('conditions', []) or [],
                        reason_codes=reason_codes, notes=notes,
                        ml_override_justification=justification, requires_second_approval=requires_second,
                        policy_version=policy_version,
                    )

                before = {'status': app.status, 'approved_amount': app.approved_amount,
                          'interest_rate': app.interest_rate, 'monthly_installment': app.monthly_installment}
                app.status = action_status
                if action_status == 'APPROVED':
                    app.approved_amount = float(approved_amount)
                    app.tenure_months = tenure
                    app.interest_rate = float(rate)
                    app.monthly_installment = float(self._emi(approved_amount, rate, tenure))
                elif action == 'COUNTER_OFFER':
                    app.approved_amount = float(approved_amount)
                    app.tenure_months = tenure
                    app.interest_rate = float(rate)
                    app.monthly_installment = float(emi)
                app.save(update_fields=['status', 'approved_amount', 'tenure_months', 'interest_rate', 'monthly_installment'])
                after = {'status': app.status, 'approved_amount': app.approved_amount,
                         'interest_rate': app.interest_rate, 'monthly_installment': app.monthly_installment}
                AuditLog.objects.create(
                    actor=request.user, action=f'DECISION_{action}', entity='LoanApplication',
                    entity_id=str(app.pk), before_json=before, after_json=after,
                    reason=justification or notes or ', '.join(reason_codes),
                    ip=request.META.get('REMOTE_ADDR'),
                )
                if decision.requires_second_approval:
                    approvers = User.objects.filter(
                        profile__role__in=['SENIOR_UNDERWRITER', 'ADMIN'],
                    ).exclude(pk=request.user.pk)
                    notify_users(
                        approvers, 'SECOND_APPROVAL', 'Second approval required',
                        f'Application #{app.pk} is awaiting second approval for {app.approved_amount:.2f}.',
                        'LoanApplication', app.pk,
                    )
                return Response({
                    'status': 'success', 'application_id': app.pk, 'decision_id': decision.pk,
                    'new_status': app.status, 'requires_second_approval': decision.requires_second_approval,
                    'emi_preview': float(app.monthly_installment), 'interest_rate': float(rate) if rate is not None else None,
                }, status=status.HTTP_200_OK)
        except Exception as e:
            logger.error(f"Decision processing failed for app #{pk}: {str(e)}")
            if isinstance(e, LoanApplication.DoesNotExist):
                return Response({'error': {'code': 'NOT_FOUND', 'message': 'Loan application not found.'}},
                                status=status.HTTP_404_NOT_FOUND)
            return Response({'error': {'code': 'DECISION_FAILED', 'message': 'Unable to record decision.'}},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR)