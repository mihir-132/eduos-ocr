"""Local-only HTTP client, with bounded attempts and raw response retention."""
import json
import time
import urllib.request
import urllib.error
from .llm_config import LLMSettings, MODELS, attempt_options
from .generation_schema import schema, validate_question, strict_json

class LocalClient:
    def __init__(self, settings=None):
        self.settings=settings or LLMSettings()
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    def request(self,path,payload=None):
        if path not in ('/api/tags','/api/show','/api/generate','/api/version'): raise ValueError('Invalid endpoint')
        data=None if payload is None else json.dumps(payload,ensure_ascii=False,allow_nan=False).encode('utf-8')
        req=urllib.request.Request('http://127.0.0.1:11434'+path,data=data,headers={'Content-Type':'application/json'})
        with self.opener.open(req,timeout=self.settings.timeout) as response:
            raw=response.read(8_000_001)
        if len(raw)>8_000_000: raise ValueError('Response too large')
        result=strict_json(raw.decode('utf-8'))
        if not isinstance(result,dict) or result.get('error'): raise ValueError('Invalid API response')
        return result
    def identity(self,model):
        prefix,thinking=MODELS[model]
        rows=self.request('/api/tags')['models']
        matches=[r for r in rows if r.get('name')==model or r.get('model')==model]
        if len(matches)!=1: raise ValueError('Model missing or ambiguous')
        digest=matches[0]['digest'].removeprefix('sha256:')
        if len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest) or not digest.startswith(prefix): raise ValueError('Unexpected model digest')
        info=self.request('/api/show',{'model':model})
        caps=info.get('capabilities',[])
        if 'completion' not in caps or 'thinking' not in caps: raise ValueError('Unexpected model capabilities')
        return {'model':model,'digest':digest,'capabilities':caps,'think':thinking,'server_version':self.request('/api/version').get('version')}
    def generate(self,identity,prompt,kind):
        s=self.settings
        attempts=[]
        error_code=None
        feedback=''
        for i in range(s.attempts):
            payload={'model':identity['model'],'prompt':prompt+feedback,'stream':False,'think':identity['think'],'format':schema(kind),'keep_alive':s.keep_alive,'options':attempt_options(s,identity['model'],i,error_code)}
            start=time.monotonic(); raw=None
            error_code=None
            try:
                raw=self.request('/api/generate',payload)
                if raw.get('model')!=identity['model']:
                    error_code='identity_mismatch'; raise ValueError('Model mismatch')
                if raw.get('done_reason')=='length':
                    error_code='truncated'; raise ValueError('Output token limit reached')
                if raw.get('done') is not True or raw.get('done_reason')!='stop':
                    error_code='incomplete'; raise ValueError('Incomplete generation')
                question=validate_question(raw['response'],kind)
                attempts.append({'elapsed_seconds':time.monotonic()-start,'raw':raw,'error':None,'error_code':None,'request':payload})
                return {'technical_status':'passed','question':question,'attempts':attempts}
            except (OSError,ValueError,KeyError,TypeError) as exc:
                if error_code is None:
                    error_code={'Expected one blank':'blank_format','Duplicate options':'duplicate_options','Answer not in options':'answer_mismatch'}.get(str(exc),'transport' if isinstance(exc,OSError) else 'invalid_response')
                attempts.append({'elapsed_seconds':time.monotonic()-start,'raw':raw,'error':str(exc),'error_code':error_code,'request':payload})
                feedback='\nRetry correction: '+{'truncated':'Finish promptly. Avoid repeated reasoning or explanation; return compact complete JSON.','blank_format':'Use exactly one standalone ____ placeholder in the question, not a question asking for the missing word.','duplicate_options':'Make all four options distinct and ensure only one is correct.','answer_mismatch':'Copy the correct option exactly into answer.'}.get(error_code,'Return one complete valid JSON object with the required fields.')
                if error_code=='identity_mismatch' or isinstance(exc,urllib.error.HTTPError) and 400<=exc.code<500 and exc.code not in (408,429): break
        return {'technical_status':'failed','question':None,'attempts':attempts}
    def unload(self,model):
        return self.request('/api/generate',{'model':model,'keep_alive':0})

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
