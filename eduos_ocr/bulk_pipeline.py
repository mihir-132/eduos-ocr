"""Multi-textbook draft generation. All new sources and questions require review."""
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from difflib import SequenceMatcher
from .model_benchmark import digest, atomic_json
from .generation_schema import strict_json
from .content_structuring import make_block_id, make_source_span
from .content_cleaning import clean_pages
from . import input_metadata as im
from .unified_source import textbook_source
from .unified_question import candidate
from .candidate_validation import screen, review_template, approved, norm, extract

VERSION = '1.0'
SUBJECTS = {'bo':'Biology','ch':'Chemistry','mh':'Mathematics','ph':'Physics'}
GUJARATI_BIOLOGY = 'std-12-biology-june-2024.pdf'
KINDS = ('mcq','short_answer','fill_blank','true_false','long_answer','application','numerical')
CRITICAL = {'private_use_symbol','unexpected_control_character','replacement_character','empty_cleaned_text','repeated_text_artifact','split_hybridisation_notation','ambiguous_ligature_or_reaction_symbol'}
CONTEXT = re.compile(r'\b(?:figure|fig\.|table|as shown|given below|following|above|below|example|exercise|solution|answer|diagram|illustrat\w*)\b|[?]|(?:\u0a86\u0a95\u0ac3\u0aa4\u0abf|\u0a95\u0acb\u0ab7\u0acd\u0a9f\u0a95|\u0a89\u0aa6\u0abe\u0ab9\u0ab0\u0aa3|\u0ab8\u0acd\u0ab5\u0abe\u0aa7\u0acd\u0aaf\u0abe\u0aaf)',re.I)
START_CONTEXT = re.compile(r'^(?:it|they|these|those|this|that|such|thus|therefore|however|hence|also|and|but|which|where|when|if)\b',re.I)
STOP = re.compile(r'(?im)^\s*(?:exercises|intext questions|answers to exercises|summary|questions for practice)\s*$')


def load(path):
    return strict_json(Path(path).read_text(encoding='utf-8-sig'))


def file_hash(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()


def _classify_legacy(name):
    n=Path(name).name.lower()
    if n==GUJARATI_BIOLOGY:
        subject='Biology'; part=None
    elif n.endswith('.pdf') and 'gujarati' in n and re.match(r'std[-_ ]*12',n):
        subject=next((v for k,v in [('chemistry','Chemistry'),('physics','Physics'),('maths','Mathematics'),('mathematics','Mathematics'),('biology','Biology')] if k in n),None)
        if subject is None: return None
        m=re.search(r'part[-_ ]*([12])',n); part=int(m[1]) if m else None
    else:
        m=re.fullmatch(r'le(bo|ch|mh|ph)([12])([0-9]{2})\.pdf',n)
        if not m: return None
        code,part,index=m.groups(); part=int(part); index=int(index)
        ranges={'bo':{1:13},'ch':{1:5,2:5},'mh':{1:6,2:7},'ph':{1:8,2:6}}
        if not 1<=index<=ranges[code].get(part,0): return None
        chapter=index+(ranges[code][1] if part==2 else 0)
        return dict(board='CBSE',standard=12,medium='English',language='eng',subject=SUBJECTS[code],chapter_number=chapter,chapter_name=f'Chapter {chapter} (title pending verification)',part=part,metadata_status='filename_inferred')
    return dict(board='GSHSEB',standard=12,medium='Gujarati',language='guj',subject=subject,chapter_number=None,chapter_name='Unresolved chapter (whole textbook)',part=part,metadata_status='subject_and_medium_classified_chapter_unresolved')


def classify(name):
    return _classify_legacy(name) or im.infer_new(name)


def inventory(root):
    root=Path(root); rows=[]; seen={}; declared=im.read_manifest(root)
    for p in sorted(root.rglob('*')):
        if not p.is_file() or p.suffix.lower()!='.pdf': continue
        sha=file_hash(p); rel=p.relative_to(root).as_posix()
        meta=declared[rel] if rel in declared else classify(p.name)
        state='selected' if meta else ('excluded_supplement' if rel in declared or im.supplementary(p.name) else 'excluded_filename')
        if meta and sha in seen: state='duplicate_source'
        if state=='selected': seen[sha]=rel
        rows.append(dict(file=rel,sha256=sha,metadata=meta,status=state,duplicate_of=seen.get(sha) if state=='duplicate_source' else None))
    return rows


def sentences(page):
    """Extract exact single-page sentences; heuristic screening, never source approval."""
    if CRITICAL.intersection(page['quality_flags']): return []
    text=page['cleaned_text']; end_limit=STOP.search(text)
    if end_limit: text=text[:end_limit.start()]
    lang=page['language']; output=[]
    # A sentence must end in punctuation; discard the first potentially continued fragment.
    start=0
    for i,m in enumerate(re.finditer(r'[.!\u0964](?=\s|$)',text)):
        end=m.end(); a=start; start=end
        while a<end and text[a].isspace(): a+=1
        s=text[a:end]; flat=norm(s)
        if i==0 or not 90<=len(flat)<=520 or len(s)>1000 or len(flat.split())<12: continue
        if CONTEXT.search(flat) or START_CONTEXT.search(flat) or re.match(r'^(?:For this|In this|For these|In such|As discussed|As mentioned)\b',flat,re.I) or '_' in s or re.search(r'\n\s*\n|\(cid:|\b(?:Reprint|Copyright)\b',s): continue
        if not s[0].isalpha() or (lang=='eng' and not s[0].isupper()): continue
        if lang=='guj' and not '\u0a80'<=s[0]<='\u0aff': continue
        letters=[c for c in s if c.isalpha()]
        good=sum(('a'<=c.lower()<='z') if lang=='eng' else ('\u0a80'<=c<='\u0aff') for c in letters)
        if not letters or good/len(letters)<.75: continue
        if any(c in s for c in '\ufffd\ufb01'): continue
        if sum(bool(re.fullmatch(r'[A-Z0-9()+-]{1,8}',line.strip())) for line in s.splitlines())>=2: continue
        if re.search(r'(?i)\b(?:common name|IUPAC name)\b.{0,80}\b(?:common name|IUPAC name)\b',flat): continue
        output.append((a,end))
    return output


def select_blocks(pages, maximum):
    by_page=[]
    for p in pages:
        spans=sentences(p)
        if spans: by_page.append((p,spans))
    # Sample across the whole book, not just its first pages.
    if len(by_page)>maximum:
        by_page=[by_page[i*len(by_page)//maximum] for i in range(maximum)]
    blocks=[]; sources=[]; seen=set()
    for depth in range(max((len(s) for _,s in by_page),default=0)):
        for p,spans in by_page:
            if depth>=len(spans): continue
            a,b=spans[depth]; text=p['cleaned_text'][a:b]; key=norm(text)
            if key in seen: continue
            seen.add(key); span=make_source_span(p,a,b)
            chapter_id='BULK-'+p['source_sha256']
            block=dict(block_id=make_block_id(chapter_id,[span]),chapter_id=chapter_id,source_spans=[span],text=text,content_type='unclassified',topic_id=None,topic_assignment_status='unresolved',classification_status='heuristic_draft',structuring_flags=['source_review_required'],inherited_quality_flags=p['quality_flags'],context_required=None,context_types=[],related_block_ids=[],review_status='pending',generation_eligibility='pending')
            blocks.append(block); sources.append(textbook_source(p,block,a,b))
            if len(blocks)>=maximum: return blocks,sources
    return blocks,sources


def prepare(root,out,*,per_book=8,guj_per_book=24,ocr_mode='never',languages=('eng','guj'),skip_existing_pilot=False):
    if min(per_book,guj_per_book)<1: raise ValueError('Positive source limits required')
    root=Path(root).resolve(); out=Path(out); out.mkdir(parents=True,exist_ok=True)
    rows=inventory(root)
    if skip_existing_pilot:
        from .content_structuring import PILOT_SOURCE_SHA256
        for r in rows:
            if r['sha256']==PILOT_SOURCE_SHA256 and r['status']=='selected': r['status']='existing_pilot'
    config=dict(version=VERSION,implementation=file_hash(__file__),metadata_implementation=file_hash(im.__file__),inventory=rows,per_book=per_book,guj_per_book=guj_per_book,ocr_mode=ocr_mode,languages=list(languages),skip_existing_pilot=skip_existing_pilot)
    plan=out/'prepare_plan.json'
    if plan.exists() and load(plan)!=config: raise ValueError('Preparation inputs changed; use a new output directory')
    if not plan.exists(): atomic_json(plan,config)
    pages=[]; blocks=[]; sources=[]; audit=[]
    for r in rows:
        item=dict(file=r['file'],status=r['status'],sha256=r['sha256'],metadata=r['metadata'])
        if r['status']!='selected' or r['metadata']['language'] not in languages:
            if r['status']=='selected': item['status']='language_deferred'
            audit.append(item); continue
        meta=r['metadata']; book=out/'books'/r['sha256']; book.mkdir(parents=True,exist_ok=True); cache=book/'bundle.json'
        try:
            if cache.exists():
                bundle=load(cache)
                if bundle['digest']!=digest(bundle['data']): raise ValueError('Cached bundle digest mismatch')
                data=bundle['data']
            else:
                pdf=root/r['file']
                if file_hash(pdf)!=r['sha256']: raise ValueError('Source changed before extraction')
                proc=subprocess.run([sys.executable,'-X','utf8','-m','eduos_ocr','extract','--input',str(pdf),'--output',str(book),'--language',meta['language'],'--ocr-mode',ocr_mode,'--ocr-backend','auto','--dpi','300'],capture_output=True,text=True,encoding='utf-8',errors='replace')
                (book/'extract.log').write_text(proc.stdout+'\n'+proc.stderr,encoding='utf-8')
                if proc.returncode: raise ValueError('Extraction failed; see extract.log')
                raw=load(book/'pages.json')
                if not raw or any(p['sha256']!=r['sha256'] or p['language']!=meta['language'] for p in raw): raise ValueError('Unexpected extracted identity or language')
                if file_hash(pdf)!=r['sha256']: raise ValueError('Source changed during extraction')
                cleaned=clean_pages(raw,meta)
                bs,ss=select_blocks(cleaned,per_book if meta['language']=='eng' else guj_per_book)
                data=dict(pages=cleaned,blocks=bs,sources=ss)
                atomic_json(cache,dict(data=data,digest=digest(data)))
            pages.extend(data['pages']); blocks.extend(data['blocks']); sources.extend(data['sources'])
            item.update(status='prepared',pages=len(data['pages']),passages=len(data['sources']),flagged_pages=sum(bool(p['quality_flags']) for p in data['pages']))
        except (OSError,ValueError,KeyError,TypeError) as e:
            item.update(status='failed',error=str(e))
        audit.append(item); print(item['status'],r['file'],item.get('passages',0),flush=True)
        atomic_json(out/'inventory.json',audit)
    atomic_json(out/'inventory.json',audit)
    dataset=dict(pages=pages,structured=dict(content_blocks=blocks),sources=sources)
    atomic_json(out/'prepared.json',dict(data=dataset,digest=digest(dataset)))
    summary=dict(files=len(rows),statuses=dict(Counter(a['status'] for a in audit)),pages=len(pages),draft_passages=len(sources),by_language=dict(Counter(s['language'] for s in sources)),by_subject=dict(Counter(s['metadata']['subject'] for s in sources)),source_approved=0)
    atomic_json(out/'prepare_summary.json',summary)
    (out/'source_review_readable.txt').write_text('DRAFT SOURCE PASSAGES - PDF COMPARISON REQUIRED\n\n'+'\n\n'.join(f'{i}. {s["span"]["source_filename"]} | PDF page {s["span"]["page_number"]} | {s["metadata"]["subject"]} | {s["source_id"]}\n{s["text"]}' for i,s in enumerate(sources,1)),encoding='utf-8')
    if not pages: im.require_sources([],out)
    if not sources: print('No V1 passages; run V2 preparation for selective Gujarati OCR if applicable.',flush=True)
    return summary


def prepared(path):
    obj=load(Path(path)/'prepared.json'); d=obj['data']
    if obj['digest']!=digest(d): raise ValueError('Prepared dataset changed')
    if not d['pages']: im.require_sources([],path)
    return d


def cloze(source):
    """Only explicit definition endings, without inventing words or altering formulas."""
    if source['language']!='eng': return None
    s=source['text']; m=re.search(r'\b(?:is|are)\s+(?:called|termed|known as)\s+(?P<a>[A-Za-z][A-Za-z-]*(?:[ \t]+[A-Za-z][A-Za-z-]*){0,3})\.$',s)
    if not m: return None
    a=m['a']; start=m.start('a'); end=m.end('a')
    if len(a)<4 or re.search(r'\b(?:the|a|an|this|that|these|those|it|them)\b',a,re.I) or len(re.findall(re.escape(a),s,re.I))!=1: return None
    q=dict(question=s[:start]+'____'+s[end:],answer=a,explanation=s,options=[])
    return candidate(source,q,'fill_blank','easy',1,'deterministic','definition_cloze:1.0',[])


def request_plan(data,kinds):
    if not kinds or len(set(kinds))!=len(kinds) or any(k not in KINDS for k in kinds): raise ValueError('Invalid question types')
    groups=defaultdict(list)
    for s in data['sources']: groups[(s['language'],s['metadata']['subject'])].append(s)
    ordered=[g[i] for i in range(max((len(g) for g in groups.values()),default=0)) for g in groups.values() if i<len(g)]
    return [dict(source=s,kind=k,difficulty='medium' if k in ('long_answer','application','numerical') else 'easy',marks=3 if k in ('long_answer','numerical') else 2 if k=='application' else 1) for s in ordered for k in kinds if k!='fill_blank' or cloze(s) is not None]


def run(data,out,router,kinds,*,limit=None,resume_paused=False):
    if limit is not None and limit<1: raise ValueError('Invalid limit')
    from .reviewed_textbook import configuration
    req=request_plan(data,kinds)
    if not req: raise ValueError('No generation requests for selected sources/types')
    plan=dict(version=VERSION,implementation=file_hash(__file__),dataset=digest(data),configuration=configuration(router),requests=req)
    fingerprint=digest(plan); expected=[(i,digest([fingerprint,r])) for i,r in enumerate(req)]
    out=Path(out); out.mkdir(parents=True,exist_ok=True); db=sqlite3.connect(out/'bulk.sqlite',timeout=0)
    try:
        db.execute('PRAGMA synchronous=FULL'); db.execute('CREATE TABLE IF NOT EXISTS plan (id INTEGER PRIMARY KEY CHECK(id=1),body TEXT NOT NULL)'); db.execute('CREATE TABLE IF NOT EXISTS queue (position INTEGER PRIMARY KEY,request_id TEXT UNIQUE,state TEXT,history TEXT,attempts INTEGER)'); db.execute('BEGIN IMMEDIATE')
        old=db.execute('SELECT body FROM plan WHERE id=1').fetchone()
        if old is None:
            db.execute('INSERT INTO plan VALUES(1,?)',(json.dumps(plan,ensure_ascii=False),)); db.executemany('INSERT INTO queue VALUES(?,?,\'pending\',\'[]\',0)',expected)
        elif load_json(old[0])!=plan: raise ValueError('Generation plan changed; use new output')
        if db.execute('SELECT position,request_id FROM queue ORDER BY position').fetchall()!=expected: raise ValueError('Queue identity mismatch')
        db.commit(); count=0
        try:
            while limit is None or count<limit:
                db.execute('BEGIN IMMEDIATE'); row=db.execute("SELECT position,state,history,attempts FROM queue WHERE state IN ('pending','paused') ORDER BY CASE state WHEN 'paused' THEN 0 ELSE 1 END,position LIMIT 1").fetchone()
                if row is None or (row[1]=='paused' and not resume_paused): db.rollback(); break
                i,_,hist,attempts=row; r=req[i]
                if r['kind']=='fill_blank': result=dict(status='candidate',record=cloze(r['source']))
                else: result=router.route(**r,conceptual_application=r['kind']=='application')
                state='paused' if router.paused else result['status']
                if state not in ('candidate','failed','unsupported','paused'): raise ValueError('Invalid router state')
                if state=='candidate':
                    c=result['record']
                    if c['source']!=r['source'] or (c['question_type'],c['difficulty'],c['marks'])!=(r['kind'],r['difficulty'],r['marks']) or candidate(c['source'],c['question'],c['question_type'],c['difficulty'],c['marks'],c['engine'],c['engine_version'],c['history'])!=c: raise ValueError('Candidate integrity error')
                if state=='paused' and attempts+1>=2: state='exhausted'
                db.execute('UPDATE queue SET state=?,history=?,attempts=? WHERE position=?',(state,json.dumps(load_json(hist)+[result],ensure_ascii=False,allow_nan=False),attempts+1,i)); db.commit(); count+=1
                print(f'{i+1}/{len(req)} {r["source"]["language"]} {r["kind"]} {state}',flush=True)
                if router.paused: break
        except KeyboardInterrupt:
            db.rollback(); print('Interrupted: completed requests retained.',flush=True)
        db.execute('BEGIN IMMEDIATE'); rows=[dict(request_id=rid,state=state,history=load_json(hist),attempts=n) for rid,state,hist,n in db.execute('SELECT request_id,state,history,attempts FROM queue ORDER BY position')]
        summary=dict(total=len(req),processed_this_run=count,bank_eligible=0,**{s:sum(r['state']==s for r in rows) for s in ('pending','candidate','failed','unsupported','paused','exhausted')})
        atomic_json(out/'results.json',rows); atomic_json(out/'summary.json',summary); atomic_json(out/'plan.json',plan); db.commit(); return summary
    finally: db.close()


def load_json(s): return strict_json(s)


def validate(data,records,out,decisions=None,prior=None):
    """Screen actual candidates; no benchmark data admitted to the textbook bank."""
    out=Path(out)
    if out.exists(): raise ValueError('Validation output already exists; use a new directory')
    pages=data['pages']; blocks=data['structured']['content_blocks']; records=list(records)
    if prior:
        # Imported candidates are revalidated against their original page/block references.
        pp,pb,pr=prior; keys=lambda p:(p['source_filename'],p['source_sha256'],p['page_number'])
        pi={keys(p):p for p in pages}; bi={b['block_id']:b for b in blocks}
        for p in pp:
            if keys(p) in pi and pi[keys(p)]!=p: raise ValueError('Conflicting prior page record')
            pi[keys(p)]=p
        for b in pb['content_blocks']:
            if b['block_id'] in bi and bi[b['block_id']]!=b: raise ValueError('Conflicting prior block record')
            bi[b['block_id']]=b
        pages=list(pi.values()); blocks=list(bi.values()); records=pr+records
    groups=defaultdict(list); ids={}
    for c in records:
        if c['source']['source_kind']!='textbook': continue
        if c['candidate_id'] in ids:
            if ids[c['candidate_id']]!=c: raise ValueError('Conflicting candidate identity')
            continue
        ids[c['candidate_id']]=c; groups[c['source']['span']['source_sha256']].append(c)
    results=[]; seen=defaultdict(list)
    for sha,cs in groups.items():
        ps=[p for p in pages if p['source_sha256']==sha]; bs=[b for b in blocks if b['source_spans'][0]['source_sha256']==sha]
        for r in screen(cs,[],ps,dict(content_blocks=bs)):
            c=r['candidate']; stem=norm(c['question']['question']); key=c['language']; tokens=set(stem.casefold().split())
            if not r['errors']:
                for old,other,ot in seen[key]:
                    if stem==old: kind='exact_stem'
                    elif len(tokens&ot)/max(1,len(tokens|ot))>=.65 and SequenceMatcher(None,stem,old,autojunk=False).ratio()>=.85: kind='near_text'
                    else: continue
                    if not any(d['candidate_id']==other for d in r['duplicates']): r['duplicates'].append(dict(candidate_id=other,kind=kind))
                if r['duplicates'] and 'duplicate_review' not in r['flags']: r['flags'].append('duplicate_review')
                seen[key].append((stem,c['candidate_id'],tokens))
            results.append(r)
    reviews=review_template(results)
    for d in reviews: d.update(source_pdf_compared=False,chapter_number=None,chapter_name='',topic='',board_confirmed=False)
    if decisions:
        for d in decisions:
            if d['decision']=='approved' and (d.get('source_pdf_compared') is not True or d.get('board_confirmed') is not True or type(d.get('chapter_number')) is not int or d['chapter_number']<1 or not all(isinstance(d.get(k),str) and d[k].strip() for k in ('chapter_name','topic'))): raise ValueError('Missing source or metadata verification')
    bank=approved(results,decisions or [])
    for b in bank:
        d=b['review']; b['verified_metadata']={**b['candidate']['source']['metadata'],**{k:d[k] for k in ('chapter_number','chapter_name','topic')}}
    if decisions:
        provided={d['candidate_id']:d for d in decisions}
        reviews=[provided.get(d['candidate_id'],d) for d in reviews]
    out.mkdir(parents=True,exist_ok=False)
    summary=dict(total=len(results),statuses=dict(Counter(r['status'] for r in results)),bank_eligible=len(bank),flags=dict(Counter(f for r in results for f in r['flags'])))
    for name,value in [('validation_results',results),('review_queue',reviews),('validated_question_bank',bank),('rejected_candidates',[r for r in results if r['errors']]),('validation_summary',summary),('validation_manifest',dict(version=VERSION,dataset=digest(data),records_digest=digest(records),results_digest=digest(results),review_digest=digest(decisions or [])))]: atomic_json(out/(name+'.json'),value)
    lines=[]
    for i,r in enumerate(results,1):
        c=r['candidate']; s=c['source']; q=c['question']; lines.extend([f'{i}. {c["candidate_id"]} | {s["span"]["source_filename"]} page {s["span"]["page_number"]} | {c["question_type"]}',f'QUESTION: {q["question"]}',f'OPTIONS: {" | ".join(q["options"])}',f'ANSWER: {q["answer"]}',f'EXPLANATION: {q["explanation"]}',f'SOURCE: {s["text"]}',f'FLAGS: {", ".join(r["flags"])}',f'ERRORS: {", ".join(r["errors"])}',''])
    (out/'review_readable.txt').write_text('\n'.join(lines),encoding='utf-8')
    from .bulk_exports import export_questions
    export_questions(results,out/'draft_exports'); export_questions(bank,out/'approved_exports',approved=True)
    return summary


def query(bank,subject=None,language=None,chapter=None,kind=None,limit=20):
    return [b for b in bank if b['bank_eligible'] is True and b['scientific_correctness_verified'] is True and (not subject or b['verified_metadata']['subject'].casefold()==subject.casefold()) and (not language or b['candidate']['language']==language) and (chapter is None or b['verified_metadata']['chapter_number']==chapter) and (not kind or b['candidate']['question_type']==kind)][:limit]
