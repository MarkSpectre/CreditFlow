from rest_framework.permissions import BasePermission

from .models import Profile


class _RolePermission(BasePermission):
    roles = set()
    requires_active_bank = False

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated or not user.is_active:
            return False
        profile = Profile.objects.select_related('bank').filter(user_id=user.id).first()
        if not profile or profile.role not in self.roles:
            return False
        return not self.requires_active_bank or (
            profile.bank is not None and profile.bank.is_active
        )


class IsBusinessOwner(_RolePermission):
    roles = {'BUSINESS_OWNER'}


class IsOwnerOrUnderwriter(_RolePermission):
    """Explanation/memo access: the applicant or an underwriter."""

    roles = {'BUSINESS_OWNER', 'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER'}


class IsUnderwriter(_RolePermission):
    roles = {'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER'}
    requires_active_bank = True


class IsApplicationViewer(_RolePermission):
    """Application detail: the owner, or staff of the application's bank.
    The object-level ``IsApplicationParticipant`` narrows this per row."""

    roles = {'BUSINESS_OWNER', 'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER', 'BANK_ADMIN'}


class IsBankAdmin(_RolePermission):
    roles = {'BANK_ADMIN'}
    requires_active_bank = True


class IsUnderwriterOrBankAdmin(_RolePermission):
    """Read access to the application queue: underwriters and bank admins."""

    roles = {'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER', 'BANK_ADMIN'}
    requires_active_bank = True


class IsPlatformAdmin(_RolePermission):
    roles = {'PLATFORM_ADMIN'}


class IsBankAdminOrPlatformAdmin(BasePermission):
    """Audit-log viewers: a bank admin sees their bank; a platform admin sees
    platform-level (bank-less) events only."""

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated or not user.is_active:
            return False
        profile = Profile.objects.select_related('bank').filter(user_id=user.id).first()
        if not profile:
            return False
        if profile.role == 'PLATFORM_ADMIN':
            return True
        return profile.role == 'BANK_ADMIN' and profile.bank is not None and profile.bank.is_active
