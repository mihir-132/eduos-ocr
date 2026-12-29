import json
import threading
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import re
import pytest
from pypdf import PdfWriter
from eduos_ocr import bulk_pipeline as b, bulk_quality_v2 as v2, quality_v21 as q
from eduos_ocr.review_browser import ReviewStore, create_server
from eduos_ocr.model_benchmark import atomic_json
from eduos_ocr.unified_question import candidate


@pytest.fixture
def store(tmp_path):
    pdf=tmp_path/'pdfs'; pdf.mkdir(); f=pdf/'fixture.pdf'; writer=PdfWriter(); writer.add_blank_page(width=400,height=500); writer.add_blank_page(width=500,height=400); writer.write(str(f))
    lang,subject,source=next(k for k in q.RULES if k[0]=='eng')
    page=dict(source_filename=f.name,source_sha256=b.file_hash(f),page_number=2,cleaned_text=source,language=lang,board='CBSE',standard=12,medium='English',subject=subject,chapter_number=1,chapter_name='Fixture',quality_flags=[])
    block,s=v2.make_source(page,0,len(source)); first=q.rule_candidates(s)[0]
    duplicate=candidate(s,first['question'],first['question_type'],first['difficulty'],first['marks'],'deterministic','synthetic_duplicate',[])
    data=dict(pages=[page],structured=dict(content_blocks=[block]),sources=[s]); root=tmp_path/'validation'; q.build(data,[dict(candidate=first),dict(candidate=duplicate)],[],root)
    return ReviewStore(root,tmp_path/'decisions.json','TEST FIXTURE ONLY',[pdf],tmp_path/'exports')


def payload(store,cid=None,action='approved'):
    cid=cid or store.order[0]['candidate_id']; r=store.index[cid]
    return dict(id=cid,candidate_digest=r['candidate_digest'],revision=store.state()['revision'],action=action,evidence='Synthetic fixture, not real scientific review',checks={k:True for k in q.CHECKS},source_pdf_compared=True,board_confirmed=True,chapter_number=1,chapter_name='Fixture',topic='Fixture')


def test_preview_and_approved_export(store):
    p=payload(store); assert store.state()['counts']['approved']==0
    with pytest.raises(ValueError,match='preview'): store.save(p)
    image=store.preview(p['id']); assert image.startswith(b'\x89PNG')
    from PIL import Image
    from io import BytesIO
    im=Image.open(BytesIO(image)); assert im.width>im.height # page 2, not page 1
    store.save(p); assert store.state()['counts']['approved']==1
    out=store.export(dict(revision=store.state()['revision'])); assert out['summary']['approved']==1
    assert (store.export_root / out['path'] / 'validated_question_bank.json').is_file()


def test_incomplete_checks_and_metadata(store):
    p=payload(store); store.preview(p['id']); p['checks']['answer']=False
    with pytest.raises(ValueError,match='eight'): store.save(p)
    p['checks']['answer']=True; p['source_pdf_compared']=False
    with pytest.raises(ValueError,match='metadata'): store.save(p)
    assert not store.path.exists()


def test_changed_pdf_blocks_approval(store):
    p=payload(store); store.preview(p['id']); f=next(iter(store.files['fixture.pdf'])); f.write_bytes(f.read_bytes()+b'changed')
    with pytest.raises(ValueError,match='hash mismatch'): store.save(p)


def test_stale_decision_and_duplicate(store):
    p=payload(store,next(r['candidate_id'] for r in store.results if r['candidate']['engine_version']=='synthetic_duplicate')); store.preview(p['id']); store.save(p)
    with pytest.raises(ValueError,match='changed'): store.save(p)
    c=store.index[p['id']]['candidate']; other=next(r['candidate_id'] for r in store.results if r['candidate_id']!=p['id'] and r['candidate']['question']['question']==c['question']['question'])
    p2=payload(store,other); store.preview(other)
    with pytest.raises(ValueError,match='Duplicate approved stem'): store.save(p2)


def test_reject_and_correction_separate(store):
    p=payload(store,action='rejected'); store.save(p); c=store.index[p['id']]['candidate']; state=store.state()
    assert state['counts']['rejected']==1
    result=store.save_correction(dict(id=p['id'],candidate_digest=p['candidate_digest'],correction_revision=state['correction_revision'],question=c['question'],notes='Synthetic proposal'))
    assert result['counts']['corrections']==1 and result['counts']['approved']==0
    assert b.load(store.repairs)[0]['bank_eligible'] is False
    assert store.index[p['id']]['candidate']==c


def test_http_token_and_origin(store):
    server=create_server(store,0); thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start(); base=f'http://127.0.0.1:{server.server_port}'
    try:
        page=urlopen(base+'/').read().decode(); token=re.search(r"const TOKEN='([^']+)'",page).group(1)
        assert 'Scientific review' in page
        with pytest.raises(HTTPError) as e: urlopen(base+'/api/state')
        assert e.value.code==403
        req=Request(base+'/api/state',headers={'X-Review-Token':token}); assert json.load(urlopen(req))['counts']['approved']==0
        req=Request(base+'/api/save',data=b'{}',headers={'X-Review-Token':token,'Content-Type':'application/json','Origin':'https://example.org'})
        with pytest.raises(HTTPError) as e: urlopen(req)
        assert e.value.code==403
        req=Request(base+'/api/save',data=json.dumps(payload(store,action='rejected')).encode(),headers={'X-Review-Token':token,'Content-Type':'application/json','Origin':base}); assert json.load(urlopen(req))['counts']['rejected']==1
    finally: server.shutdown(); server.server_close(); thread.join()


def test_tampered_validation_blocks_write(store):
    p=payload(store,action='rejected'); atomic_json(store.root/'validation_results.json',[])
    with pytest.raises(ValueError,match='changed'): store.save(p)


def test_correction_blocks_original_approval(store):
    p=payload(store); c=store.index[p['id']]['candidate']; state=store.state()
    store.save_correction(dict(id=p['id'],candidate_digest=p['candidate_digest'],correction_revision=state['correction_revision'],question=c['question'],notes='Needs independent revalidation'))
    store.preview(p['id'])
    with pytest.raises(ValueError,match='Correction proposal'): store.save(p)
    assert store.state()['counts']['approved']==0
