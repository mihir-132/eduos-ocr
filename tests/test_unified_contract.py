import hashlib
import pytest
from eduos_ocr.unified_source import benchmark_source, validate_source
from eduos_ocr.unified_adapters import from_rules, from_llm

@pytest.fixture
def source():
    text='Water is a liquid.'
    return benchmark_source(dict(case_id='T1',source_text=text,source_text_sha256=hashlib.sha256(text.encode()).hexdigest(),language='eng',question_type='true_false',difficulty='easy',marks=1,reviewer='test',source_reference='synthetic',review_status='reviewed'))

@pytest.fixture
def question():
    return dict(question='Water is a liquid.',answer='true',explanation='Water is a liquid.',options=[])

def test_candidate(source,question):
    a=from_rules(source,question,'true_false','easy',1,'test-rule')
    assert a==from_rules(source,question,'true_false','easy',1,'test-rule')
    assert a['bank_eligible'] is False and a['scientific_correctness_verified'] is False
    question['answer']='false'
    assert a['question']['answer']=='true'

@pytest.mark.parametrize('field,value',[('text','changed'),('bank_eligible',True),('language','hin')])
def test_tamper(source,field,value):
    source[field]=value
    with pytest.raises(ValueError): validate_source(source)

def test_failure(source):
    with pytest.raises(ValueError): from_llm(source,{'technical_status':'failed','question':None},'true_false','easy',1)

def test_request(source,question):
    with pytest.raises(ValueError): from_rules(source,question,'true_false','easy',2,'rule')

def test_llm(source,question):
    a=from_llm(source,dict(technical_status='passed',question=question,attempts=[{'raw':'test'}]),'true_false','easy',1)
    assert a['history']==[{'raw':'test'}] and a['review_status']=='pending'
