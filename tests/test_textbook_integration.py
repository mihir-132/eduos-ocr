import pytest
from eduos_ocr.content_structuring import make_source_span,make_block_id
from eduos_ocr.textbook_integration import plan_sources,run_textbook
from eduos_ocr.hybrid_generation import Router,MODEL,DIGEST
from eduos_ocr.llm_config import LLMSettings

class Fake:
    settings=LLMSettings()
    def __init__(self,broken=False): self.broken=broken; self.calls=0
    def identity(self,model): return dict(model=MODEL,digest=DIGEST,think=False)
    def generate(self,*args):
        self.calls+=1
        if self.broken: return dict(technical_status='failed',question=None,attempts=[dict(error_code='transport')])
        return dict(technical_status='passed',question=dict(question='What is water?',answer='A liquid',explanation='Water is a liquid.',options=[]),attempts=[dict(error_code=None)])

def fixture():
    text='Water is a liquid at ordinary room temperature. Water freezes at zero degrees Celsius under standard pressure.'
    p=dict(source_filename='test.pdf',source_sha256='a'*64,page_number=1,cleaned_text=text,language='eng',board='CBSE',standard=12,medium='English',subject='Chemistry',chapter_number=1,chapter_name='Water',quality_flags=[])
    blocks=[]
    for start,end in [(0,47),(48,len(text))]:
        spans=[make_source_span(p,start,end)]
        blocks.append(dict(block_id=make_block_id('C',spans),chapter_id='C',source_spans=spans,text=text[start:end],content_type='definition',context_required=None,context_types=[],related_block_ids=[],inherited_quality_flags=[],structuring_flags=[],topic_assignment_status='candidate',topic_id='T'))
    return [p],dict(content_blocks=blocks)

def test_provenance():
    p,b=fixture(); r,a=plan_sources(p,b); assert len(r)==2 and r[0]['source']['text']==b['content_blocks'][0]['text']; assert not r[0]['source']['bank_eligible']
    b['content_blocks'][0]['text']+='tamper'; assert plan_sources(p,b)[1]['reason_counts']['provenance_invalid']==1

def test_flags():
    p,b=fixture(); p[0]['quality_flags']=['visual']; assert not plan_sources(p,b)[0]

def test_resume(tmp_path):
    p,b=fixture(); f=Fake(); assert run_textbook(p,b,tmp_path,Router(f),limit=1)['pending']==1
    assert run_textbook(p,b,tmp_path,Router(f))['candidate']==2
    assert run_textbook(p,b,tmp_path,Router(f))['processed_this_run']==0 and f.calls==2
    with pytest.raises(ValueError): run_textbook(p,b,tmp_path,Router(f),maximum=1)

def test_exhausted(tmp_path):
    p,b=fixture(); assert run_textbook(p,b,tmp_path,Router(Fake(True)))['paused']==1
    assert run_textbook(p,b,tmp_path,Router(Fake(True)),resume_paused=True)['exhausted']==1
    assert run_textbook(p,b,tmp_path,Router(Fake()))['candidate']==1

def test_empty(tmp_path):
    p,b=fixture(); p[0]['quality_flags']=['visual']; f=Fake(); assert run_textbook(p,b,tmp_path,Router(f))['total']==0 and f.calls==0
