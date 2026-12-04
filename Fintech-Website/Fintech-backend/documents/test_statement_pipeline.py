from unittest.mock import patch
from pathlib import Path

from django.contrib.auth.models import User
from django.test import TestCase

from analytics.models import BusinessProfile, Transaction
from analytics.statement_parser import compute_integrity, parse_statement
from authentication.models import Profile

from .models import Document
from .pipeline import process_document

SAMPLE = Path(__file__).resolve().parent.parent / 'sample_data' / 'statement_sample.csv'


class StatementPipelineTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='doc@example.com', email='doc@example.com')
        Profile.objects.create(user=self.owner, role='BUSINESS_OWNER')
        BusinessProfile.objects.create(user=self.owner)
        self.content = SAMPLE.read_bytes()
        self.document = Document.objects.create(
            owner=self.owner, type='BANK_STATEMENT',
            storage_path=f'{self.owner.id}/sample.csv', original_name='statement_sample.csv',
        )

    def _process(self, content):
        with patch('documents.pipeline.storage.download', return_value=content):
            return process_document(self.document.pk)

    def test_sample_verifies_and_is_idempotent(self):
        result = self._process(self.content)
        self.assertGreaterEqual(result['score'], 80)
        self.assertTrue(result['verified'])
        self.document.refresh_from_db()
        self.assertEqual(self.document.status, 'PARSED')
        rows = Transaction.objects.filter(user=self.owner, source='STATEMENT_PARSED')
        self.assertTrue(rows.exists())
        self.assertTrue(all(t.is_verified for t in rows))
        first_count = rows.count()
        self._process(self.content)  # re-run must not duplicate
        self.assertEqual(Transaction.objects.filter(
            user=self.owner, source='STATEMENT_PARSED').count(), first_count)

    def test_tampered_statement_flagged_and_not_verified(self):
        lines = self.content.decode().splitlines()
        parts = lines[1].split(',')
        parts[-1] = f'{float(parts[-1]) + 500:.2f}'  # edit one running balance
        lines[1] = ','.join(parts)
        tampered = '\n'.join(lines).encode()
        integrity = compute_integrity(parse_statement(tampered)['rows'])
        self.assertLess(integrity['score'], 80)
        self.assertIn('BALANCE_MISMATCH', integrity['flags'])
        result = self._process(tampered)
        self.assertFalse(result['verified'])
        self.document.refresh_from_db()
        self.assertEqual(self.document.status, 'NEEDS_REVIEW')
        rows = Transaction.objects.filter(user=self.owner, source='STATEMENT_PARSED')
        self.assertTrue(all(not t.is_verified for t in rows))
