"""
Explicit loan-application state machine.

All status changes MUST go through transition() – never assign
LoanApplication.status directly in business logic.
"""
from __future__ import annotations

from django.db import transaction

from .models import AuditLog

# ---------------------------------------------------------------------------
# Allowed transitions table
# ---------------------------------------------------------------------------
# Map: current_status -> set of statuses it may move to.
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    'SUBMITTED':             {'UNDER_REVIEW', 'REJECTED', 'INFO_REQUESTED'},
    'UNDER_REVIEW':          {'PRE_APPROVED', 'APPROVED', 'REJECTED',
                              'INFO_REQUESTED', 'ESCALATED', 'PENDING_SECOND_APPROVAL'},
    'PRE_APPROVED':          {'APPROVED', 'REJECTED', 'INFO_REQUESTED', 'ESCALATED',
                              'PENDING_SECOND_APPROVAL'},
    'PENDING_SECOND_APPROVAL': {'APPROVED', 'REJECTED', 'ESCALATED'},
    'INFO_REQUESTED':        {'UNDER_REVIEW', 'SUBMITTED'},
    'ESCALATED':             {'UNDER_REVIEW', 'PRE_APPROVED', 'APPROVED', 'REJECTED'},
    'APPROVED':              {'DISBURSING', 'REJECTED'},
    'DISBURSING':            {'DISBURSED', 'DISBURSEMENT_FAILED', 'RETRYING'},
    'DISBURSED':             set(),           # terminal
    'DISBURSEMENT_FAILED':   {'RETRYING', 'FAILED_FINAL'},
    'RETRYING':              {'DISBURSING', 'FAILED_FINAL'},
    'FAILED_FINAL':          set(),           # terminal
    'REJECTED':              set(),           # terminal
    # Legacy status kept for data-compatibility; treated same as UNDER_REVIEW
    'COUNTER_OFFERED':       {'UNDER_REVIEW', 'APPROVED', 'REJECTED'},
}

# All valid status codes (union of all keys + reachable targets)
ALL_STATUSES: set[str] = set(ALLOWED_TRANSITIONS.keys()) | {
    s for targets in ALLOWED_TRANSITIONS.values() for s in targets
}


class InvalidTransitionError(Exception):
    """Raised when a requested status move is not permitted."""


def transition(application, new_status: str, actor, reason: str = '') -> None:
    """
    Validate and apply a status transition on *application*.

    Saves the application row (status field only) and writes an AuditLog row,
    both inside the caller's existing transaction.

    Raises
    ------
    InvalidTransitionError
        If the move from application.status -> new_status is not in
        ALLOWED_TRANSITIONS, or new_status is not a known status.
    """
    current = application.status

    if new_status not in ALL_STATUSES:
        raise InvalidTransitionError(
            f"'{new_status}' is not a recognised LoanApplication status."
        )

    allowed = ALLOWED_TRANSITIONS.get(current, set())
    if new_status not in allowed:
        raise InvalidTransitionError(
            f"Transition '{current}' → '{new_status}' is not permitted."
        )

    before_status = current
    application.status = new_status
    application.save(update_fields=['status', 'updated_at'])

    AuditLog.objects.create(
        actor=actor,
        action=f'STATUS_TRANSITION',
        entity='LoanApplication',
        entity_id=str(application.pk),
        before_json={'status': before_status},
        after_json={'status': new_status},
        reason=reason,
        bank=getattr(application, 'bank', None),
    )


# ---------------------------------------------------------------------------
# Auto-approval gate (Task 4)
# ---------------------------------------------------------------------------

def data_is_verified(application) -> bool:
    """
    True only when the business has at least 3 distinct months of verified transactions.
    """
    if not application or not getattr(application, 'user_id', None):
        return False
    from .models import Transaction
    verified_txns = Transaction.objects.filter(user=application.user, is_verified=True)
    months = set()
    for txn in verified_txns:
        d = str(txn.date).strip()
        if len(d) >= 7:
            months.add(d[:7])
    return len(months) >= 3


def check_auto_approve(application, bank_cfg, credit_score: int, dscr: float) -> bool:
    """
    Return True only when ALL auto-approval conditions are satisfied:
      • amount ≤ bank_cfg.auto_approve_max
      • credit_score ≥ bank_cfg.min_score_auto_approve
      • dscr ≥ bank_cfg.min_dscr_auto_approve
      • data_is_verified(application) is True

    Currently always returns False because data_is_verified() returns False.
    """
    from decimal import Decimal
    if not data_is_verified(application):
        return False
    if Decimal(str(application.requested_amount)) > bank_cfg.auto_approve_max:
        return False
    if credit_score < bank_cfg.min_score_auto_approve:
        return False
    if Decimal(str(dscr)) < bank_cfg.min_dscr_auto_approve:
        return False
    return True
