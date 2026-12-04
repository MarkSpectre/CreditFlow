"""Bank-statement CSV parser with flexible Indian-bank column detection,
keyword categorization and integrity scoring."""
import hashlib
import re
from datetime import datetime

import pandas as pd

# --- Column detection -------------------------------------------------------

HEADER_ALIASES = {
    'date': ('date', 'txndate', 'transactiondate', 'valuedate', 'postingdate', 'postdate', 'tran date'),
    'description': ('description', 'narration', 'narrationdetails', 'particulars', 'details',
                    'remarks', 'transactionremarks', 'payee', 'memo', 'description1'),
    'debit': ('debit', 'debitamount', 'withdrawal', 'withdrawalamt', 'withdrawalamount',
              'withdrawals', 'payments', 'dr', 'moneyout', 'paidout'),
    'credit': ('credit', 'creditamount', 'deposit', 'deposits', 'depositamount',
               'receipts', 'cr', 'moneyin', 'paidin'),
    'amount': ('amount', 'txnamount', 'transactionamount', 'value', 'transactionvalue'),
    'type': ('type', 'txntype', 'transactiontype', 'drcr', 'debitcredit', 'typecrdr'),
    'balance': ('balance', 'closingbalance', 'availablebalance', 'runningbalance',
                'balanceamount', 'bal', 'closingbal'),
}

CATEGORY_KEYWORDS = {
    'SALES/RECEIPTS': ('sale', 'sales', 'receipt', 'invoice', 'customer payment', 'upi received',
                       'imps credit', 'neft credit', 'razorpay', 'paytm', 'ccavenue', 'shopify',
                       'settlement', 'cash deposit'),
    'SALARY': ('salary', 'payroll', 'wages', 'stipend', 'staff pay'),
    'RENT': ('rent', 'lease', 'property management'),
    'GST/TAX': ('gst', 'tax', 'tds', 'cess', 'duties', 'income tax', 'challan'),
    'EMI/LOAN': ('emi', 'loan', 'installment', 'instalment', 'finance', 'hdfc car loan',
                 'bfl', 'home loan', 'credit line'),
    'UTILITIES': ('electricity', 'power', 'water', 'gas', 'internet', 'broadband', 'airtel',
                  'jio', 'vodafone', 'mobile recharge', 'electric', 'mseb', 'bescom', 'torrent'),
}

# Score penalties
BALANCE_MISMATCH_PENALTY = 25     # per mismatched row (capped); any break is a strong tamper signal
BALANCE_MISMATCH_CAP = 40
DATE_ORDER_PENALTY = 10
DUPLICATE_PENALTY = 5             # per duplicate (capped)
DUPLICATE_CAP = 20
SHORT_PERIOD_PENALTY = 15
MIN_PERIOD_DAYS = 88              # ~3 months

_DATE_FORMATS = ('%d/%m/%Y', '%d-%m-%Y', '%d/%m/%y', '%d-%m-%y', '%Y-%m-%d', '%d %b %Y', '%d %b %y')


def _normalize_header(name):
    return re.sub(r'[^a-z0-9]', '', str(name or '').lower())


def _detect_columns(columns):
    mapping = {}
    normalized = [(col, _normalize_header(col)) for col in columns]
    for field, aliases in HEADER_ALIASES.items():
        for col, norm in normalized:
            if norm in aliases or any(norm.startswith(alias) for alias in aliases):
                mapping[field] = col
                break
    return mapping


def _clean_amount(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip().replace(',', '').replace('\u20b9', '').replace('₹', '').strip()
    if not text or text in ('-', '--', 'NA', 'N/A', 'nil', 'NIL'):
        return None
    negative = text.startswith('(') and text.endswith(')')
    text = text.strip('()')
    try:
        amount = float(text)
    except ValueError:
        return None
    if amount == 0:
        return None
    return -abs(amount) if negative else amount


def _parse_date(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip().split()[0] if str(value).strip() else ''
    text = re.sub(r'[^0-9a-zA-Z/\- ]', '', text)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def parse_statement(content):
    """Parse raw CSV bytes into normalized rows plus column/period metadata."""
    df = pd.read_csv(pd.io.common.BytesIO(content), dtype=str, keep_default_na=True)
    df.columns = [str(c).strip() for c in df.columns]
    columns = _detect_columns(df.columns)

    rows = []
    for _, record in df.iterrows():
        debit = credit = None
        if 'debit' in columns:
            debit = _clean_amount(record.get(columns['debit']))
        if 'credit' in columns:
            credit = _clean_amount(record.get(columns['credit']))
        if debit is None and credit is None and 'amount' in columns:
            amount = abs(_clean_amount(record.get(columns['amount'])) or 0)
            if amount:
                raw_type = str(record.get(columns.get('type', ''), '')).lower()
                if 'cr' in raw_type or 'credit' in raw_type or 'deposit' in raw_type or 'in' == raw_type:
                    credit = amount
                else:
                    debit = amount
        if debit is None and credit is None:
            continue
        date = _parse_date(record.get(columns.get('date')))
        description = str(record.get(columns.get('description'), '') or '').strip()[:255]
        balance = _clean_amount(record.get(columns['balance'])) if 'balance' in columns else None
        rows.append({
            'date': date,
            'description': description,
            'debit': debit,
            'credit': credit,
            'balance': balance,
        })

    dates = sorted(r['date'] for r in rows if r['date'])
    return {
        'rows': rows,
        'columns': {k: str(v) for k, v in columns.items()},
        'period_start': dates[0] if dates else None,
        'period_end': dates[-1] if dates else None,
        'row_count': len(rows),
    }


# --- Categorization ---------------------------------------------------------

def categorize(description, txn_type):
    """Map a transaction description to a category using CATEGORY_KEYWORDS."""
    text = str(description or '').lower()
    if txn_type == 'credit':
        for category, keywords in CATEGORY_KEYWORDS.items():
            if category in ('SALES/RECEIPTS', 'SALARY'):
                if any(k in text for k in keywords):
                    return category
        return 'OTHER'
    for category, keywords in CATEGORY_KEYWORDS.items():
        if category in ('SALES/RECEIPTS', 'SALARY'):
            continue
        if any(k in text for k in keywords):
            return category
    return 'OTHER'


# --- Integrity checks -------------------------------------------------------

BALANCE_TOLERANCE = 1.0


def compute_integrity(rows):
    """Return {'score': 0-100, 'flags': [str], 'period_start', 'period_end'} for rows."""
    flags = []
    score = 100.0

    dated = [r['date'] for r in rows if r['date']]
    period_start = min(dated, default=None)
    period_end = max(dated, default=None)

    # 1. Running-balance continuity.
    mismatches = 0
    prev_balance = None
    for row in rows:
        if row['balance'] is None:
            continue
        if prev_balance is not None:
            expected = prev_balance + (row['credit'] or 0) - (row['debit'] or 0)
            if abs(expected - row['balance']) > BALANCE_TOLERANCE:
                mismatches += 1
        prev_balance = row['balance']
    if prev_balance is None:
        flags.append('NO_BALANCE_COLUMN')
        score -= 20
    elif mismatches:
        flags.append('BALANCE_MISMATCH')
        score -= min(BALANCE_MISMATCH_CAP, mismatches * BALANCE_MISMATCH_PENALTY)

    # 2. Dates in order.
    if len(dated) >= 2 and dated != sorted(dated):
        flags.append('DATES_OUT_OF_ORDER')
        score -= DATE_ORDER_PENALTY

    # 3. Duplicate rows (same date, description and amount).
    seen = {}
    duplicates = 0
    for row in rows:
        key = hashlib.sha1('|'.join([
            str(row['date']), row['description'],
            str(row['debit']), str(row['credit']),
        ]).encode()).hexdigest()
        if key in seen:
            duplicates += 1
        seen[key] = True
    if duplicates:
        flags.append('DUPLICATE_ROWS')
        score -= min(DUPLICATE_CAP, duplicates * DUPLICATE_PENALTY)

    # 4. Statement period at least ~3 months.
    if period_start and period_end:
        span = (datetime.fromisoformat(period_end) - datetime.fromisoformat(period_start)).days
        if span < MIN_PERIOD_DAYS:
            flags.append('SHORT_PERIOD')
            score -= SHORT_PERIOD_PENALTY

    return {
        'score': int(max(0, min(100, round(score)))),
        'flags': flags,
        'period_start': period_start,
        'period_end': period_end,
    }
