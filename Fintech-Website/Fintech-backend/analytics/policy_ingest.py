"""Parse uploaded policy files, chunk by heading and embed every chunk.

Used both by the background job for admin uploads and by the seed command.
"""
import re
from pathlib import Path

from django.conf import settings
from django.utils.text import slugify

from .models import PolicyChunk
from .rag_service import gemini_embedding

ALLOWED_EXTENSIONS = {'md', 'txt', 'pdf'}
MAX_FILE_BYTES = 5 * 1024 * 1024


def file_path(document):
    """Path of an uploaded file (seeded files keep their policy_docs path)."""
    if str(document.source).startswith('policy_docs/'):
        return Path(settings.BASE_DIR) / str(document.source)
    suffix = Path(str(document.source)).suffix.lower()
    return Path(settings.BASE_DIR) / 'policy_uploads' / f'{document.pk}{suffix}'


def extract_text(path):
    path = Path(path)
    if path.suffix.lower() == '.pdf':
        from pypdf import PdfReader
        return '\n'.join(page.extract_text() or '' for page in PdfReader(str(path)).pages)
    return path.read_text(encoding='utf-8', errors='replace')


def split_by_headings(text):
    """Return [(heading, body)] using Markdown headings, with paragraph fallback."""
    sections, heading, body = [], 'Policy', []

    def flush():
        content = '\n'.join(part for part in body if part).strip()
        if content:
            sections.append((heading, content))

    for line in text.splitlines():
        stripped = line.strip()
        match = re.match(r'^#{1,6}\s+(.+)$', stripped)
        if match and len(match.group(1)) <= 120:
            flush()
            heading, body = match.group(1).strip(), []
        else:
            body.append(stripped)
    flush()
    if not sections and text.strip():
        sections = [('Policy', text.strip())]
    return sections


def ingest_document(document, no_embed=False, embedder=None, text=None):
    """Idempotently replace a document's chunks; returns a small result dict."""
    sections = split_by_headings(text if text is not None else extract_text(file_path(document)))
    dimension = getattr(settings, 'GEMINI_EMBEDDING_DIMENSION', 1536)
    seen, clause_ids = set(), []
    for index, (heading, body) in enumerate(sections, 1):
        base = slugify(heading)[:36] or f'clause-{index:02d}'
        clause_id, suffix = base, 2
        while clause_id in seen:
            clause_id = f'{base}-{suffix}'
            suffix += 1
        seen.add(clause_id)
        clause_ids.append(clause_id)
        embedding = (
            embedder(body, 'document') if embedder else
            [0.0] * dimension if no_embed else gemini_embedding(body, 'document')
        )
        PolicyChunk.objects.update_or_create(
            document=document, clause_id=clause_id,
            defaults={
                'heading': heading[:255], 'text': body, 'audience': document.audience,
                'embedding': embedding, 'token_count': len(body.split()),
            },
        )
    document.chunks.exclude(clause_id__in=clause_ids).delete()
    return {'document_id': document.pk, 'title': document.title, 'chunks': len(sections)}
