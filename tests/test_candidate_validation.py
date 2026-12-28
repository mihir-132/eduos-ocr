import hashlib
from copy import deepcopy
import pytest
from eduos_ocr.unified_source import benchmark_source
from eduos_ocr.unified_question import candidate
from eduos_ocr.candidate_validation import screen,extract,review_template,approved,CHECKS

def fixture():
    t='The SI unit of resistance is ohm.'
    case=dict(case_id='test',source_text=t,source_text_sha256=hashlib.sha256(t.encode()).hexdigest(),language='eng',question_type='fill_blank',difficulty='easy',marks=1,reviewer='test',source_reference='test',review_status='reviewed')
    c=candidate(benchmark_source(case),dict(question='The SI unit of resistance is ____.',answer='ohm',explanation=t,options=[]),'fill_blank','easy',1,'deterministic','test',[])
    return case,c

def run(cs,case): return screen(cs,[case],[],{'content_blocks':[]})
def test_valid():
    case,c=fixture(); r=run([c],case)[0]; assert r['status']=='review_required' and not r['bank_eligible']
def test_tamper():
    case,c=fixture(); c['question']['answer']='volt'; assert run([c],case)[0]['status']=='rejected'
def test_duplicate():
    case,c=fixture(); assert run([c,c],case)[1]['duplicates'][0]['kind']=='exact_stem'
def test_reference():
    case,c=fixture(); case['reviewer']='different'; assert run([c],case)[0]['errors']
def test_no_benchmark_approval():
    case,c=fixture(); rows=run([c],case); d=review_template(rows)[0]; d.update(decision='approved',reviewer='test',evidence='test',checks={k:True for k in CHECKS});
    with pytest.raises(ValueError): approved(rows,[d])
def test_extract():
    case,c=fixture(); row=dict(status='candidate',record=c); assert list(extract([row,dict(state='candidate',history=[row])]))==[c,c]
