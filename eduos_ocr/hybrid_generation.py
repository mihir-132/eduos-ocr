"""Sequential candidate router. No approval or automatic numerical fallback."""
from .unified_source import validate_source
from .unified_adapters import from_llm
from .deterministic_generation import generate, UnsupportedRule
from .generation_schema import TYPES, LANGUAGES
from .generation_v12 import build_prompt

MODEL = 'qwen3:1.7b'
DIGEST = '8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7'

class Router:
    def __init__(self, client):
        self.client = client
        self.identity = None
        self.paused = False

    def route(self, source, kind, difficulty, marks, *, conceptual_application=False):
        validate_source(source)
        if kind not in TYPES or source['language'] not in LANGUAGES or difficulty not in ('easy','medium','hard') or type(marks) is not int or marks < 1:
            raise ValueError('Invalid request metadata')
        if source['source_kind']=='benchmark' and any(source['case'][k]!=v for k,v in [('question_type',kind),('difficulty',difficulty),('marks',marks)]):
            raise ValueError('Benchmark request mismatch')
        history=[]
        def row(status, **extra):
            return dict(status=status, routing=history, **extra)
        if kind in ('fill_blank','true_false','numerical','application'):
            try:
                record=generate(source,kind,difficulty,marks)
            except UnsupportedRule as exc:
                history.append(dict(engine='deterministic',status='unsupported',reason=str(exc)))
                if kind=='numerical' or (kind=='application' and conceptual_application is not True):
                    return row('unsupported')
            else:
                history.append(dict(engine='deterministic',status='candidate'))
                return row('candidate',record=record)
        if self.paused:
            return row('paused',reason='Previous LLM failure requires operator review')
        # Limit input conservatively; this is not a tokenizer-based context check.
        if len(source['text'])>2000:
            return row('unsupported',reason='Source exceeds provisional input limit')
        case=dict(source_text=source['text'],language=source['language'],question_type=kind,difficulty=difficulty,marks=marks)
        prompt=build_prompt(case)
        try:
            identity=self.client.identity(MODEL)
            if identity['model']!=MODEL or identity['digest']!=DIGEST or identity['think'] is not False or (self.identity is not None and self.identity!=identity):
                raise ValueError('Unexpected or changed model identity')
            self.identity=identity
            result=self.client.generate(identity,prompt,kind)
            attempts=result['attempts']
            if not isinstance(attempts,list) or not attempts:
                raise ValueError('Missing attempt history')
            transport=any(a.get('error_code')=='transport' for a in attempts)
            if transport:
                self.paused=True
            history.append(dict(engine='llm',status=result['technical_status'],identity=identity))
            if transport or result['technical_status']!='passed':
                return row('failed',result=result)
            record=from_llm(source,result,kind,difficulty,marks)
            return row('candidate',record=record,result=result)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            self.paused=True
            history.append(dict(engine='llm',status='error',reason=str(exc)))
            return row('failed')
