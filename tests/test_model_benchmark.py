import hashlib
import pytest
from eduos_ocr.model_benchmark import run_benchmark,validate_cases
from eduos_ocr.llm_config import LLMSettings

class Fake:
    settings=LLMSettings()
    calls=0
    def identity(self,m): return {'model':m,'digest':'a'*64}
    def generate(self,*args):
        self.calls+=1
        return {'technical_status':'passed','question':{},'attempts':[]}
    def unload(self,m): pass

def case():
    return dict(case_id='C1',source_text='test',source_text_sha256=hashlib.sha256(b'test').hexdigest(),language='eng',question_type='short_answer',difficulty='easy',marks=1,reviewer='test',source_reference='fixture',review_status='reviewed')

def test_resume(tmp_path):
    c=Fake(); cases=[case()]
    run_benchmark(c,cases,tmp_path); run_benchmark(c,cases,tmp_path)
    assert c.calls==2
    cases[0]['marks']=2
    with pytest.raises(ValueError,match='Resume plan'): run_benchmark(c,cases,tmp_path)

def test_pending_rejected():
    c=case(); c['review_status']='pending'
    with pytest.raises(ValueError): validate_cases([c])
