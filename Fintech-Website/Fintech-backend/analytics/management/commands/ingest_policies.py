import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from analytics.models import PolicyChunk, PolicyDocument
from analytics.rag_service import gemini_embedding


class Command(BaseCommand):
    help = 'Ingest clause-based policy documents and upsert their embeddings.'

    def add_arguments(self, parser):
        parser.add_argument('--path', default=None)
        parser.add_argument('--no-embed', action='store_true')
        parser.add_argument('--reembed', action='store_true')

    def handle(self, *args, **options):
        path = Path(options['path']) if options['path'] else (
            Path(settings.BASE_DIR) / 'policies' / 'synthetic_credit_policy.json'
        )
        data = json.loads(path.read_text(encoding='utf-8'))
        dimension = getattr(settings, 'GEMINI_EMBEDDING_DIMENSION', 1536)
        for document_data in data['documents']:
            document, _ = PolicyDocument.objects.update_or_create(
                bank=None,
                title=data['title'],
                source=data['source'],
                version=data['version'],
                defaults={'audience': 'BOTH', 'status': 'ACTIVE'},
            )
            for clause_id, heading, text in document_data['clauses']:
                chunk, created = PolicyChunk.objects.get_or_create(
                    document=document,
                    clause_id=clause_id,
                    defaults={
                        'heading': heading,
                        'text': text,
                        'embedding': [0.0] * dimension,
                        'token_count': len(text.split()),
                    },
                )
                changed = chunk.heading != heading or chunk.text != text
                chunk.heading = heading
                chunk.text = text
                chunk.audience = {'officer': 'UNDERWRITER', 'owner': 'OWNER'}.get(
                    document_data['audience'], document_data['audience'].upper()
                )
                chunk.token_count = len(text.split())
                if options['reembed'] or created or chunk.embedding is None:
                    chunk.embedding = (
                        [0.0] * dimension
                        if options['no_embed'] else gemini_embedding(text, 'document')
                    )
                if created or changed or options['reembed']:
                    chunk.save()
        self.stdout.write(self.style.SUCCESS('Policy clauses ingested idempotently.'))
