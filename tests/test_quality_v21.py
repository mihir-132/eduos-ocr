import pytest
from eduos_ocr import quality_v21 as q, bulk_quality_v2 as v2, bulk_pipeline as b
from eduos_ocr.model_benchmark import atomic_json


def dataset():
    pages=[]; blocks=[]; sources=[]
    for i,(lang,subject,text) in enumerate(q.RULES,1):
        p=dict(source_filename=f'fixture_{i}.pdf',source_sha256=f'{i:064x}',page_number=1,cleaned_text=text,language=lang,board='CBSE' if lang=='eng' else 'GSHSEB',standard=12,medium='English' if lang=='eng' else 'Gujarati',subject=subject,chapter_number=1,chapter_name='Fixture',quality_flags=[])
        block,s=v2.make_source(p,0,len(text)); pages.append(p); blocks.append(block); sources.append(s)
    return dict(pages=pages,structured=dict(content_blocks=blocks),sources=sources)


def test_rules_are_drafts_and_all_types():
    records=[c for s in dataset()['sources'] for c in q.rule_candidates(s)]
    assert len(records)==24 and len({c['candidate_id'] for c in records})==24
    assert {c['question_type'] for c in records}==set(b.KINDS)
    assert {c['language'] for c in records}=={'eng','guj'}
    assert all(not c['bank_eligible'] and not c['scientific_correctness_verified'] for c in records)
    assert len(q.PILOT_REVIEW)==48
    assert next(c for c in records if c['question_type']=='numerical')['question']['answer']=='6 N'


def test_negative_label_and_gujarati_objectives():
    rec=next(c for s in dataset()['sources'] for c in q.rule_candidates(s) if c['question_type']=='true_false')
    rec['question']['explanation']='The correct answer is true, but the question asks for a false statement.'
    assert 'tf_prompt_leak_or_contradiction' in q.extra_flags(rec)
    rec=next(c for s in dataset()['sources'] for c in q.rule_candidates(s) if c['language']=='guj')
    rec['source']['text']='વર્ણન કરી શકશો.'
    assert 'gujarati_context_or_curriculum' in q.extra_flags(rec)


def test_merge_dedup_and_finalize(tmp_path):
    d=dataset(); c=q.rule_candidates(d['sources'][0])[0]; row={'candidate':c}
    summary=q.build(d,[row],[row],tmp_path/'merged')
    assert summary['imported_unique']==1 and summary['new_rule_candidates']==23 and summary['total']==24 and summary['bank_eligible']==0
    assert sum(summary['triage'].values())==24
    assert len(q.verified_results(tmp_path/'merged'))==24
    review=b.load(tmp_path/'merged'/'review_queue.json')[0]
    review['decision']='approved'
    atomic_json(tmp_path/'decisions.json',[review])
    with pytest.raises(ValueError): q.finalize(tmp_path/'merged',tmp_path/'decisions.json',tmp_path/'final')
    review.update(reviewer='TEST FIXTURE ONLY',evidence='Synthetic test',checks={k:True for k in q.CHECKS},source_pdf_compared=True,board_confirmed=True,chapter_number=1,chapter_name='Fixture',topic='Fixture')
    atomic_json(tmp_path/'decisions.json',[review]); assert q.finalize(tmp_path/'merged',tmp_path/'decisions.json',tmp_path/'final')['approved']==1
    assert (tmp_path/'final'/'approved_exports'/'questions.html').exists()


def test_edited_manifest_detected(tmp_path):
    q.build(dataset(),[],[],tmp_path/'merged'); atomic_json(tmp_path/'merged'/'validation_results.json',[])
    with pytest.raises(ValueError): q.verified_results(tmp_path/'merged')


def test_no_approval_without_matching_pdf(tmp_path,monkeypatch):
    q.build(dataset(),[],[],tmp_path/'merged'); monkeypatch.setattr('builtins.input',lambda _: 'a')
    result=q.review(tmp_path/'merged',tmp_path/'decisions.json','Fixture',tmp_path,limit=1)
    assert result=={'decisions':0,'approved':0}
    assert b.load(tmp_path/'decisions.json')==[]


def test_empty_bank(tmp_path):
    q.build(dataset(),[],[],tmp_path/'merged'); atomic_json(tmp_path/'decisions.json',[])
    assert q.finalize(tmp_path/'merged',tmp_path/'decisions.json',tmp_path/'final')['approved']==0
