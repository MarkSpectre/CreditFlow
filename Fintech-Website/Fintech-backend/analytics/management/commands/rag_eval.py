"""Measure retrieval hit@3 against tests/rag_eval.json. Run manually, never in tests."""
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from analytics.rag_service import retrieve


class Command(BaseCommand):
    help = 'Print hit@3 for the policy retrieval evaluation set.'

    def add_arguments(self, parser):
        parser.add_argument('--file', default=str(Path(settings.BASE_DIR) / 'tests' / 'rag_eval.json'))
        parser.add_argument('--audience', default='officer')
        parser.add_argument('--bank-code', default=None)

    def handle(self, *args, **options):
        cases = json.loads(Path(options['file']).read_text(encoding='utf-8'))
        bank = None
        if options['bank_code']:
            from authentication.models import Bank
            bank = Bank.objects.get(code__iexact=options['bank_code'])
        hits = 0
        for case in cases:
            chunks = retrieve(case['question'], options['audience'], top_k=3, bank=bank)
            clause_ids = [chunk['clause_id'] for chunk in chunks]
            hit = case['expected_clause'] in clause_ids
            hits += int(hit)
            self.stdout.write(f"{'HIT ' if hit else 'MISS'} {case['expected_clause']:<28} {clause_ids}")
        total = len(cases)
        self.stdout.write(self.style.SUCCESS(f'hit@3: {hits}/{total} = {hits / total:.2f}' if total else 'no cases'))
