import json
import logging
from typing import Callable

from django.conf import settings
from pgvector.django import CosineDistance

from .ai_gateway import embed_texts, generate_json
from .models import PolicyChunk

logger = logging.getLogger(__name__)

EmbeddingFunction = Callable[[str, str], list[float]]
REASON_MESSAGES = {
    'ok': 'Answer grounded in the available policy guidance.',
    'kb_empty': 'The policy knowledge base is not loaded for this audience yet.',
    'no_relevant_policy': 'No relevant policy guidance was found for this question.',
    'embedding_error': 'We could not prepare this question for policy search. Please try again.',
    'llm_error': 'The policy answer service is temporarily unavailable. Please try again.',
    'validation_failed': 'The policy answer could not be validated. Please try again.',
}


def _embedding_text(text, task):
    if task == 'query':
        return f'task: question answering | query: {text}'
    return f'title: policy clause | text: {text}'


def gemini_embedding(text, task='query'):
    return embed_texts([_embedding_text(text, task)], task)[0]


def retrieve(query, audience, top_k=4, min_similarity=None, embedder=None):
    if audience not in {'officer', 'owner'}:
        raise ValueError('Unsupported policy audience.')
    embedder = embedder or gemini_embedding
    embedding = embedder(query, 'query')
    threshold = (
        getattr(settings, 'RAG_MIN_SIMILARITY', 0.35)
        if min_similarity is None else min_similarity
    )
    chunks = (
        PolicyChunk.objects
        .filter(audience__in=[audience, 'both'])
        .annotate(distance=CosineDistance('embedding', embedding))
        .filter(distance__lte=1 - threshold)
        .order_by('distance')[:top_k]
    )
    return [
        {
            'clause_id': chunk.clause_id,
            'heading': chunk.heading,
            'text': chunk.text,
            'similarity': round(1 - float(chunk.distance), 6),
        }
        for chunk in chunks
    ]


def _validate_answer(value, clause_ids):
    if not isinstance(value, dict) or set(value) != {
        'answer', 'citations', 'confidence', 'used_application_context'
    }:
        raise ValueError('Invalid policy answer schema.')
    if not isinstance(value['answer'], str) or not isinstance(value['citations'], list):
        raise ValueError('Invalid policy answer types.')
    if value['confidence'] not in {'high', 'medium', 'low'}:
        raise ValueError('Invalid policy answer confidence.')
    if not isinstance(value['used_application_context'], bool):
        raise ValueError('Invalid application context flag.')
    if any(citation not in clause_ids for citation in value['citations']):
        raise ValueError('Policy answer cited an unavailable clause.')
    return value


def _result(answer, reason, chunks, used_application_context):
    result = {
        'answer': answer,
        'citations': [],
        'confidence': 'low',
        'used_application_context': used_application_context,
        'reason': reason,
        'message': REASON_MESSAGES[reason],
    }
    if getattr(settings, 'DEBUG', False):
        result['top_similarity_scores'] = [
            chunk.get('similarity') for chunk in chunks[:4] if chunk.get('similarity') is not None
        ]
    return result


def _fallback_answer(chunks, used_application_context, reason='llm_error'):
    return {
        **_result(
            REASON_MESSAGES[reason],
            reason,
            chunks,
            used_application_context,
        ),
    }


def rag_answer(question, audience, application_context=None, embedder=None, llm=None,
               retrieved_chunks=None):
    used_context = bool(application_context)
    if retrieved_chunks is not None:
        chunks = retrieved_chunks
    else:
        try:
            chunks = retrieve(question, audience, embedder=embedder)
        except Exception as exc:
            logger.warning('Policy retrieval failed: %s', type(exc).__name__)
            return _fallback_answer([], used_context, 'embedding_error')
    if not chunks:
        try:
            has_audience_chunks = PolicyChunk.objects.filter(audience__in=[audience, 'both']).exists()
        except Exception:
            has_audience_chunks = True
        reason = 'no_relevant_policy' if has_audience_chunks else 'kb_empty'
        return _fallback_answer([], used_context, reason)
    clause_ids = {chunk['clause_id'] for chunk in chunks}
    payload = {
        'question': question,
        'policy_chunks': chunks,
        'application_context': application_context if used_context else None,
        'audience': audience,
    }
    validation_failed = False
    for attempt in range(2):
        try:
            response = llm(payload) if llm else _gemini_answer(payload)
            validated = _validate_answer(response, clause_ids)
            validated.update({
                'reason': 'ok',
                'message': REASON_MESSAGES['ok'],
            })
            if getattr(settings, 'DEBUG', False):
                validated['top_similarity_scores'] = [
                    chunk.get('similarity') for chunk in chunks[:4] if chunk.get('similarity') is not None
                ]
            return validated
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            validation_failed = True
            logger.warning('Policy answer validation attempt %s failed: %s', attempt + 1, type(exc).__name__)
        except RuntimeError as exc:
            logger.warning('Policy answer attempt %s failed: %s', attempt + 1, type(exc).__name__)
    return _fallback_answer(
        chunks,
        used_context,
        'validation_failed' if validation_failed else 'llm_error',
    )


def _gemini_answer(payload):
    return generate_json(
        {
            'instruction': 'Answer only from policy_chunks, cite only their clause_id values, and do not make a credit decision.',
            **payload,
        },
        {'answer': 'string', 'citations': ['clause_id'], 'confidence': 'high|medium|low',
         'used_application_context': 'boolean'},
    )
