"""Reusable tenant-scoping helpers shared by the analytics views."""
from rest_framework.permissions import BasePermission


def user_role(user):
    return getattr(getattr(user, 'profile', None), 'role', None)


def user_bank(user):
    profile = getattr(user, 'profile', None)
    return profile.bank if profile else None


class OwnerScopedQuerysetMixin:
    """Filter a queryset down to rows owned by ``request.user``."""

    owner_field = 'user'

    def owner_queryset(self, queryset, request):
        return queryset.filter(**{self.owner_field: request.user})


class BankScopedQuerysetMixin:
    """Filter a queryset down to the requesting user's bank.

    ``bank_lookup`` may be nested (e.g. ``application__bank``). Users without a
    bank get an empty queryset, never unrestricted rows.
    """

    bank_lookup = 'bank'

    def bank_queryset(self, queryset, request):
        bank = user_bank(request.user)
        if bank is None:
            return queryset.none()
        return queryset.filter(**{self.bank_lookup: bank})


class IsApplicationParticipant(BasePermission):
    """Object permission: the application owner, or an underwriter / bank admin
    of the application's own bank."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        application = getattr(obj, 'application', obj)
        user = request.user
        if application.user_id == getattr(user, 'id', None):
            return True
        if user_role(user) in {'JUNIOR_UNDERWRITER', 'SENIOR_UNDERWRITER', 'BANK_ADMIN'}:
            bank = user_bank(user)
            return bank is not None and application.bank_id == bank.id
        return False
