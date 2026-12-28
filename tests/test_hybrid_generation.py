import hashlib
import pytest
from eduos_ocr.hybrid_generation import Router,MODEL,DIGEST
from eduos_ocr.unified_source import benchmark_source

def source(kind='short_answer',text='Water is a liquid at room temperature.'):
    return benchmark_source(dict(case_id='test',source_text=text,source_text_sha256=hashlib.sha256(text.encode()).hexdigest(),source_reference='test',reviewer='test',review_status='reviewed',language='eng',question_type=kind,difficulty='easy',marks=1))
class Fake:
    calls=0
    def identity(self,model): return dict(model=MODEL,digest=DIGEST,think=False)
    def generate(self,*args):
        self.calls+=1
        return dict(technical_status='passed',question=dict(question='What is water at room temperature?',answer='A liquid',explanation='Water is a liquid at room temperature.',options=[]),attempts=[dict(error_code=None)])
def run(r,s): return r.route(s,s['case']['question_type'],'easy',1)
def test_llm():
    r=Router(Fake()); q=run(r,source()); assert q['status']=='candidate' and not q['record']['bank_eligible']
def test_rule():
    r=Router(Fake()); q=run(r,source('fill_blank','The SI unit of electric resistance is the ohm (Ω).')); assert q['record']['engine']=='deterministic' and r.client.calls==0
@pytest.mark.parametrize('kind',['numerical','application'])
def test_no_calculation_fallback(kind):
    r=Router(Fake()); assert run(r,source(kind))['status']=='unsupported' and r.client.calls==0
def test_invalid_source():
    r=Router(Fake()); s=source(); s['text']='tampered'
    with pytest.raises(ValueError): run(r,s)
    assert r.client.calls==0
def test_transport_pause():
    class Broken(Fake):
        def generate(self,*args):
            self.calls+=1; return dict(technical_status='failed',question=None,attempts=[dict(error_code='transport')])
    r=Router(Broken()); assert run(r,source())['status']=='failed'; assert run(r,source())['status']=='paused'; assert r.client.calls==1
