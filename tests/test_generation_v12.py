import json, pytest
from eduos_ocr.generation_v12 import normalize, wire_schema, build_prompt, KINDS, RULES

def test_mcq():
    q={'question':'Which unit?','options':['A','B','C','D'],'correct_option':0,'explanation':'Current unit.'}
    assert normalize(json.dumps(q),'mcq')['answer']=='A'
    for bad in [True,-1,4,'0']:
        q['correct_option']=bad
        with pytest.raises(ValueError): normalize(json.dumps(q),'mcq')
@pytest.mark.parametrize('bad',['[ ]','{}','null','N/A','---',''])
def test_placeholder(bad):
    with pytest.raises(ValueError): normalize(json.dumps({'question':'Explain DNA','answer':bad,'explanation':'DNA stores information'}),'long_answer')
def test_non_mcq():
    q={'question':'વિદ્યુત પ્રવાહનો એકમ ____ છે.','answer':'એમ્પિયર','explanation':'SI એકમ.'}
    assert normalize(json.dumps(q),'fill_blank')['options']==[]
    assert 'options' not in wire_schema('fill_blank')['properties']
@pytest.mark.parametrize('lang',RULES)
@pytest.mark.parametrize('kind',KINDS)
def test_prompts(lang,kind):
    assert build_prompt({'language':lang,'question_type':kind,'marks':1,'difficulty':'easy','source_text':'source'})

def test_client_stream_normalization(monkeypatch):
    from eduos_ocr.client_v12 import CandidateClient
    from pathlib import Path
    def run(args,**kwargs):
        p=json.loads(Path(args[-2]).read_text(encoding='utf-8'))
        assert p['stream'] and not p['think']
        Path(args[-1]).write_text(json.dumps({'response':json.dumps({'question':'Unit ____','answer':'A','explanation':'SI unit'}),'final':{'done':True,'done_reason':'stop','model':'qwen3:1.7b'}}),encoding='utf-8')
    monkeypatch.setattr('eduos_ocr.client_v12.subprocess.run',run)
    r=CandidateClient().generate({'model':'qwen3:1.7b','think':False},'prompt','fill_blank')
    assert r['technical_status']=='passed' and r['question']['options']==[]

def test_transport_no_retry(monkeypatch):
    from eduos_ocr.client_v12 import CandidateClient
    import subprocess
    def run(*a,**k): raise subprocess.TimeoutExpired('worker',75)
    monkeypatch.setattr('eduos_ocr.client_v12.subprocess.run',run)
    r=CandidateClient().generate({'model':'qwen3:1.7b','think':False},'prompt','mcq')
    assert r['technical_status']=='failed' and len(r['attempts'])==1
