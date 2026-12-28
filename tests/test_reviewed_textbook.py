import pytest
from test_textbook_integration import fixture,Fake
from eduos_ocr.reviewed_textbook import review_template,plan_reviewed,run_textbook
from eduos_ocr.hybrid_generation import Router

def approved():
    p,b=fixture(); r=review_template(p,b); c=r['candidates'][0]; r['decisions']=[dict(block_id=c['block_id'],start=c['start'],end=c['end'],text=c['text'],decision='approved_for_draft',reviewer='test',evidence='synthetic fixture',topic='water',checks=dict(pdf_compared=True,standalone=True,scientific_text_intact=True,explanatory=True,flags_resolved_for_span=True))]; return p,b,r

def test_pending():
    p,b=fixture(); assert not plan_reviewed(p,b,review_template(p,b))[0]

def test_review_resume(tmp_path):
    p,b,r=approved(); f=Fake(); assert run_textbook(p,b,tmp_path,Router(f),review=r)['candidate']==1
    assert run_textbook(p,b,tmp_path,Router(f),review=r)['processed_this_run']==0
    assert f.calls==1

@pytest.mark.parametrize('field,value',[('text','tampered'),('checks',{}),('reviewer',''),('end',999)])
def test_reject(field,value):
    p,b,r=approved(); r['decisions'][0][field]=value
    with pytest.raises(ValueError): plan_reviewed(p,b,r)

def test_changed():
    p,b,r=approved(); p[0]['quality_flags']=['new']
    with pytest.raises(ValueError): plan_reviewed(p,b,r)
