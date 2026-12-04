"""Runs the statement parser over an uploaded document and stores results."""
from django.conf import settings

from analytics.models import Transaction
from analytics.services import recompute_business_metrics
from analytics.statement_parser import categorize, compute_integrity, parse_statement

from . import storage
from .models import Document


def _txn_prefix(document_id):
    return f'STM-{document_id}-'


def process_document(document_id):
    """Parse a CSV document into Transaction rows; idempotent per document."""
    document = Document.objects.select_related('owner').get(pk=document_id)
    parse_result = {}
    try:
        if not document.storage_path.lower().endswith('.csv'):
            parse_result = {'score': 0, 'flags': ['UNSUPPORTED_FORMAT'], 'row_count': 0}
            document.status = 'NEEDS_REVIEW'
        else:
            parsed = parse_statement(storage.download(document.storage_path))
            integrity = compute_integrity(parsed['rows'])
            verified = integrity['score'] >= settings.PARSER_MIN_INTEGRITY

            # Idempotent: replace any rows previously created for this document.
            Transaction.objects.filter(
                user=document.owner, source='STATEMENT_PARSED',
                txn_id__startswith=_txn_prefix(document.pk),
            ).delete()

            created = 0
            for index, row in enumerate(parsed['rows']):
                if not row['date'] or (row['debit'] is None and row['credit'] is None):
                    continue
                txn_type = 'credit' if row['credit'] is not None else 'debit'
                amount = row['credit'] if txn_type == 'credit' else row['debit']
                Transaction.objects.create(
                    user=document.owner,
                    txn_id=f'{_txn_prefix(document.pk)}{index:04d}',
                    date=row['date'],
                    merchant=row['description'] or 'Bank transaction',
                    category=categorize(row['description'], txn_type),
                    type=txn_type,
                    amount=abs(float(amount)),
                    status='Completed',
                    source='STATEMENT_PARSED',
                    is_verified=verified,
                    payment_method='Bank Statement',
                    reference=f'DOC-{document.pk}',
                )
                created += 1

            parse_result = {
                **integrity,
                'row_count': parsed['row_count'],
                'columns': parsed['columns'],
                'verified': verified,
                'transactions_created': created,
            }
            document.status = 'PARSED' if verified else 'NEEDS_REVIEW'
    except Exception:
        document.status = 'FAILED'
        parse_result = {'score': 0, 'flags': ['PARSE_FAILED'], 'row_count': 0}
    document.parse_result = parse_result
    document.save(update_fields=['status', 'parse_result'])

    profile = getattr(document.owner, 'business_profile', None)
    if profile is not None:
        recompute_business_metrics(profile)
    return parse_result
