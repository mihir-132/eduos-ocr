import json
import pytest
from eduos_ocr.llm_client import LocalClient
from eduos_ocr.llm_config import LLMSettings, attempt_options
from eduos_ocr.generation_schema import validate_question, schema

def test_model_budgets():
    s=LLMSettings()
    assert attempt_options(s,'qwen3:4b',0)['num_predict']==4096
    assert attempt_options(s,'qwen3:4b',1,'truncated')['num_predict']==5120
    assert attempt_options(s,'qwen3:1.7b',0)['num_predict']==1024

def test_feedback(monkeypatch):
    c=LocalClient(); calls=[]
    def request(path,payload):
        calls.append(payload)
        return dict(model='qwen3:1.7b',done=True,done_reason='stop',response=json.dumps(dict(question='Unit?' if len(calls)==1 else 'Unit is ____.',answer='ohm',explanation='Resistance unit.',options=[])))
    monkeypatch.setattr(c,'request',request)
    r=c.generate(dict(model='qwen3:1.7b',think=False),'prompt','fill_blank')
    assert r['technical_status']=='passed'
    assert r['attempts'][0]['error_code']=='blank_format'
    assert 'Retry correction' in calls[1]['prompt']
    assert calls[0]['options']['seed']!=calls[1]['options']['seed']
    assert r['attempts'][1]['request']==calls[1]

@pytest.mark.parametrize('q',['No blank','_____','____ and ____','____ and _'])
def test_bad_blank(q):
    with pytest.raises(ValueError): validate_question(json.dumps(dict(question=q,answer='a',explanation='e',options=[])),'fill_blank')

def test_schema_constraints():
    assert schema('mcq')['properties']['options']['uniqueItems']
    assert 'pattern' in schema('fill_blank')['properties']['question']

def test_identity_mismatch(monkeypatch):
    c=LocalClient(); monkeypatch.setattr(c,'request',lambda *a:dict(model='other',done=True,done_reason='stop'))
    r=c.generate(dict(model='qwen3:1.7b',think=False),'prompt','mcq')
    assert len(r['attempts'])==1 and r['attempts'][0]['error_code']=='identity_mismatch'
