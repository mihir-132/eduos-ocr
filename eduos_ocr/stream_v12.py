"""Isolated, standard-library-only Ollama experiment."""
import argparse, hashlib, json, subprocess, sys, time, urllib.request, urllib.error, os
from pathlib import Path
from datetime import datetime, timezone
MODELS={'qwen3:1.7b':('8f68893c685c',False,1024),'qwen3:4b':('359d7dd4bcda',True,2048)}
CASES=['CTRL-001','CTRL-011','CTRL-022']
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
OPENER=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def api(path,data=None,timeout=15):
    return OPENER.open(urllib.request.Request('http://127.0.0.1:11434/api/'+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json'}),timeout=timeout)
def get(path,data=None):
    with api(path,data) as r: return json.loads(r.read(8_000_001))
def save(path,obj):
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8'); os.replace(tmp,path)
from .generation_v12 import repetitive
def worker(payload_path,result_path):
    p=json.loads(Path(payload_path).read_text(encoding='utf-8')); start=time.monotonic(); out={'response':'','thinking':'','chunks':0,'final':None,'error':None,'first_chunk_seconds':None}
    try:
        with api('generate',p,timeout=45) as r:
            for line in r:
                if len(line)>1_000_000: raise ValueError('oversized chunk')
                x=json.loads(line); out['chunks']+=1
                if out['first_chunk_seconds'] is None: out['first_chunk_seconds']=time.monotonic()-start
                if x.get('error'): raise ValueError(x['error'])
                if x.get('model')!=p['model']: raise ValueError('model mismatch')
                for k in ('response','thinking'): out[k]+=x.get(k,'')
                if sum(len(out[k]) for k in ('response','thinking'))>200000: raise ValueError('output size limit')
                if x.get('done') is True: out['final']=x; break
                if out['chunks']%32==0:
                    save(Path(result_path),out); print(f"  chunks={out['chunks']} answer_chars={len(out['response'])} thinking_chars={len(out['thinking'])}",flush=True)
                    if repetitive(out['response']) or repetitive(out['thinking']): raise ValueError('repetitive suffix')
    except Exception as e: out['error']=f'{type(e).__name__}: {e}'
    out['elapsed_seconds']=time.monotonic()-start; save(Path(result_path),out)

if __name__=='__main__': worker(*sys.argv[1:])
