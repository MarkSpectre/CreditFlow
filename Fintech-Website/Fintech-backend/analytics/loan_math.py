"""Shared, bank-safe loan math helpers (EMI and DSCR).

Both helpers accept ints/floats/Decimals and always return a Decimal, so callers
can serialise them however they need.
"""
from decimal import ROUND_HALF_UP, Decimal

# A DSCR is meaningless when the borrower has no obligations at all, so we report
# a capped ceiling instead of dividing by zero.
DSCR_CAP = Decimal('5.00')
_TWO_PLACES = Decimal('0.01')


def emi(amount, annual_rate_percent, tenure_months):
    """Equated monthly installment.

    Handles a 0% interest rate (straight principal / months) and rejects a
    non-positive tenure or amount. ``annual_rate_percent`` is a percentage, e.g.
    10.5 for 10.5%.
    """
    principal = Decimal(str(amount))
    months = int(tenure_months)
    if principal <= 0:
        raise ValueError('Amount must be greater than zero.')
    if months <= 0:
        raise ValueError('Tenure must be greater than zero.')
    monthly_rate = Decimal(str(annual_rate_percent)) / Decimal('1200')
    if monthly_rate <= 0:
        return (principal / months).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)
    factor = (Decimal('1') + monthly_rate) ** months
    return (principal * monthly_rate * factor / (factor - Decimal('1'))).quantize(
        _TWO_PLACES, rounding=ROUND_HALF_UP,
    )


def dscr(income, total_obligations):
    """Debt Service Coverage Ratio, capped at ``DSCR_CAP``.

    Zero (or negative) total obligations would divide by zero, so we return the
    cap. ``income`` must be non-negative.
    """
    income = Decimal(str(income or 0))
    obligations = Decimal(str(total_obligations or 0))
    if income < 0:
        raise ValueError('Income must be non-negative.')
    if obligations <= 0:
        return DSCR_CAP
    return min((income / obligations).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP), DSCR_CAP)
