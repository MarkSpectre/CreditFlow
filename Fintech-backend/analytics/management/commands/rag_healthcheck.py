import os

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

from analytics.models import PolicyChunk, PolicyDocument
from analytics.rag_service import gemini_embedding, retrieve
from analytics.ai_gateway import generate_text, list_models as gateway_list_models


class Command(BaseCommand):
    help = 'Check pgvector, policy ingestion, Gemini models, embeddings, generation, and retrieval.'

    def _check(self, label, callback):
        try:
            value = callback()
            self.stdout.write(self.style.SUCCESS(f'PASS {label}: {value}'))
            return True
        except Exception as exc:
            self.stdout.write(self.style.ERROR(f'FAIL {label}: {type(exc).__name__}'))
            return False

    def handle(self, *args, **options):
        passed = True
        with connection.cursor() as cursor:
            cursor.execute("select 1 from pg_extension where extname = 'vector'")
            passed &= self._check('pgvector extension', lambda: bool(cursor.fetchone()))
        counts = {
            audience: PolicyChunk.objects.filter(audience=audience).count()
            for audience in ('officer', 'owner', 'both')
        }
        self.stdout.write(f'PolicyDocument rows: {PolicyDocument.objects.count()}')
        self.stdout.write(f'PolicyChunk rows by audience: {counts}')
        self.stdout.write(f'NULL embeddings: {PolicyChunk.objects.filter(embedding__isnull=True).count()}')
        passed &= self._check('GEMINI_API_KEY present', lambda: bool(os.getenv('GEMINI_API_KEY')))

        def list_models():
            names = {item['name'].removeprefix('models/') for item in gateway_list_models()}
            for model in (settings.GEMINI_EMBEDDING_MODEL, settings.GEMINI_GENERATION_MODEL):
                if model not in names:
                    raise ValueError(f'configured model unavailable: {model}')
            return ', '.join(sorted(names & {settings.GEMINI_EMBEDDING_MODEL, settings.GEMINI_MODEL}))

        passed &= self._check('configured Gemini models listed', list_models)
        passed &= self._check(
            'live embedding dimension',
            lambda: len(gemini_embedding('healthcheck policy query', 'query')),
        )

        def generation():
            return generate_text('Reply with the single word PASS.')[:20]

        passed &= self._check('live Gemini generation', generation)
        samples = {
            'officer': ['debt to income review', 'business vintage', 'documents verify'],
            'owner': ['improve my score', 'documents do I need', 'manual review or rejected'],
        }
        for audience, queries in samples.items():
            for query in queries:
                try:
                    results = retrieve(query, audience, top_k=4)
                    formatted = ', '.join(
                        f"{item['clause_id']} ({item['similarity']:.3f})" for item in results
                    )
                    self.stdout.write(f'{audience} "{query}": {formatted}')
                except Exception as exc:
                    passed = False
                    self.stdout.write(self.style.ERROR(
                        f'FAIL retrieval {audience} "{query}": {type(exc).__name__}'
                    ))
        if not passed:
            raise SystemExit(1)
