"""Seed platform-wide and bank-specific policy knowledge base documents."""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from analytics.models import PolicyDocument
from analytics.policy_ingest import ingest_document

FILES = {
    'owner_faq.md': 'OWNER',
    'document_checklist.md': 'BOTH',
    'internal_credit_policy.md': 'UNDERWRITER',
}
LIMITS = (2000000, 3500000)  # intentionally different for the two demo banks


class Command(BaseCommand):
    help = 'Seed policy documents (use --no-embed to seed zero vectors offline).'

    def add_arguments(self, parser):
        parser.add_argument('--no-embed', action='store_true')
        parser.add_argument('--bank-code', default=None,
                            help='Seed the bank-specific sample for this bank code only.')

    def handle(self, *args, **options):
        base = Path(settings.BASE_DIR) / 'policy_docs'
        seeded = []
        for filename, audience in FILES.items():
            document, _ = PolicyDocument.objects.update_or_create(
                bank=None, title=Path(filename).stem.replace('_', ' ').title(),
                source=f'policy_docs/{filename}', version='1.0',
                defaults={'audience': audience, 'status': 'ACTIVE'},
            )
            seeded.append(ingest_document(document, no_embed=options['no_embed']))

        from authentication.models import Bank
        banks = (
            [Bank.objects.get(code__iexact=options['bank_code'])]
            if options['bank_code'] else
            list(Bank.objects.filter(is_active=True).order_by('id')[:2])
        )
        template = (base / 'bank_specific_sample.md').read_text(encoding='utf-8')
        for index, bank in enumerate(banks):
            # Distinct clause ids per bank keep citations unambiguous in eval and UI.
            text = template.format(
                BANK_NAME=bank.name, BANK_CODE=bank.code,
                LIMIT=f'{LIMITS[min(index, len(LIMITS) - 1)]:,}',
            ).replace('# bank-', f'# {bank.code.lower()}-')
            document, _ = PolicyDocument.objects.update_or_create(
                bank=bank, title=f'{bank.name} internal limits',
                source='policy_docs/bank_specific_sample.md', version='1.0',
                defaults={'audience': 'UNDERWRITER', 'status': 'ACTIVE'},
            )
            seeded.append(ingest_document(document, no_embed=options['no_embed'], text=text))

        for result in seeded:
            self.stdout.write(f"{result['title']}: {result['chunks']} clauses")
        self.stdout.write(self.style.SUCCESS(f'Seeded {len(seeded)} policy documents.'))
