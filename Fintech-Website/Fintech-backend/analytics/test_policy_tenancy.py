from unittest.mock import Mock
from django.test import TestCase
from authentication.models import Bank
from .models import PolicyChunk, PolicyDocument
from .rag_service import NO_RESULT_ANSWER, rag_answer, retrieve
V = [1.0] + [0.0] * 1535
class PolicyTenancyTests(TestCase):
    def setUp(self):
        self.a = Bank.objects.create(name='Bank A', code='A')
        self.b = Bank.objects.create(name='Bank B', code='B')
        doc = PolicyDocument.objects.create(title='A', source='a.md', bank=self.a,
                                            audience='UNDERWRITER', version='1')
        PolicyChunk.objects.create(document=doc, clause_id='A-1', heading='A', text='Bank A',
                                   audience='UNDERWRITER', embedding=V)
    def test_bank_a_policy_never_retrieved_for_bank_b(self):
        doc = PolicyDocument.objects.create(title='P', source='p.md', audience='BOTH', version='1')
        PolicyChunk.objects.create(document=doc, clause_id='P-1', heading='P', text='Platform',
                                   audience='BOTH', embedding=V)
        embed = lambda text, task: V
        b = [c['clause_id'] for c in retrieve('limits', 'officer', bank=self.b, embedder=embed)]
        a = [c['clause_id'] for c in retrieve('limits', 'officer', bank=self.a, embedder=embed)]
        self.assertEqual(b, ['P-1'])
        self.assertIn('A-1', a)
    def test_below_threshold_returns_fixed_answer_without_llm(self):
        llm = Mock(side_effect=AssertionError('LLM called'))
        answer = rag_answer('unrelated', 'officer', bank=self.b,
                            embedder=lambda t, k: [0.0, 1.0] + [0.0] * 1534, llm=llm)
        self.assertEqual(answer['answer'], NO_RESULT_ANSWER)
        llm.assert_not_called()
