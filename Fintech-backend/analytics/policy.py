from django.db import IntegrityError, transaction
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from authentication.models import Profile
from .models import AuditLog, ModelInfo, Policy


def _is_admin(user):
    try:
        return Profile.objects.get(user=user).role == 'ADMIN'
    except Profile.DoesNotExist:
        return False


def _policy_data(policy):
    return {
        'version': policy.version, 'min_score': policy.min_score,
        'min_dscr': float(policy.min_dscr), 'max_amount': float(policy.max_amount),
        'tier_rules': policy.tier_rules, 'sla_hours': policy.sla_hours,
        'maker_checker_threshold': float(policy.maker_checker_threshold),
        'auto_decision_rules': policy.auto_decision_rules,
        'is_active': policy.is_active, 'created_at': policy.created_at.isoformat(),
    }


class PolicyView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _is_admin(request.user):
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Policy administration requires admin access.'}}, status=403)
        policies = Policy.objects.all()
        return Response({'active': _policy_data(policies.filter(is_active=True).first()) if policies.filter(is_active=True).exists() else None,
                         'versions': [_policy_data(policy) for policy in policies]})

    def post(self, request):
        if not _is_admin(request.user):
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Policy administration requires admin access.'}}, status=403)
        required = ('version', 'min_score', 'min_dscr', 'max_amount', 'tier_rules', 'sla_hours', 'maker_checker_threshold')
        missing = [field for field in required if field not in request.data]
        if missing:
            return Response({'error': {'code': 'INVALID_POLICY', 'message': f'Missing fields: {", ".join(missing)}'}}, status=400)
        try:
            with transaction.atomic():
                Policy.objects.filter(is_active=True).update(is_active=False)
                policy = Policy.objects.create(
                    version=str(request.data['version']).strip(),
                    min_score=int(request.data['min_score']),
                    min_dscr=request.data['min_dscr'],
                    max_amount=request.data['max_amount'],
                    tier_rules=request.data['tier_rules'],
                    sla_hours=int(request.data['sla_hours']),
                    maker_checker_threshold=request.data['maker_checker_threshold'],
                    auto_decision_rules=request.data.get('auto_decision_rules', {}),
                    is_active=True, created_by=request.user,
                )
                AuditLog.objects.create(
                    actor=request.user, action='POLICY_PUBLISHED', entity='Policy',
                    entity_id=str(policy.pk), after_json=_policy_data(policy),
                    reason='New policy version published.',
                )
        except IntegrityError:
            return Response({'error': {'code': 'DUPLICATE_VERSION', 'message': 'Policy version already exists.'}}, status=409)
        except (TypeError, ValueError):
            return Response({'error': {'code': 'INVALID_POLICY', 'message': 'Policy values are invalid.'}}, status=400)
        return Response(_policy_data(policy), status=201)


class ModelInfoView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _is_admin(request.user):
            return Response({'error': {'code': 'FORBIDDEN', 'message': 'Model administration requires admin access.'}}, status=403)
        model = ModelInfo.objects.filter(is_active=True).order_by('-created_at').first()
        if not model:
            return Response({'model': None})
        return Response({'model': {
            'version': model.version, 'auc': float(model.auc) if model.auc is not None else None,
            'ks': float(model.ks) if model.ks is not None else None,
            'feature_importances': model.feature_importances, 'drift': model.drift,
            'created_at': model.created_at.isoformat(),
        }})
