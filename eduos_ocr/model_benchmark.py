"""Sequential, resumable technical benchmark. Educational review is separate."""
import hashlib
import json
import os
from pathlib import Path
from dataclasses import asdict
from .generation_schema import TYPES, LANGUAGES, strict_json
from .generation_prompts import build_prompt, PROMPT_VERSION
from .llm_config import MODELS, GENERATION_POLICY_VERSION

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()).hexdigest()

def validate_cases(cases):
    if not isinstance(cases,list) or not cases: raise ValueError('Expected nonempty case list')
    ids=set()
    for c in cases:
        for k in ('case_id','source_text','language','question_type','difficulty','reviewer','source_reference','review_status'):
            if not isinstance(c.get(k),str) or not c[k].strip(): raise ValueError('Missing '+k)
        if c['case_id'] in ids: raise ValueError('Duplicate case ID')
        ids.add(c['case_id'])
        if c['language'] not in LANGUAGES or c['question_type'] not in TYPES or c['difficulty'] not in ('easy','medium','hard'): raise ValueError('Invalid case metadata')
        if type(c.get('marks')) is not int or c['marks']<=0: raise ValueError('Invalid marks')
        if c['review_status']!='reviewed' or c.get('source_text_sha256')!=hashlib.sha256(c['source_text'].encode()).hexdigest(): raise ValueError('Source review or hash missing')
    return cases

def atomic_json(path,value):
    tmp=path.with_suffix('.tmp')
    with tmp.open('w',encoding='utf-8',newline='\n') as f:
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False); f.write('\n'); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)

def run_benchmark(client,cases,output,models=tuple(MODELS)):
    validate_cases(cases)
    if not models or len(set(models))!=len(models): raise ValueError('Invalid model selection')
    output=Path(output); output.mkdir(parents=True,exist_ok=True)
    lock=output/'run.lock'
    with lock.open('x') as f: f.write(str(os.getpid()))
    try:
        identities=[client.identity(m) for m in models]
        plan={'cases':cases,'models':identities,'settings':asdict(client.settings),'generation_policy_version':getattr(client,'policy_version',GENERATION_POLICY_VERSION),'prompt_version':getattr(client,'prompt_version',PROMPT_VERSION),'prompts':[getattr(client,'build_prompt',build_prompt)(c) for c in cases]}
        plan_hash=digest(plan); path=output/'benchmark.json'
        if path.exists():
            state=strict_json(path.read_text(encoding='utf-8'))
            if state['plan_sha256']!=plan_hash or digest(state['plan'])!=plan_hash: raise ValueError('Resume plan mismatch')
        else:
            state={'plan':plan,'plan_sha256':plan_hash,'results':{}}
            atomic_json(path,state)
        for identity in identities:
            model=identity['model']
            try:
                for case,prompt in zip(cases,plan['prompts']):
                    key=digest([model,case['case_id']])
                    if key in state['results']: continue
                    if client.identity(model)!=identity: raise ValueError('Model identity changed')
                    result=client.generate(identity,prompt,case['question_type'])
                    state['results'][key]={'case_id':case['case_id'],'model':model,'model_digest':identity['digest'],'source':case,'prompt_sha256':digest(prompt),'review_status':'pending','scientific_correctness_verified':False,**result}
                    atomic_json(path,state)
                    print(model,case['case_id'],result['technical_status'],flush=True)
            finally:
                client.unload(model)
        rows=list(state['results'].values())
        summary={m:{'requests':sum(r['model']==m for r in rows),'technical_passes':sum(r['model']==m and r['technical_status']=='passed' for r in rows),'scientifically_approved':0} for m in models}
        for m in models:
            selected=[r for r in rows if r['model']==m]
            attempts=[a for r in selected for a in r['attempts']]
            counts={}
            for a in attempts:
                if a.get('error_code'): counts[a['error_code']]=counts.get(a['error_code'],0)+1
            summary[m].update(attempts=len(attempts), first_attempt_passes=sum(r['technical_status']=='passed' and len(r['attempts'])==1 for r in selected), elapsed_seconds=sum(a['elapsed_seconds'] for a in attempts), failure_attempts=counts)
        atomic_json(output/'summary.json',summary)
        return summary
    finally:
        lock.unlink()
