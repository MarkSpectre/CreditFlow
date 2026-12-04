from unittest.mock import patch

from django.test import SimpleTestCase

from .rag_service import rag_answer


class RagAnswerTests(SimpleTestCase):
    def test_reason_codes_cover_retrieval_and_provider_paths(self):
        with patch('analytics.rag_service.retrieve', side_effect=RuntimeError):
            self.assertEqual(rag_answer('q', 'owner')['reason'], 'embedding_error')
        chunks = [{'clause_id': 'P-01', 'heading': 'Review', 'text': 'Review.', 'similarity': 0.8}]
        with self.assertLogs('analytics.rag_service', level='WARNING'):
            result = rag_answer('q', 'owner', retrieved_chunks=chunks, llm=lambda payload: (_ for _ in ()).throw(RuntimeError()))
        self.assertEqual(result['reason'], 'llm_error')
        valid = {
            'answer': 'Review the supplied information.',
            'citations': ['P-01'],
            'confidence': 'high',
            'used_application_context': False,
        }
        self.assertEqual(rag_answer('q', 'owner', retrieved_chunks=chunks, llm=lambda payload: valid)['reason'], 'ok')

    def test_kb_empty_reason_is_distinct(self):
        with patch('analytics.rag_service.PolicyChunk.objects.filter') as filtered:
            filtered.return_value.exists.return_value = False
            result = rag_answer('q', 'owner', retrieved_chunks=[])
        self.assertEqual(result['reason'], 'kb_empty')

    def test_rejects_citations_outside_retrieved_chunks_then_falls_back(self):
        chunks = [{'clause_id': 'P-01', 'heading': 'Review', 'text': 'Review the case.'}]
        invalid = {
            'answer': 'Answer',
            'citations': ['P-99'],
            'confidence': 'high',
            'used_application_context': False,
        }
        with patch('analytics.rag_service.retrieve', return_value=chunks):
            result = rag_answer('review?', 'officer', llm=lambda payload: invalid)
        self.assertEqual(result['reason'], 'validation_failed')
        self.assertIn('could not be validated', result['message'])
        self.assertEqual(result['citations'], [])

    def test_empty_retrieval_returns_no_policy_answer(self):
        with patch('analytics.rag_service.retrieve', return_value=[]):
            result = rag_answer('anything?', 'owner', llm=lambda payload: {})
        self.assertEqual(result['reason'], 'no_relevant_policy')
        self.assertEqual(result['answer'], 'I could not find this in the policy documents')
        self.assertFalse(result['used_application_context'])
