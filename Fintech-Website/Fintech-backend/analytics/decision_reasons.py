"""Rejection reason codes and the plain language shown to business owners."""

REJECTION_REASON_TEXTS = {
    'LOW_SCORE': 'Your business credit score was below the level needed for this offer.',
    'LOW_DSCR': 'The projected cash flow was not enough to comfortably cover the repayments.',
    'INSUFFICIENT_HISTORY': 'There is not enough trading history to assess this application yet.',
    'DOCUMENT_ISSUE': 'Some of the information or documents supplied could not be verified.',
    'HIGH_EXISTING_DEBT': 'Existing loan commitments leave too little room for a new repayment.',
    'POLICY_EXCLUSION': 'This application falls outside the lending policy for this bank.',
    'OTHER': 'The underwriter could not offer terms for this application at this time.',
}


def reason_texts(codes):
    """Owner-facing text for stored codes, safe for unknown legacy values."""
    return [REJECTION_REASON_TEXTS.get(str(code), str(code)) for code in (codes or [])]
