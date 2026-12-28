import hashlib
import pytest
from eduos_ocr.resumable_batch import run_batch
from eduos_ocr.hybrid_generation import Router,MODEL,DIGEST

class Fake:
    def __init__(self,broken=False): self.calls=0; self.broken=broken
    def identity(self,model): return dict(model=MODEL,digest=DIGEST,think=False)
    def generate(self,*args):
        self.calls+=1
        if self.broken: return dict(technical_status='failed',question=None,attempts=[dict(error_code='transport')])
        return dict(technical_status='passed',question=dict(question='What is water?',answer='A liquid',explanation='Water is a liquid.',options=[]),attempts=[dict(error_code=None)])
def cases():
    t='Water is a liquid.'
    return [dict(case_id=str(i),source_text=t,source_text_sha256=hashlib.sha256(t.encode()).hexdigest(),source_reference='test',reviewer='test',review_status='reviewed',language='eng',question_type='short_answer',difficulty='easy',marks=1) for i in range(3)]
def test_resume(tmp_path):
    f=Fake(); assert run_batch(cases(),tmp_path,Router(f),limit=1)['pending']==2
    assert run_batch(cases(),tmp_path,Router(f))['candidate']==3
    assert run_batch(cases(),tmp_path,Router(f))['processed_this_run']==0
    assert f.calls==3

def test_pause(tmp_path):
    f=Fake(True); assert run_batch(cases(),tmp_path,Router(f))['paused']==1
    assert run_batch(cases(),tmp_path,Router(f))['processed_this_run']==0
    g=Fake(); assert run_batch(cases(),tmp_path,Router(g),resume_paused=True)['candidate']==3
    assert g.calls==3

def test_changed_plan(tmp_path):
    run_batch(cases(),tmp_path,Router(Fake()),limit=1)
    with pytest.raises(ValueError): run_batch(cases()[:2],tmp_path,Router(Fake()))

def test_interrupt(tmp_path):
    class Interrupted(Fake):
        def generate(self,*args): raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt): run_batch(cases(),tmp_path,Router(Interrupted()))
    assert run_batch(cases(),tmp_path,Router(Fake()))['candidate']==3
