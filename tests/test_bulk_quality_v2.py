from pathlib import Path
import pytest
from eduos_ocr import bulk_quality_v2 as q,bulk_pipeline as b
from eduos_ocr.llm_config import LLMSettings


def fixture():
    text='Introductory text. The process in which green plants use sunlight to synthesize carbohydrates from carbon dioxide and water is called photosynthesis. The leaves of green plants contain chlorophyll pigments which absorb light energy for the production of organic compounds.'
    p=dict(source_filename='lebo101.pdf',source_sha256='a'*64,page_number=1,cleaned_text=text,language='eng',board='CBSE',standard=12,medium='English',subject='Biology',chapter_number=1,chapter_name='Test chapter',quality_flags=[])
    blocks,sources=b.select_blocks([p],2)
    return dict(pages=[p],structured=dict(content_blocks=blocks),sources=sources)

class Fake:
    settings=LLMSettings()
    def __init__(self,bad=False,transport=False): self.bad=bad; self.transport=transport; self.calls=0
    def identity(self,model): return dict(model=q.MODEL,digest=q.DIGEST,think=False)
    def generate(self,identity,prompt,kind):
        self.calls+=1
        assert 'No references to a passage' in prompt
        if self.transport: return dict(technical_status='failed',question=None,attempts=[dict(error_code='transport')])
        return dict(technical_status='passed',question=dict(question='What does the passage say?' if self.bad else 'What is photosynthesis?',answer='Photosynthesis',explanation='Plants use light energy.',options=[]),attempts=[dict(error_code=None)])


def test_source_filters():
    assert q.source_reason('Professor Hardy v wrote a chapter about the passage in the book and presented it.', 'eng')
    assert q.source_reason('The value of this equation is 2 in the following example for all students.', 'eng')
    assert q.source_reason('પાણી 373.15 K તાપમાને ઉકળે છે અને આ વિધાન ચકાસવું જોઈએ.', 'guj')
    assert q.source_reason(fixture()['sources'][0]['text'],'eng') is None


def test_original_spans_and_resume_prepare(tmp_path):
    d=fixture(); assert q.prepare(d,tmp_path,tmp_path/'prep',per_book=2)['draft_passages']==2
    actual=b.prepared(tmp_path/'prep'); assert actual['sources']==d['sources']; assert actual['pages']==d['pages']
    assert q.prepare(d,tmp_path,tmp_path/'prep',per_book=2)['draft_passages']==2
    with pytest.raises(ValueError): q.prepare(d,tmp_path,tmp_path/'prep',per_book=3)


def test_selective_pages():
    assert q.selective_pages(172,6)==[20,45,70,95,120,146]
    assert q.selective_pages(1,6)==[1]


def test_numerical_rule():
    p=fixture()['pages'][0].copy(); p['cleaned_text']='Coulomb’s Law: The mutual electrostatic force between two point charges q1 and q2 is proportional to the product q1q2 and inversely proportional to the square of the distance separating them.'; p['subject']='Physics'
    _,s=q.make_source(p,0,len(p['cleaned_text']))
    c=q.rule(s,'numerical','medium',3); assert c['question']['answer']=='4 N' and c['bank_eligible'] is False
    assert q.rule(fixture()['sources'][0],'numerical','medium',3) is None
    assert q.rule(s,'true_false','easy',1)['question']['answer'] in ('true','false')


def test_cloze():
    c=q.rule(fixture()['sources'][0],'fill_blank','easy',1); assert c['question']['answer']=='photosynthesis'
    assert c['question']['question'].replace('____',c['question']['answer'])==c['source']['text']


def test_quality_checks():
    x=dict(question='Which process forms microspores?',answer='Sporulation',explanation='The process is microsporogenesis.',options=['Meiosis','Pollen formation','Microsporogenesis','Sporulation'])
    assert 'answer_explanation_mismatch_suspected' in q.quality_flags(x,'mcq','eng')
    x.update(question='What does the passage say?',answer='true',options=[])
    assert {'context_dependency_v2','not_declarative'}<=set(q.quality_flags(x,'true_false','eng'))
    assert 'application_scenario_missing' in q.quality_flags(dict(question='Name the process.',answer='Osmosis',explanation='Water moves.',options=[]),'application','eng')


def test_plan_and_resume(tmp_path):
    d=fixture(); router=q.QualityRouter(Fake()); args=(d,tmp_path,router,('short_answer','fill_blank','numerical'))
    assert len(q.request_plan(d,args[-1]))==3
    assert q.run(*args,limit=1)['pending']==2
    r=q.run(*args); assert r['candidate']==2 and r['quality_rejected']==1
    assert q.run(*args)['processed_this_run']==0
    with pytest.raises(ValueError): q.run(d,tmp_path,router,('mcq',))


def test_quality_rejection(tmp_path):
    r=q.run(fixture(),tmp_path,q.QualityRouter(Fake(bad=True)),('short_answer',),limit=1)
    assert r['candidate']==0 and r['quality_rejected']==1
    assert b.load(tmp_path/'results.json')[0]['history'][-1]['rejected_candidate']['bank_eligible'] is False


def test_pause(tmp_path):
    d=fixture(); assert q.run(d,tmp_path,q.QualityRouter(Fake(transport=True)),('short_answer',),limit=1)['paused']==1
    assert q.run(d,tmp_path,q.QualityRouter(Fake()),('short_answer',))['processed_this_run']==0
    assert q.run(d,tmp_path,q.QualityRouter(Fake()),('short_answer',),resume_paused=True)['pending']==0


def test_v2_validation(tmp_path):
    d=fixture(); c=q.rule(d['sources'][0],'fill_blank','easy',1)
    assert b.validate(d,[c],tmp_path/'v')['bank_eligible']==0
    assert (tmp_path/'v'/'draft_exports'/'questions.html').is_file()


def test_ocr_original_page_mapping_and_cache(tmp_path,monkeypatch):
    import pypdfium2
    from eduos_ocr import ocr,config,extract
    from types import SimpleNamespace
    name='Std-12_Chemistry Part-1_Gujarati Medium.pdf'; path=tmp_path/name; path.write_bytes(b'original PDF fixture'); sha=b.file_hash(path); seen=[]
    meta=b.classify(name); raw=[dict(source_filename=name,sha256=sha,page_number=n,language='guj',extraction_method='none',text='',issues=[]) for n in range(1,11)]
    from eduos_ocr.content_cleaning import clean_pages
    d=dict(pages=clean_pages(raw,meta),structured=dict(content_blocks=[]),sources=[])
    class FakePage:
        def render(self,scale): return SimpleNamespace(to_pil=lambda: None,close=lambda:None)
        def close(self): pass
    class FakeDoc:
        def __init__(self,p): pass
        def __len__(self): return 10
        def __getitem__(self,i): seen.append(i); return FakePage()
        def close(self): pass
    class FakeEngine:
        def __init__(self,s): pass
        def ocr(self,image,lang):
            assert lang=='guj+eng'; return SimpleNamespace(method='ocr_tesserocr',confidence=84,text='ગુજરાતી ભાષામાં લખાણ. પ્રવાહીનું બાષ્પદબાણ તાપમાનના વધારા સાથે વધે છે અને પ્રવાહીનું બાષ્પદબાણ વાતાવરણના દબાણ જેટલું થાય ત્યારે પ્રવાહી ઉકળે છે.')
        def close(self): pass
    monkeypatch.setattr(config.Settings,'load',lambda:None); monkeypatch.setattr(ocr,'TesserocrEngine',FakeEngine); monkeypatch.setattr(extract,'preprocess',lambda x:x); monkeypatch.setattr(pypdfium2,'PdfDocument',FakeDoc)
    recovered,audit=q.ocr_pages(tmp_path,d,tmp_path/'out',2)
    assert seen==[0,7]
    assert [p['page_number'] for p in recovered]==[1,8]
    assert all(p['source_sha256']==sha and p['source_filename']==name and p['language']=='guj' for p in recovered)
    q.ocr_pages(tmp_path,d,tmp_path/'out',2); assert seen==[0,7]


def test_baseline_audit(tmp_path):
    import csv
    p=tmp_path/'q.csv'; fields=['question_type','options','question','answer','explanation','language','status','flags','candidate_id','subject','source_file','page']
    with p.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerow(dict(question_type='mcq',options='A. Meiosis\nB. Pollen formation\nC. Microsporogenesis\nD. Sporulation',question='What is the process called?',answer='Sporulation',explanation='The process is microsporogenesis.',language='eng',status='review_required',flags='',candidate_id='x',subject='Biology',source_file='lebo101.pdf',page='6'))
    summary=q.audit_csv(p,tmp_path/'audit'); assert summary['total']==1 and summary['review_first']==0 and summary['approved']==0
    assert summary['flags']['answer_explanation_mismatch_suspected']==1
