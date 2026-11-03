import os
import sys

import django

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
django.setup()

from analytics.rag_service import rag_answer, retrieve  # noqa: E402


CASES = [
    ('officer', 'Does high debt to income trigger review?', 'P-01'),
    ('officer', 'What business vintage is normally required?', 'P-02'),
    ('officer', 'What utilization level is a review signal?', 'P-03'),
    ('officer', 'Which documents should be verified?', 'P-05'),
    ('officer', 'When is a second approval required?', 'P-10'),
    ('officer', 'What should be recorded in the audit trail?', 'P-12'),
    ('owner', 'What affects eligibility?', 'P-13'),
    ('owner', 'How does the score work?', 'P-14'),
    ('owner', 'How can I improve utilization?', 'P-15'),
    ('owner', 'Which documents may I need?', 'P-16'),
    ('owner', 'What is prepayment?', 'P-18'),
    ('owner', 'What does manual review mean?', 'P-21'),
]

print('| Audience | Question | Expected | Top-4 hit | Grounded |')
print('|---|---|---|---:|---:|')
hits = grounded = 0
for audience, question, expected in CASES:
    chunks = retrieve(question, audience, top_k=4)
    ids = {chunk['clause_id'] for chunk in chunks}
    answer = rag_answer(question, audience, retrieved_chunks=chunks)
    hit = expected in ids
    is_grounded = all(citation in ids for citation in answer['citations'])
    hits += hit
    grounded += is_grounded
    print(f'| {audience} | {question} | {expected} | {"yes" if hit else "no"} | {"yes" if is_grounded else "no"} |')
print(f'\nRetrieval hit rate: {hits}/{len(CASES)} ({hits / len(CASES):.1%})')
print(f'Grounded-answer rate: {grounded}/{len(CASES)} ({grounded / len(CASES):.1%})')
