"""Structural checks only; never grants educational approval."""
import json
import re
import unicodedata

TYPES = ('mcq','fill_blank','true_false','short_answer','long_answer','numerical','application')
LANGUAGES = {'eng':'English','guj':'Gujarati','hin':'Hindi'}

def schema(kind):
    if kind not in TYPES: raise ValueError('Unknown question type')
    props = {k:{'type':'string','minLength':1} for k in ('question','answer','explanation')}
    props['options'] = {'type':'array','items':{'type':'string','minLength':1},'minItems':4 if kind=='mcq' else 0,'maxItems':4 if kind=='mcq' else 0}
    if kind=='fill_blank': props['question']['pattern']=r'^[^_]*____[^_]*$'
    if kind=='mcq': props['options']['uniqueItems']=True
    if kind=='true_false': props['answer']['enum']=['true','false']
    return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}

def strict_json(text):
    def pairs(items):
        out={}
        for k,v in items:
            if k in out: raise ValueError('Duplicate JSON key')
            out[k]=v
        return out
    def invalid(value): raise ValueError('Nonfinite JSON number')
    return json.loads(text,object_pairs_hook=pairs,parse_constant=invalid)

def validate_question(text, kind):
    expected=schema(kind)
    q=strict_json(text)
    if not isinstance(q,dict) or set(q)!=set(expected['required']): raise ValueError('Unexpected fields')
    for k in ('question','answer','explanation'):
        if not isinstance(q[k],str) or not q[k].strip(): raise ValueError('Empty or invalid '+k)
    options=q['options']
    if not isinstance(options,list) or len(options)!=(4 if kind=='mcq' else 0): raise ValueError('Invalid options count')
    if any(not isinstance(o,str) or not o.strip() for o in options): raise ValueError('Invalid option')
    norm=lambda s:unicodedata.normalize('NFKC',s).strip().casefold()
    if len({norm(o) for o in options})!=len(options): raise ValueError('Duplicate options')
    if kind=='mcq' and q['answer'] not in options: raise ValueError('Answer not in options')
    if kind=='true_false' and q['answer'] not in ('true','false'): raise ValueError('Invalid truth value')
    if kind=='fill_blank' and re.findall(r'_+',q['question'])!=['____']: raise ValueError('Expected one blank')
    return q
