"""Common candidate envelope, never an approval mechanism."""
import json
from copy import deepcopy
from .generation_schema import validate_question, LANGUAGES
from .model_benchmark import digest
from .unified_source import validate_source


def candidate(source, question, kind, difficulty, marks, engine, version, history):
    validate_source(source)
    if source['language'] not in LANGUAGES or difficulty not in ('easy','medium','hard') or type(marks) is not int or marks<1:
        raise ValueError('Invalid request metadata')
    if engine not in ('deterministic','llm') or not isinstance(version,str) or not version.strip() or not isinstance(history,list):
        raise ValueError('Invalid generation metadata')
    if source['source_kind']=='benchmark' and any(source['case'][k]!=v for k,v in [('question_type',kind),('difficulty',difficulty),('marks',marks)]):
        raise ValueError('Benchmark request mismatch')
    q=validate_question(json.dumps(question,ensure_ascii=False),kind)
    body={'schema_version':'1.0','source':source,'question_type':kind,'difficulty':difficulty,'marks':marks,'language':source['language'],'question':q,'engine':engine,'engine_version':version,'history':history,'review_status':'pending','scientific_correctness_verified':False,'bank_eligible':False}
    return {'candidate_id':digest(body),**deepcopy(body)}
