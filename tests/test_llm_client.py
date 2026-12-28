import json
from eduos_ocr.llm_client import LocalClient
from eduos_ocr.llm_config import LLMSettings

def test_retry_and_schema(monkeypatch):
    c=LocalClient(); calls=[]
    def request(path,payload):
        calls.append(payload)
        return {'model':'qwen3:1.7b','done':True,'done_reason':'length' if len(calls)==1 else 'stop','response':json.dumps(dict(question='Q?',answer='A',explanation='E',options=[]))}
    monkeypatch.setattr(c,'request',request)
    r=c.generate({'model':'qwen3:1.7b','think':False},'prompt','short_answer')
    assert r['technical_status']=='passed' and len(r['attempts'])==2
    assert calls[0]['think'] is False and isinstance(calls[0]['format'],dict)

def test_bounded_failure(monkeypatch):
    c=LocalClient(LLMSettings(attempts=2))
    def fail(*args): raise TimeoutError('timeout')
    monkeypatch.setattr(c,'request',fail)
    r=c.generate({'model':'qwen3:4b','think':True},'prompt','mcq')
    assert r['technical_status']=='failed' and len(r['attempts'])==2
