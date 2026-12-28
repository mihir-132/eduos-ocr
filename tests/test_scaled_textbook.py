import json
import pytest
from test_reviewed_textbook import approved
from test_textbook_integration import Fake
from eduos_ocr.hybrid_generation import Router
from eduos_ocr.reviewed_textbook import run_textbook
from eduos_ocr.scaled_textbook import build_requests,run_scaled
from eduos_ocr.candidate_validation import extract,screen


def test_plan():
    p,b,r=approved(); req,prior,n=build_requests(p,b,r,('mcq','fill_blank','true_false'),[])
    assert n==1 and len(req)==3 and not prior
    assert all(not x['source']['bank_eligible'] for x in req)


def test_bad_review():
    p,b,r=approved(); r['decisions'][0]['checks']={}
    with pytest.raises(ValueError): build_requests(p,b,r,('mcq',),[])


def test_duplicate_source():
    p,b,r=approved(); r['decisions']*=11
    with pytest.raises(ValueError): build_requests(p,b,r,('mcq',),[])


def test_resume(tmp_path):
    p,b,r=approved(); f=Fake(); args=(p,b,r,('short_answer','long_answer'),[],tmp_path)
    assert run_scaled(*args,Router(f),limit=1)['pending']==1
    assert run_scaled(*args,Router(f))['total_candidates']==2
    assert run_scaled(*args,Router(f))['processed_this_run']==0 and f.calls==2
    rows=list(extract(json.loads((tmp_path/'results.json').read_text())))
    assert all(not x['errors'] for x in screen(rows,[],p,b))


def test_prior(tmp_path):
    p,b,r=approved(); run_textbook(p,b,tmp_path/'old',Router(Fake()),review=r)
    prior=json.loads((tmp_path/'old'/'results.json').read_text())
    req,imp,n=build_requests(p,b,r,('short_answer','mcq'),prior)
    assert len(req)==1 and req[0]['kind']=='mcq' and len(imp)==1
    prior[0]['history'][-1]['record']['question']['answer']='tampered'
    with pytest.raises(ValueError): build_requests(p,b,r,('mcq',),prior)


def test_pause(tmp_path):
    p,b,r=approved(); args=(p,b,r,('short_answer','long_answer'),[],tmp_path)
    assert run_scaled(*args,Router(Fake(True)))['paused']==1
    assert run_scaled(*args,Router(Fake()))['processed_this_run']==0
    assert run_scaled(*args,Router(Fake()),resume_paused=True)['total_candidates']==2


def test_changed_plan(tmp_path):
    p,b,r=approved(); run_scaled(p,b,r,('short_answer',),[],tmp_path,Router(Fake()))
    with pytest.raises(ValueError): run_scaled(p,b,r,('long_answer',),[],tmp_path,Router(Fake()))
