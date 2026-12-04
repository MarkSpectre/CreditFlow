"""Platform-admin and bank-admin portal endpoints (Part 5)."""
from decimal import Decimal, InvalidOperation

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.db.models import PROTECT, ProtectedError
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.models import AuditLog

from .auth_services import blacklist_user_tokens, deactivate_user
from .credentials_service import issue_temp_credentials
from .models import Bank, BankSettings, Profile, bank_settings, get_user_bank
from .permissions import IsBankAdmin, IsBusinessOwner, IsPlatformAdmin

STAFF_ROLES = ('JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER')
MAX_BANK_ADMINS = 2
EMAIL_IN_USE = {'error': 'Email already in use'}
CREDENTIAL_ERROR = {'error': 'Could not send credentials'}


def _credential_error(exc):
    """Surface the real delivery error so the admin can fix the mail setup."""
    return Response(
        {'error': f'Could not send credentials: {exc}'},
        status=status.HTTP_502_BAD_GATEWAY,
    )


def _delete_staff_account(request, user, label):
    """Blacklist tokens, keep an audit trail, then remove a staff account.

    AuditLog.actor (and Decision.second_approver) are PROTECT FKs back to User.
    They are nullable, so detach them before deleting to preserve the history
    while allowing the account to be removed. Non-detachable references (e.g. a
    loan decision authored by an underwriter) make deletion unsafe: report that
    clearly instead of raising a 500.
    """
    email, role = user.email, user.profile.role
    try:
        with transaction.atomic():
            blacklist_user_tokens(user)
            AuditLog.objects.create(
                actor=request.user,
                action=f'{label}_deleted',
                entity='USER',
                entity_id=str(email),
                after_json={'email': email, 'role': role},
                ip=request.META.get('REMOTE_ADDR'),
                bank=get_user_bank(request.user),
            )
            for relation in User._meta.related_objects:
                field = relation.field
                if (
                    getattr(field.remote_field, 'on_delete', None) == PROTECT
                    and field.null
                ):
                    relation.related_model._default_manager.filter(
                        **{field.name: user}
                    ).update(**{field.name: None})
            user.delete()
    except ProtectedError:
        return Response(
            {'error': 'This account is linked to loan records and cannot be '
                      'deleted. Deactivate it instead.'},
            status=status.HTTP_409_CONFLICT,
        )
    return Response({'deleted': True, 'email': email, 'role': role})


def _audit(request, action, entity, entity_id, **after):
    actor = request.user if request.user.is_authenticated else None
    AuditLog.objects.create(
        actor=actor,
        action=action,
        entity=entity,
        entity_id=str(entity_id),
        after_json=after,
        ip=request.META.get('REMOTE_ADDR'),
        bank=get_user_bank(actor) if actor else None,
    )


def _portal_for_role(role):
    return 'BANK_ADMIN' if role == 'BANK_ADMIN' else 'UNDERWRITER'


def _active_admin_count(bank):
    return Profile.objects.filter(bank=bank, role='BANK_ADMIN', user__is_active=True).count()


def _account_payload(user):
    return {
        'id': user.id,
        'name': user.first_name,
        'email': user.email,
        'role': user.profile.role,
        'bank': user.profile.bank_id,
        'is_active': user.is_active,
        'must_change_password': user.profile.must_change_password,
    }


def _bank_payload(bank):
    return {
        'id': bank.id,
        'name': bank.name,
        'code': bank.code,
        'is_active': bank.is_active,
        'active_admin_count': _active_admin_count(bank),
    }


def _create_portal_account(request, email, name, role, bank):
    """Create user + profile and issue temp credentials atomically.

    Returns the user, or a 502 Response if emailing failed (transaction rolled back).
    """
    try:
        with transaction.atomic():
            user = User.objects.create_user(username=email, email=email, first_name=name)
            Profile.objects.create(user=user, role=role, bank=bank, created_by=request.user)
            issue_temp_credentials(user, _portal_for_role(role))
    except Exception as exc:
        return None, _credential_error(exc)
    return user, None


class PlatformUsersView(APIView):
    """Platform-wide account directory (no financial data, per tenancy rules)."""
    permission_classes = [IsPlatformAdmin]

    def get(self, request):
        profiles = Profile.objects.select_related('user', 'bank').order_by('-user__date_joined')[:200]
        return Response({'users': [{
            'id': p.user.id,
            'name': p.user.get_full_name(),
            'email': p.user.email,
            'role': p.role,
            'bank': p.bank.name if p.bank else None,
            'is_active': p.user.is_active,
            'must_change_password': p.must_change_password,
            'date_joined': p.user.date_joined,
        } for p in profiles]})


class PlatformBankListCreateView(APIView):
    permission_classes = [IsPlatformAdmin]

    def get(self, request):
        return Response({'banks': [_bank_payload(b) for b in Bank.objects.all().order_by('id')]})

    def post(self, request):
        name = (request.data.get('name') or '').strip()
        code = (request.data.get('code') or '').strip()
        if not name or not code:
            return Response({'error': 'name and code are required'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            bank = Bank.objects.create(name=name, code=code, created_by=request.user)
            BankSettings.objects.create(bank=bank)
        except IntegrityError:
            return Response({'error': 'Bank name or code already exists'}, status=status.HTTP_409_CONFLICT)
        _audit(request, 'bank_created', 'BANK', bank.id, name=bank.name, code=bank.code)
        return Response(_bank_payload(bank), status=status.HTTP_201_CREATED)


class PlatformBankDetailView(APIView):
    permission_classes = [IsPlatformAdmin]

    def patch(self, request, pk):
        bank = get_object_or_404(Bank, pk=pk)
        if 'is_active' not in request.data:
            return Response({'error': 'is_active is required'}, status=status.HTTP_400_BAD_REQUEST)
        bank.is_active = bool(request.data.get('is_active'))
        bank.save(update_fields=['is_active'])
        if not bank.is_active:
            for profile in Profile.objects.filter(bank=bank).select_related('user'):
                blacklist_user_tokens(profile.user)
        _audit(request, 'bank_updated', 'BANK', bank.id, is_active=bank.is_active)
        return Response(_bank_payload(bank))


class PlatformBankAdminListCreateView(APIView):
    permission_classes = [IsPlatformAdmin]

    def get(self, request, pk):
        bank = get_object_or_404(Bank, pk=pk)
        admins = Profile.objects.filter(bank=bank, role='BANK_ADMIN').select_related('user')
        return Response({'admins': [_account_payload(p.user) for p in admins]})

    def post(self, request, pk):
        email = (request.data.get('email') or '').strip().lower()
        name = (request.data.get('name') or '').strip()
        if not email or not name:
            return Response({'error': 'name and email are required'}, status=status.HTTP_400_BAD_REQUEST)
        if User.objects.filter(email__iexact=email).exists():
            return Response(EMAIL_IN_USE, status=status.HTTP_409_CONFLICT)
        try:
            with transaction.atomic():
                bank = Bank.objects.select_for_update().get(pk=pk)
                if _active_admin_count(bank) >= MAX_BANK_ADMINS:
                    return Response(
                        {'error': 'Bank already has maximum active admins'},
                        status=status.HTTP_409_CONFLICT,
                    )
                user, error = _create_portal_account(request, email, name, 'BANK_ADMIN', bank)
                if error:
                    return error
        except Bank.DoesNotExist:
            return Response({'error': 'Bank not found'}, status=status.HTTP_404_NOT_FOUND)
        _audit(request, 'bank_admin_created', 'USER', user.email, role='BANK_ADMIN', bank=bank.id)
        return Response(_account_payload(user), status=status.HTTP_201_CREATED)


class PlatformBankAdminDetailView(APIView):
    permission_classes = [IsPlatformAdmin]

    def patch(self, request, pk):
        profile = get_object_or_404(Profile, user__id=pk, role='BANK_ADMIN')
        if 'is_active' not in request.data:
            return Response({'error': 'is_active is required'}, status=status.HTTP_400_BAD_REQUEST)
        user = profile.user
        if not request.data.get('is_active'):
            deactivate_user(user, actor=request.user)
        else:
            try:
                with transaction.atomic():
                    bank = Bank.objects.select_for_update().get(pk=profile.bank_id)
                    if _active_admin_count(bank) >= MAX_BANK_ADMINS:
                        return Response(
                            {'error': 'Bank already has maximum active admins'},
                            status=status.HTTP_409_CONFLICT,
                        )
                    user.is_active = True
                    user.save(update_fields=['is_active'])
            except Bank.DoesNotExist:
                return Response({'error': 'Bank not found'}, status=status.HTTP_404_NOT_FOUND)
        _audit(request, 'bank_admin_updated', 'USER', user.email, is_active=user.is_active)
        return Response(_account_payload(user))

    def delete(self, request, pk):
        profile = get_object_or_404(Profile, user__id=pk, role='BANK_ADMIN')
        return _delete_staff_account(request, profile.user, 'bank_admin')


class PlatformBankAdminResendView(APIView):
    permission_classes = [IsPlatformAdmin]

    def post(self, request, pk):
        profile = get_object_or_404(Profile, user__id=pk, role='BANK_ADMIN')
        try:
            issue_temp_credentials(profile.user, 'BANK_ADMIN')
        except Exception as exc:
            return _credential_error(exc)
        _audit(request, 'credentials_resent', 'USER', profile.user.email, role='BANK_ADMIN')
        return Response(_account_payload(profile.user))


class PlatformStaffDetailView(APIView):
    """Platform-level oversight of underwriter accounts (all banks)."""
    permission_classes = [IsPlatformAdmin]

    def post(self, request, pk):
        profile = get_object_or_404(Profile, user__id=pk, role__in=STAFF_ROLES)
        try:
            issue_temp_credentials(profile.user, 'UNDERWRITER')
        except Exception as exc:
            return _credential_error(exc)
        _audit(request, 'credentials_resent', 'USER', profile.user.email, role=profile.role)
        return Response(_account_payload(profile.user))

    def delete(self, request, pk):
        profile = get_object_or_404(Profile, user__id=pk, role__in=STAFF_ROLES)
        return _delete_staff_account(request, profile.user, 'staff')


class BankStaffListCreateView(APIView):
    permission_classes = [IsBankAdmin]

    def get(self, request):
        bank = request.user.profile.bank
        staff = Profile.objects.filter(
            bank=bank, role__in=STAFF_ROLES,
        ).select_related('user')
        return Response({'staff': [_account_payload(p.user) for p in staff]})

    def post(self, request):
        bank = request.user.profile.bank
        email = (request.data.get('email') or '').strip().lower()
        name = (request.data.get('name') or '').strip()
        role = request.data.get('role')
        if role not in STAFF_ROLES:
            return Response({'error': 'Invalid staff role'}, status=status.HTTP_400_BAD_REQUEST)
        if not email or not name:
            return Response({'error': 'name and email are required'}, status=status.HTTP_400_BAD_REQUEST)
        if User.objects.filter(email__iexact=email).exists():
            return Response(EMAIL_IN_USE, status=status.HTTP_409_CONFLICT)
        user, error = _create_portal_account(request, email, name, role, bank)
        if error:
            return error
        _audit(request, 'staff_created', 'USER', user.email, role=role, bank=bank.id)
        return Response(_account_payload(user), status=status.HTTP_201_CREATED)


class BankStaffDetailView(APIView):
    permission_classes = [IsBankAdmin]

    def patch(self, request, pk):
        bank = request.user.profile.bank
        profile = get_object_or_404(Profile, user__id=pk, bank=bank, role__in=STAFF_ROLES)
        if 'is_active' not in request.data:
            return Response({'error': 'is_active is required'}, status=status.HTTP_400_BAD_REQUEST)
        user = profile.user
        if request.data.get('is_active'):
            user.is_active = True
            user.save(update_fields=['is_active'])
        else:
            deactivate_user(user, actor=request.user)
        _audit(request, 'staff_updated', 'USER', user.email, is_active=user.is_active)
        return Response(_account_payload(user))


class BankStaffResendView(APIView):
    permission_classes = [IsBankAdmin]

    def post(self, request, pk):
        bank = request.user.profile.bank
        profile = get_object_or_404(Profile, user__id=pk, bank=bank, role__in=STAFF_ROLES)
        try:
            issue_temp_credentials(profile.user, 'UNDERWRITER')
        except Exception as exc:
            return _credential_error(exc)
        _audit(request, 'credentials_resent', 'USER', profile.user.email, role=profile.role)
        return Response(_account_payload(profile.user))


class PublicBankListView(APIView):
    permission_classes = [IsBusinessOwner]

    def get(self, request):
        banks = Bank.objects.filter(is_active=True).order_by('name')
        return Response({'banks': [{'id': b.id, 'name': b.name} for b in banks]})


# field -> (kind, min, max); min/max are None when unbounded.
SETTINGS_RULES = {
    'auto_approve_max': ('decimal', Decimal('0.01'), None),
    'min_score_auto_approve': ('int', 300, 850),
    'min_dscr_auto_approve': ('decimal', Decimal('0'), Decimal('5')),
    'preapprove_min_score': ('int', 300, 850),
    'preapprove_min_dscr': ('decimal', Decimal('0'), Decimal('5')),
    'junior_approval_limit': ('decimal', Decimal('0.01'), None),
    'max_loan_amount': ('decimal', Decimal('0.01'), None),
    'min_tenure_months': ('int', 1, 600),
    'max_tenure_months': ('int', 1, 600),
    'cooldown_days': ('int', 0, 365),
    'sla_hours': ('int', 1, 720),
}


def _settings_payload(settings_obj):
    return {
        'auto_approve_max': float(settings_obj.auto_approve_max),
        'min_score_auto_approve': settings_obj.min_score_auto_approve,
        'min_dscr_auto_approve': float(settings_obj.min_dscr_auto_approve),
        'preapprove_min_score': settings_obj.preapprove_min_score,
        'preapprove_min_dscr': float(settings_obj.preapprove_min_dscr),
        'junior_approval_limit': float(settings_obj.junior_approval_limit),
        'max_loan_amount': float(settings_obj.max_loan_amount),
        'min_tenure_months': settings_obj.min_tenure_months,
        'max_tenure_months': settings_obj.max_tenure_months,
        'cooldown_days': settings_obj.cooldown_days,
        'sla_hours': settings_obj.sla_hours,
    }


class BankSettingsView(APIView):
    """Read and update a bank admin's own underwriting settings."""

    permission_classes = [IsBankAdmin]

    def get(self, request):
        return Response(_settings_payload(bank_settings(request.user.profile.bank)))

    def patch(self, request):
        settings_obj = bank_settings(request.user.profile.bank)
        before = _settings_payload(settings_obj)
        for field, (kind, low, high) in SETTINGS_RULES.items():
            if field not in request.data:
                continue
            raw = request.data.get(field)
            try:
                value = int(raw) if kind == 'int' else Decimal(str(raw))
            except (InvalidOperation, TypeError, ValueError):
                return Response({'error': f'{field} must be a number'}, status=status.HTTP_400_BAD_REQUEST)
            if (low is not None and value < low) or (high is not None and value > high):
                bounds = f'between {low} and {high}' if high is not None else f'at least {low}'
                return Response({'error': f'{field} must be {bounds}'}, status=status.HTTP_400_BAD_REQUEST)
            setattr(settings_obj, field, value)
        if settings_obj.max_tenure_months < settings_obj.min_tenure_months:
            return Response({'error': 'max_tenure_months must be greater than or equal to min_tenure_months'},
                            status=status.HTTP_400_BAD_REQUEST)
        settings_obj.save()
        after = _settings_payload(settings_obj)
        AuditLog.objects.create(
            actor=request.user, action='bank_settings_updated', entity='BANK_SETTINGS',
            entity_id=str(settings_obj.bank_id), before_json=before, after_json=after,
            ip=request.META.get('REMOTE_ADDR'), bank=settings_obj.bank,
        )
        return Response(after)