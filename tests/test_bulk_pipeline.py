import json
from pathlib import Path
from copy import deepcopy
import pytest
from eduos_ocr import bulk_pipeline as b
from eduos_ocr.unified_question import candidate
from eduos_ocr.hybrid_generation import Router,MODEL,DIGEST
from eduos_ocr.llm_config import LLMSettings
from eduos_ocr.candidate_validation import CHECKS


class Fake:
    settings=LLMSettings()
    def __init__(self,broken=False): self.calls=0; self.broken=broken
    def identity(self,model): return dict(model=MODEL,digest=DIGEST,think=False)
    def generate(self,identity,prompt,kind):
        self.calls+=1
        if self.broken: return dict(technical_status='failed',question=None,attempts=[dict(error_code='transport')])
        q=dict(question='What is the described term?',answer='Photosynthesis',explanation='Plants use light energy.',options=[])
        if kind=='mcq': q['options']=['Photosynthesis','Respiration','Diffusion','Osmosis']
        return dict(technical_status='passed',question=q,attempts=[dict(error_code=None)])


def fixture():
    text='Introductory text. The process in which green plants use sunlight to synthesize carbohydrates from carbon dioxide and water is called photosynthesis. The leaves of green plants contain chlorophyll pigments which absorb light energy for the production of organic compounds.'
    p=dict(source_filename='lebo101.pdf',source_sha256='a'*64,page_number=1,cleaned_text=text,language='eng',board='CBSE',standard=12,medium='English',subject='Biology',chapter_number=1,chapter_name='Test chapter',quality_flags=[])
    blocks,sources=b.select_blocks([p],2)
    assert len(sources)==2
    return dict(pages=[p],structured=dict(content_blocks=blocks),sources=sources)


def test_classification():
    assert b.classify('std-12-biology-june-2024.pdf')['language']=='guj'
    assert b.classify('std-12-biology-june-2024.pdf')['subject']=='Biology'
    assert b.classify('lech202.pdf')['chapter_number']==7
    assert b.classify('leph206.pdf')['chapter_number']==14
    assert b.classify('lemh1a2.pdf') is None
    assert b.classify('lech1ps.pdf') is None
    assert b.classify('Std-12-Chemistry-Part-1-Gujarati.pdf')['language']=='guj'


def test_hash_duplicates(tmp_path):
    for name in ['lebo101.pdf','lebo102.pdf','lemh1a2.pdf']:
        (tmp_path/name).write_bytes(b'identical bytes')
    assert [r['status'] for r in b.inventory(tmp_path)]==['selected','duplicate_source','excluded_filename']


def test_exact_spans():
    d=fixture(); p=d['pages'][0]
    for s in d['sources']:
        assert s['text']==p['cleaned_text'][s['span']['start_offset']:s['span']['end_offset']]
        assert not s['bank_eligible'] and s['review_status']=='pending'
    p['quality_flags']=['replacement_character']
    assert b.select_blocks([p],2)==([],[])


def test_cloze():
    d=fixture(); c=b.cloze(d['sources'][0]); assert c['question']['answer']=='photosynthesis'
    assert c['question']['question'].replace('____',c['question']['answer'])==c['source']['text']
    assert b.cloze(d['sources'][1]) is None
    assert len(b.request_plan(d,('fill_blank',)))==1


def test_resume(tmp_path):
    d=fixture(); f=Fake(); args=(d,tmp_path,Router(f),('short_answer','fill_blank'))
    assert b.run(*args,limit=1)['pending']==2
    assert b.run(*args)['candidate']==3 and f.calls==2
    assert b.run(*args)['processed_this_run']==0
    with pytest.raises(ValueError): b.run(d,tmp_path,Router(f),('mcq',))


def test_pause(tmp_path):
    d=fixture(); assert b.run(d,tmp_path,Router(Fake(True)),('short_answer',))['paused']==1
    assert b.run(d,tmp_path,Router(Fake()),('short_answer',))['processed_this_run']==0
    assert b.run(d,tmp_path,Router(Fake()),('short_answer',),resume_paused=True)['candidate']==2


def test_validation_and_approval(tmp_path):
    d=fixture(); c=b.cloze(d['sources'][0]); out=tmp_path/'first'
    assert b.validate(d,[c],out)['bank_eligible']==0
    reviews=b.load(out/'review_queue.json'); r=reviews[0]
    r.update(decision='approved',reviewer='Test reviewer',evidence='Synthetic fixture only',checks={k:True for k in CHECKS})
    with pytest.raises(ValueError): b.validate(d,[c],tmp_path/'invalid',reviews)
    r.update(source_pdf_compared=True,board_confirmed=True,chapter_number=1,chapter_name='Test chapter',topic='Photosynthesis')
    assert b.validate(d,[c],tmp_path/'reviewed',reviews)['bank_eligible']==1
    bank=b.load(tmp_path/'reviewed'/'validated_question_bank.json')
    assert len(b.query(bank,'biology','eng',1,'fill_blank'))==1
    assert not b.query(bank,'Chemistry')
    altered=deepcopy(c); altered['question']['answer']='changed'
    assert b.validate(d,[altered],tmp_path/'bad')['statuses']=={'rejected':1}


def test_preparation_resume(tmp_path,monkeypatch):
    inp=tmp_path/'in'; inp.mkdir(); pdf=inp/'lebo101.pdf'; pdf.write_bytes(b'fake pdf bytes')
    d=fixture(); source=d['pages'][0]['cleaned_text']; calls=[]
    def fake_run(args,**kwargs):
        calls.append(args); output=Path(args[args.index('--output')+1]); output.mkdir(parents=True,exist_ok=True)
        page=dict(source_filename=pdf.name,sha256=b.file_hash(pdf),page_number=1,language='eng',extraction_method='pypdf',text=source,issues=[])
        b.atomic_json(output/'pages.json',[page]); return type('Result',(),dict(returncode=0,stdout='',stderr=''))()
    monkeypatch.setattr(b.subprocess,'run',fake_run)
    assert b.prepare(inp,tmp_path/'out',per_book=2)['draft_passages']==2
    assert b.prepare(inp,tmp_path/'out',per_book=2)['draft_passages']==2
    assert len(calls)==1
    assert len(b.prepared(tmp_path/'out')['sources'])==2
    with pytest.raises(ValueError): b.prepare(inp,tmp_path/'out',per_book=3)


def test_readable_exports(tmp_path):
    d=fixture(); c=b.cloze(d['sources'][0]); out=tmp_path/'v'
    assert b.validate(d,[c],out)['bank_eligible']==0
    draft=out/'draft_exports'; approved=out/'approved_exports'
    assert 'photosynthesis' in (draft/'study.txt').read_text(encoding='utf-8')
    assert 'Answer:' not in (draft/'exam.txt').read_text(encoding='utf-8')
    assert 'NOT VALIDATED' in (draft/'questions.html').read_text(encoding='utf-8')
    assert (draft/'questions.csv').read_bytes().startswith(b'\xef\xbb\xbf')
    assert 'Questions: 0' in (approved/'study.txt').read_text(encoding='utf-8')
