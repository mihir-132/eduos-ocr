"""Bounded streaming candidate client, separate from legacy LocalClient."""
import json, subprocess, sys, tempfile, time
from pathlib import Path
from .llm_client import LocalClient
from .llm_config import LLMSettings
from .generation_v12 import build_prompt, wire_schema, normalize
from .generation_schema import strict_json

class CandidateClient(LocalClient):
    policy_version='1.2'
    prompt_version='1.2'
    build_prompt=staticmethod(build_prompt)
    def __init__(self):
        super().__init__(LLMSettings(timeout=75,attempts=2,temperature=0.1,keep_alive='2m'))
    def generate(self,identity,prompt,kind):
        if identity['model']!='qwen3:1.7b' or identity['think'] is not False: raise ValueError('V1.2 supports only verified 1.7B')
        attempts=[]; feedback=''
        for i in range(self.settings.attempts):
            payload={'model':identity['model'],'prompt':prompt+feedback,'stream':True,'think':False,'format':wire_schema(kind) if i==0 else 'json','keep_alive':self.settings.keep_alive,'options':{'num_ctx':4096,'num_predict':1024,'temperature':0.1,'seed':42+i,'repeat_penalty':1.05}}
            start=time.monotonic(); raw={}; error=None; code=None; question=None
            try:
                with tempfile.TemporaryDirectory() as d:
                    req=Path(d)/'request.json'; res=Path(d)/'response.json'; req.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
                    try: subprocess.run([sys.executable,'-m','eduos_ocr.stream_v12',str(req),str(res)],timeout=self.settings.timeout,check=True)
                    except (subprocess.TimeoutExpired,subprocess.CalledProcessError,OSError) as exc:
                        code='transport'; error=str(exc)
                    if res.exists(): raw=strict_json(res.read_text(encoding='utf-8'))
                if code: raise ValueError(error)
                if raw.get('error'):
                    code='repetition' if 'repetitive suffix' in raw['error'] else 'transport'; raise ValueError(raw['error'])
                f=raw.get('final') or {}
                if f.get('done_reason')=='length': code='truncated'; raise ValueError('Token limit')
                if f.get('done') is not True or f.get('done_reason')!='stop' or f.get('model')!=identity['model']: code='transport'; raise ValueError('Incomplete or mismatched stream')
                question=normalize(raw['response'],kind)
            except (ValueError,TypeError,KeyError,OSError) as exc:
                error=str(exc); code=code or 'invalid_response'
            attempts.append({'elapsed_seconds':time.monotonic()-start,'raw':raw,'error':error,'error_code':code,'request':payload})
            if error is None: return {'technical_status':'passed','question':question,'attempts':attempts,'quality_flags':['educational_review_required','language_review_required','question_type_review_required']}
            if code=='transport': break
            feedback='\nCorrection: '+('Return compact complete JSON without repetition.' if code in ('truncated','repetition') else 'Use exactly the requested fields and valid meaningful values. '+error)
        return {'technical_status':'failed','question':None,'attempts':attempts}
