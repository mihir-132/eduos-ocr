"""V2.5 metadata and empty-run regressions."""
import json
from pathlib import Path
import pytest
from eduos_ocr import input_metadata as im
from eduos_ocr import bulk_pipeline as b, bulk_quality_v2 as q

def declaration(**overrides):
    return dict(board='CBSE',standard=11,medium='English',language='eng',
                subject='Physics',chapter_number=1,chapter_name='Units and Measurement',
                **overrides)

def manifest(root, data):
    (root/im.MANIFEST).write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')

@pytest.mark.parametrize('name,chapter',[
    ('keph101.pdf',1),('keph107.pdf',7),('keph201.pdf',8),('keph207.pdf',14),
])
def test_class11(name,chapter):
    m=b.classify(name)
    assert m['standard']==11 and m['chapter_number']==chapter
    assert m['language']=='eng' and m['subject']=='Physics'
    assert im.chapter_hint(m,q.TITLES)==im.CLASS11_PHYSICS[chapter-1]

def test_legacy():
    assert b.classify('leph206.pdf')['chapter_number']==14
    assert b.classify('lech202.pdf')['standard']==12
    assert b.classify('lemh1a2.pdf') is None
    assert im.chapter_hint(b.classify('leph101.pdf'),q.TITLES)=='Electric Charges and Fields'

@pytest.mark.parametrize('name',['keph1a1.pdf','keph1an.pdf','keph1ps.pdf','keph2an.pdf','keph2ps.pdf'])
def test_supplement(name):
    assert b.classify(name) is None and im.supplementary(name)

@pytest.mark.parametrize('standard',[9,10,11,12])
def test_gujarati_filename(standard):
    m=b.classify(f'Std-{standard}_Physics Part-2_Gujaratiedium.pdf')
    assert m['standard']==standard and m['language']=='guj'
    assert m['chapter_number'] is None and m['subject']=='Physics'

def test_manifest_inventory(tmp_path):
    for i,name in enumerate(['PHYSICS PART 1.pdf','keph1an.pdf','unknown.pdf','other.pdf']):
        (tmp_path/name).write_bytes(str(i).encode())
    custom=declaration(); custom.update(standard=10,chapter_number=2,chapter_name='Test title')
    manifest(tmp_path,{'PHYSICS PART 1.pdf':custom,'other.pdf':{'role':'supplement'}})
    rows={r['file']:r for r in b.inventory(tmp_path)}
    assert rows['PHYSICS PART 1.pdf']['status']=='selected'
    assert rows['PHYSICS PART 1.pdf']['metadata']['standard']==10
    assert rows['PHYSICS PART 1.pdf']['metadata']['metadata_status']=='user_declared_pending_verification'
    assert rows['unknown.pdf']['status']=='excluded_filename'
    assert rows['keph1an.pdf']['status']==rows['other.pdf']['status']=='excluded_supplement'

@pytest.mark.parametrize('edit',[{'standard':8},{'standard':True},{'language':'guj'},{'chapter_number':0},{'role':'other'}])
def test_bad_manifest(tmp_path,edit):
    p=tmp_path/'a.pdf'; p.write_bytes(b'a')
    d=declaration(); d.update(edit)
    manifest(tmp_path,{'a.pdf':d})
    with pytest.raises(ValueError): im.read_manifest(tmp_path)

def test_manifest_missing_path(tmp_path):
    manifest(tmp_path,{'missing.pdf':declaration()})
    with pytest.raises(ValueError): im.read_manifest(tmp_path)

def test_duplicate_manifest_key(tmp_path):
    (tmp_path/im.MANIFEST).write_text('{"a.pdf":{},"a.pdf":{}}',encoding='utf-8')
    with pytest.raises(ValueError,match='Duplicate'): im.read_manifest(tmp_path)

def test_unknown_not_guessed():
    assert b.classify('PHYSICS PART 1.pdf') is None
    assert b.classify('keph108.pdf') is None

def test_metadata_not_reclassified():
    m=declaration(); m.update(language='guj',medium='Gujarati',standard=10,board='GSHSEB')
    assert im.page_metadata([m,m])==m
    assert im.chapter_hint(m,q.TITLES)=='Units and Measurement'
    with pytest.raises(ValueError): im.page_metadata([m,{**m,'standard':11}])

def test_empty_preparation(tmp_path):
    inp=tmp_path/'input'; inp.mkdir(); (inp/'unknown.pdf').write_bytes(b'fixture')
    out=tmp_path/'out'
    with pytest.raises(ValueError,match='No usable source passages'): b.prepare(inp,out)
    assert b.load(out/'prepare_summary.json')['pages']==0
    assert b.load(out/'inventory.json')[0]['status']=='excluded_filename'
    with pytest.raises(ValueError): b.prepared(out)

def test_empty_requests(tmp_path):
    d=dict(pages=[],sources=[],structured=dict(content_blocks=[]))
    with pytest.raises(ValueError,match='No generation requests'): b.run(d,tmp_path/'v1',None,('mcq',))
    with pytest.raises(ValueError,match='No generation requests'): q.run(d,tmp_path/'v2',None,('mcq',))

def test_gujarati_baseline_without_passages(tmp_path,monkeypatch):
    inp=tmp_path/'input'; inp.mkdir()
    p=inp/'Std-11_Physics Part-2_Gujarati.pdf'; p.write_bytes(b'fixture')
    def fake_extract(args,**kwargs):
        folder=Path(args[args.index('--output')+1])
        b.atomic_json(folder/'pages.json',[dict(source_filename=p.name,sha256=b.file_hash(p),
            page_number=1,language='guj',extraction_method='none',text='',issues=[])])
        from types import SimpleNamespace
        return SimpleNamespace(returncode=0,stdout='',stderr='')
    monkeypatch.setattr(b.subprocess,'run',fake_extract)
    out=tmp_path/'base'
    assert b.prepare(inp,out)['pages']==1
    assert b.prepared(out)['sources']==[]   # V2 OCR still needs this baseline.

def test_standard11_prepare_and_v2_title(tmp_path,monkeypatch):
    inp=tmp_path/'input'; inp.mkdir(); p=inp/'keph101.pdf'; p.write_bytes(b'fixture')
    def fake_extract(args,**kwargs):
        from types import SimpleNamespace
        folder=Path(args[args.index('--output')+1])
        b.atomic_json(folder/'pages.json',[dict(source_filename=p.name,sha256=b.file_hash(p),
            page_number=1,language='eng',extraction_method='pypdf',issues=[],
            text='Introduction. The units for the fundamental or base quantities are called fundamental or base units and are used to express measurements.')])
        return SimpleNamespace(returncode=0,stdout='',stderr='')
    monkeypatch.setattr(b.subprocess,'run',fake_extract)
    v1=tmp_path/'v1'; v2=tmp_path/'v2'
    assert b.prepare(inp,v1)['draft_passages']>=1
    assert q.prepare(b.prepared(v1),inp,v2,per_book=12)['draft_passages']>=1
    assert all(x['chapter_name_hint']=='Units and Measurement' for x in b.load(v2/'metadata_hints.json').values())
