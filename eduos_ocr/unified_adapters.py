"""Adapters preserve the legacy result and never convert failure to success."""
from .unified_question import candidate


def from_llm(source, result, kind, difficulty, marks, version='1.2'):
    if result['technical_status']!='passed' or result['question'] is None:
        raise ValueError('No technically successful candidate')
    return candidate(source,result['question'],kind,difficulty,marks,'llm',version,result['attempts'])


def from_rules(source, question, kind, difficulty, marks, rule_id):
    return candidate(source,question,kind,difficulty,marks,'deterministic',rule_id,[])
