"""Additive quality pilot; conservative heuristics are not scientific approval."""
import csv
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from hashlib import sha256
from . import bulk_pipeline as b
from . import input_metadata as im
from .candidate_validation import norm
from .unified_question import candidate
from .unified_source import textbook_source, validate_source
from .content_structuring import make_block_id, make_source_span
from .content_cleaning import clean_pages
from .hybrid_generation import Router, MODEL, DIGEST
from .unified_adapters import from_llm
from .generation_v12 import build_prompt
from .deterministic_generation import generate, UnsupportedRule
from .model_benchmark import digest, atomic_json

VERSION='2.0'
KINDS=b.KINDS
CONTEXT=re.compile(r'\b(?:passage|given (?:equation|data|figure|text|relation|statement)|this (?:equation|tissue|figure|relation|process|value|case)|above|below|as shown|mentioned|described)\b|આપેલ\s+(?:આકૃતિ|માહિતી|સમીકરણ)|ઉપરોક્ત|નીચેની આકૃતિ',re.I)
EDITORIAL=re.compile(r'\b(?:editorial committee|professor|lecturer|copyright|all rights reserved|reprint|acknowledg\w+|ISBN|HARDY\s+v|chapter objectives|in class XI|in this chapter|we shall|we have learnt)\b',re.I)
GUJ_CONTEXT=re.compile(r'^(?:આ|તે|તેઓ|અહીંયા|અહીં|આથી|તેથી|ઉપર|નીચે|અગાઉ|આપણે|પરંતુ|તેમજ)\s|આકૃતિ|કોયડો|સમીકરણ|ઉકેલ|ઉદાહરણ|સ્વાધ્યાય')
TITLES={
'Biology':['Sexual Reproduction in Flowering Plants','Human Reproduction','Reproductive Health','Principles of Inheritance and Variation','Molecular Basis of Inheritance','Evolution','Human Health and Disease','Microbes in Human Welfare','Biotechnology: Principles and Processes','Biotechnology and its Applications','Organisms and Populations','Ecosystem','Biodiversity and Conservation'],
'Chemistry':['Solutions','Electrochemistry','Chemical Kinetics','The d- and f-Block Elements','Coordination Compounds','Haloalkanes and Haloarenes','Alcohols, Phenols and Ethers','Aldehydes, Ketones and Carboxylic Acids','Amines','Biomolecules'],
'Mathematics':['Relations and Functions','Inverse Trigonometric Functions','Matrices','Determinants','Continuity and Differentiability','Application of Derivatives','Integrals','Application of Integrals','Differential Equations','Vector Algebra','Three Dimensional Geometry','Linear Programming','Probability'],
'Physics':['Electric Charges and Fields','Electrostatic Potential and Capacitance','Current Electricity','Moving Charges and Magnetism','Magnetism and Matter','Electromagnetic Induction','Alternating Current','Electromagnetic Waves','Ray Optics and Optical Instruments','Wave Optics','Dual Nature of Radiation and Matter','Atoms','Nuclei','Semiconductor Electronics']}

def source_reason(text,lang):
    t=norm(text)
    if EDITORIAL.search(t): return 'editorial_or_curriculum_meta'
    if CONTEXT.search(t) or b.START_CONTEXT.search(t) or (lang=='guj' and GUJ_CONTEXT.search(t)): return 'dependent_context'
    if re.search(r'[?\ufffd\ue000-\uf8ff\x00-\x08\x0b\x0c\x0e-\x1f]|\(cid:|\b(?:calculate|find the value|solve|prove that)\b',t,re.I): return 'exercise_or_corruption'
    if re.search(r'\b(?:solution|example)\s+\d|\(\d+\.\d+\)|[_=]|\|\s*\|',t,re.I): return 'notation_or_example_review'
    if lang=='guj':
        # Only prose for the OCR pilot: no numeric or symbolic claims.
        if re.search(r'[0-9\u0ae6-\u0aef]|[^\u0a80-\u0aff\s.,;:!?\u0964()\-–]',t): return 'ocr_mixed_notation_review'
    if len(t.split())<12 or len(t)>520: return 'length'
    return None


def page_key(p): return (p['source_filename'],p['source_sha256'],p['page_number'])


def make_source(p,a,z):
    span=make_source_span(p,a,z); cid='BULK-'+p['source_sha256']
    block=dict(block_id=make_block_id(cid,[span]),chapter_id=cid,source_spans=[span],text=p['cleaned_text'][a:z],content_type='unclassified',topic_id=None,topic_assignment_status='unresolved',classification_status='heuristic_draft',structuring_flags=['source_review_required'],inherited_quality_flags=p['quality_flags'],context_required=None,context_types=[],related_block_ids=[],review_status='pending',generation_eligibility='pending')
    return block,textbook_source(p,block,a,z)


def selective_pages(total,count):
    if total<1 or count<1: raise ValueError('Invalid page count')
    lo=min(total,max(1,int(total*.12))); hi=max(lo,int(total*.85)); n=min(count,hi-lo+1)
    return [lo+(hi-lo)*i//max(1,n-1) for i in range(n)]


def ocr_pages(root,base,out,count,min_conf=75):
    from .config import Settings
    from .ocr import TesserocrEngine
    from .extract import preprocess
    import pypdfium2 as pdfium
    if count<1 or not 0<=min_conf<=100: raise ValueError('Invalid OCR configuration')
    groups=defaultdict(list)
    for p in base['pages']:
        if p['language']=='guj': groups[(p['source_filename'],p['source_sha256'])].append(p)
    if not groups: return [],[]
    paths={}
    for path in Path(root).rglob('*'):
        if path.is_file() and path.suffix.lower()=='.pdf': paths.setdefault(path.name,[]).append(path)
    settings=Settings.load(); engine=TesserocrEngine(settings); recovered=[]; audit=[]
    try:
        for (name,sha),ps in sorted(groups.items()):
            matches=[p for p in paths.get(Path(name).name,[]) if b.file_hash(p)==sha]
            if len(matches)!=1: raise ValueError('Original PDF missing or ambiguous: '+name)
            path=matches[0]; meta=im.page_metadata(ps); doc=pdfium.PdfDocument(str(path))
            try:
                for n in selective_pages(len(doc),count):
                    cache=out/'ocr_cache'/sha/(str(n)+'.json'); cache.parent.mkdir(parents=True,exist_ok=True)
                    if cache.exists():
                        envelope=b.load(cache); row=envelope['data']
                        if envelope['digest']!=digest(row) or row['sha256']!=sha or row['page_number']!=n: raise ValueError('OCR cache mismatch')
                    else:
                        page=doc[n-1]
                        try:
                            bitmap=page.render(scale=300/72)
                            try: result=engine.ocr(preprocess(bitmap.to_pil()),'guj+eng')
                            finally: bitmap.close()
                        finally: page.close()
                        row=dict(source_filename=name,sha256=sha,page_number=n,language='guj',extraction_method=result.method,text=result.text,issues=[],ocr_confidence=float(result.confidence),ocr_languages='guj+eng',dpi=300)
                        atomic_json(cache,dict(data=row,digest=digest(row)))
                    conf=row['ocr_confidence']; letters=sum('\u0a80'<=c<='\u0aff' for c in row['text']); ok=conf>=min_conf and letters>=100 and not EDITORIAL.search(row['text'])
                    audit.append(dict(source_file=name,page=n,confidence=conf,gujarati_chars=letters,accepted_for_screening=ok))
                    if ok: recovered.extend(clean_pages([row],meta))
                    print('OCR',name,n,conf,'screen' if ok else 'defer',flush=True)
            finally: doc.close()
            if b.file_hash(path)!=sha: raise ValueError('PDF changed during OCR')
    finally: engine.close()
    return recovered,audit


def prepare(base,root,out,*,ocr_count=0,per_book=12):
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    cfg=dict(version=VERSION,code=b.file_hash(__file__),metadata_code=b.file_hash(im.__file__),bulk_code=b.file_hash(b.__file__),baseline=digest(base),ocr_count=ocr_count,per_book=per_book,root=str(Path(root).resolve()))
    plan=out/'prepare_plan.json'
    if plan.exists() and b.load(plan)!=cfg: raise ValueError('Preparation changed; use new directory')
    if per_book<1 or ocr_count<0: raise ValueError('Invalid preparation limits')
    atomic_json(plan,cfg)
    if (out/'prepared.json').exists():
        im.require_sources(b.prepared(out)['sources'],out)
        return b.load(out/'prepare_summary.json')
    recovered,audit=ocr_pages(root,base,out,ocr_count) if ocr_count else ([],[])
    page_map={page_key(p):p for p in base['pages']}
    for p in recovered:
        if page_key(p) not in page_map: raise ValueError('OCR page not in original inventory')
        page_map[page_key(p)]=p
    # Keep original blocks for baseline validation; reject conflicting replacements.
    blocks={x['block_id']:x for x in base['structured']['content_blocks']}; sources=[]; seen=set(); counts=Counter(); rejected=Counter(); hints={}
    # First use identical source spans where suitable, then broaden coverage.
    pools=defaultdict(list)
    for s in base['sources']:
        if s['language']=='eng': pools[(s['span']['source_filename'],s['span']['source_sha256'])].append((page_map[page_key(s['span'])],s['span']['start_offset'],s['span']['end_offset']))
    by_book=defaultdict(list)
    recovered_keys={page_key(p) for p in recovered}
    for p in page_map.values():
        if p['language']=='eng' or page_key(p) in recovered_keys: by_book[(p['source_filename'],p['source_sha256'])].append(p)
    for name,ps in by_book.items():
        for p in ps:
            for a,z in b.sentences(p): pools[name].append((p,a,z))
    for name,items in sorted(pools.items()):
        for p,a,z in items:
            if counts[name]>=per_book: break
            t=p['cleaned_text'][a:z]; key=(p['language'],norm(t))
            if key in seen: continue
            why=source_reason(t,p['language'])
            if why: rejected[why]+=1; continue
            block,s=make_source(p,a,z)
            if block['block_id'] in blocks and blocks[block['block_id']]!=block: raise ValueError('Block conflict')
            blocks[block['block_id']]=block; sources.append(s); seen.add(key); counts[name]+=1
            m=s['metadata']
            hints[s['source_id']]=dict(chapter_name_hint=im.chapter_hint(dict(m,language=s["language"]),TITLES),topic_hint=' '.join(norm(t).split()[:8]),status='unverified_hint')
    data=dict(pages=list(page_map.values()),structured=dict(content_blocks=list(blocks.values())),sources=sources)
    summary=dict(pages=len(data['pages']),ocr_pages_attempted=len(audit),ocr_pages_screenable=len(recovered),draft_passages=len(sources),by_language=dict(Counter(s['language'] for s in sources)),by_subject=dict(Counter(s['metadata']['subject'] for s in sources)),rejected_source_checks=dict(rejected),source_approved=0)
    atomic_json(out/'ocr_audit.json',audit); atomic_json(out/'metadata_hints.json',hints); atomic_json(out/'prepare_summary.json',summary)
    (out/'source_review_readable.txt').write_text('DRAFT - PDF REVIEW REQUIRED\n\n'+'\n\n'.join(f'{s["source_id"]} | {s["span"]["source_filename"]} | PDF page {s["span"]["page_number"]}\n{s["text"]}' for s in sources),encoding='utf-8')
    atomic_json(out/'prepared.json',dict(data=data,digest=digest(data)))
    im.require_sources(sources,out)
    return summary


def rule(source,kind,difficulty,marks):
    t=norm(source['text']); lang=source['language']; q=None; name=None
    if kind=='fill_blank':
        existing=b.cloze(source)
        if existing: return existing
        pattern=r'\b(?:is|are)\s+(?:called|known as|termed|defined as)\s+([A-Za-z][A-Za-z-]*(?: +[A-Za-z][A-Za-z-]*){0,3})\.$' if lang=='eng' else r'([\u0a80-\u0aff]+(?: +[\u0a80-\u0aff]+){0,2})\s+કહેવાય છે\.$'
        m=re.search(pattern,t)
        if m and len(m[1])>=4 and len(re.findall(re.escape(m[1]),t,re.I))==1 and not re.search(r'\b(?:the|a|an|this|that|it|them)\b',m[1],re.I):
            q=dict(question=t[:m.start(1)]+'____'+t[m.end(1):],answer=m[1],explanation=t,options=[]); name='definition_cloze_v2'
    coulomb=lang=='eng' and re.search(r'electrostatic force between two point\s+charges',t,re.I) and re.search(r'inversely\s+proportional to the square of the distance',t,re.I)
    if coulomb and kind=='numerical':
        q=dict(question='Two fixed point charges exert a force of 36 N on each other. If their separation is tripled without changing the charges or medium, calculate the new force magnitude.',answer='4 N',explanation='By Coulomb\'s inverse-square law, the new force is 36 N / 3² = 4 N.',options=[]); name='coulomb_ratio'
    if coulomb and kind=='true_false':
        false=int(source['source_id'][-1],16)%2==0
        q=dict(question='For fixed point charges in the same medium, doubling their separation '+('doubles the force magnitude.' if false else 'reduces the force magnitude to one quarter.'),answer='false' if false else 'true',explanation='Coulomb\'s law gives F proportional to 1/r², so doubling r gives F/4.',options=[]); name='coulomb_tf'
    if q: return candidate(source,q,kind,difficulty,marks,'deterministic',name+':2.0',[])
    try: return generate(source,kind,difficulty,marks)
    except UnsupportedRule: return None


def quality_flags(q,kind,lang):
    flags=[]; stem=q['question']; ans=q['answer']; exp=q['explanation']; opts=q['options']
    if CONTEXT.search(stem): flags.append('context_dependency_v2')
    if EDITORIAL.search(stem): flags.append('editorial_question')
    if any(re.search(r'[\ufffd\ue000-\uf8ff\x00-\x08\x0b\x0c\x0e-\x1f]',v) for v in [stem,ans,exp,*opts]): flags.append('corrupt_notation')
    if kind=='true_false' and (stem.rstrip().endswith('?') or re.match(r'^(?:calculate|explain|describe|find|what|which|how|why)\b',stem,re.I)): flags.append('not_declarative')
    if kind=='application' and lang=='eng' and not re.search(r'\b(?:if|suppose|imagine|consider|when|a student|a person|a farmer|a patient|a researcher|a solution|a sample|a device|a circuit|a plant|a cell|a charge)\b',stem,re.I): flags.append('application_scenario_missing')
    if kind=='long_answer' and len(ans.split())<12: flags.append('long_answer_too_short')
    if kind=='mcq':
        stripped=[re.sub(r'^\s*[A-Da-d][.)]\s*','',v).strip().casefold() for v in opts]
        if len(set(stripped))!=4: flags.append('duplicate_options')
        if any(re.search(r'\b(?:all|none) of the above\b',v,re.I) for v in opts): flags.append('all_none_options')
        hits=[v for v in stripped if len(v)>=5 and v in exp.casefold()]
        clean_ans=re.sub(r'^\s*[A-Da-d][.)]\s*','',ans).strip().casefold()
        if len(hits)==1 and hits[0]!=clean_ans: flags.append('answer_explanation_mismatch_suspected')
    if lang=='guj' and sum('\u0a80'<=c<='\u0aff' for c in stem)<5: flags.append('language_mismatch')
    return flags


def request_plan(data,kinds):
    if not kinds or len(set(kinds))!=len(kinds) or any(k not in KINDS for k in kinds): raise ValueError('Invalid types')
    groups=defaultdict(list)
    for s in data['sources']: groups[(s['language'],s['metadata']['subject'])].append(s)
    order=[g[i] for i in range(max((len(g) for g in groups.values()),default=0)) for g in groups.values() if i<len(g)]
    req=[]; per_group=Counter()
    for s in order:
        group=(s['language'],s['metadata']['subject']); i=per_group[group]; per_group[group]+=1
        normal=[k for k in kinds if k not in ('fill_blank','numerical')]
        chosen=[normal[i%len(normal)]] if normal else []
        for k in ('fill_blank','numerical'):
            if k in kinds and rule(s,k,'medium' if k=='numerical' else 'easy',3 if k=='numerical' else 1): chosen.append(k)
        for k in chosen: req.append(dict(source=s,kind=k,difficulty='medium' if k in ('long_answer','application','numerical') else 'easy',marks=3 if k in ('long_answer','numerical') else 2 if k=='application' else 1))
    return req


class QualityRouter(Router):
    def route(self,source,kind,difficulty,marks,*,conceptual_application=False):
        validate_source(source)
        record=rule(source,kind,difficulty,marks)
        if record: return dict(status='candidate',record=record)
        if kind in ('fill_blank','numerical'): return dict(status='unsupported',reason='No exact rule')
        case=dict(source_text=source['text'],language=source['language'],question_type=kind,difficulty=difficulty,marks=marks)
        target='false' if int(source['source_id'][-1],16)%2==0 else 'true'
        extra={'mcq':'Give four mutually exclusive options, no labels or all/none options. Check the selected index against the explanation.', 'short_answer':'Ask one precise subject fact, not what a passage says.', 'long_answer':'Ask for reasoning or multiple distinct points; answer fully for three marks.', 'application':'Create a concrete new scenario with all needed information. Apply the source concept, not merely name or repeat it.', 'true_false':f'Write a declarative statement with intended answer {target}; if false, change one factual claim and explain the correction.'}[kind]
        prompt=build_prompt(case)+'\nRequirements: No references to a passage, missing diagram, undefined variables or textbook editorial details. No invented values, equations or units. '+extra+' Use plain Unicode mathematical symbols, not unescaped LaTeX control sequences. Return only the requested JSON.'
        try:
            identity=self.client.identity(MODEL)
            if identity['model']!=MODEL or identity['digest']!=DIGEST or identity['think'] is not False or (self.identity is not None and identity!=self.identity): raise ValueError('Model identity mismatch')
            self.identity=identity; result=self.client.generate(identity,prompt,kind)
            if any(a.get('error_code')=='transport' for a in result['attempts']): self.paused=True
            if self.paused or result['technical_status']!='passed': return dict(status='failed',result=result)
            record=from_llm(source,result,kind,difficulty,marks,version='2.0-quality-prompt')
            flags=quality_flags(record['question'],kind,source['language'])
            if kind=='true_false' and record['question']['answer']!=target: flags.append('tf_target_mismatch')
            if flags: return dict(status='failed',quality_rejected=True,quality_flags=flags,rejected_candidate=record,result=result)
            return dict(status='candidate',record=record,result=result)
        except (OSError,ValueError,KeyError,TypeError) as e:
            self.paused=True; return dict(status='failed',reason=str(e))


def audit_csv(path,out):
    rows=list(csv.DictReader(Path(path).open(encoding='utf-8-sig',newline=''))); out=Path(out); out.mkdir(parents=True,exist_ok=False)
    seen=set(); report=[]
    for i,r in enumerate(rows,1):
        kind=r['question_type']; opts=[]
        if kind=='mcq':
            try: opts=json.loads(r['options'])
            except (ValueError,TypeError): opts=[re.sub(r'^\s*[A-D][.)]\s*','',v) for v in r['options'].splitlines()]
        q=dict(question=r['question'],answer=r['answer'],explanation=r['explanation'],options=opts)
        flags=quality_flags(q,kind,r['language']); key=(r['language'],norm(r['question']))
        if key in seen: flags.append('repeated_exact_stem')
        seen.add(key)
        if r['status']=='rejected': flags.append('previously_rejected')
        if r.get('flags'): flags.append('v1_review_flags')
        report.append(dict(number=i,candidate_id=r['candidate_id'],subject=r['subject'],kind=kind,flags=flags,priority='repair_or_defer' if flags else 'review_first',question=r['question'],answer=r['answer'],source_file=r['source_file'],page=r['page']))
    report.sort(key=lambda x:(x['priority']!='review_first',x['number']))
    summary=dict(total=len(rows),by_subject=dict(Counter(r['subject'] for r in rows)),by_type=dict(Counter(r['question_type'] for r in rows)),flags=dict(Counter(f for r in report for f in r['flags'])),review_first=sum(r['priority']=='review_first' for r in report),approved=0)
    atomic_json(out/'priority_review.json',report); atomic_json(out/'summary.json',summary)
    (out/'priority_review.txt').write_text('DRAFT TRIAGE - NOT APPROVAL\n\n'+'\n\n'.join(f'{r["number"]} {r["candidate_id"]} | {r["priority"]} | {r["source_file"]} page {r["page"]}\n{r["question"]}\nAnswer: {r["answer"]}\nFlags: {", ".join(r["flags"])}' for r in report),encoding='utf-8'); return summary

def run(data,out,router,kinds,*,limit=None,resume_paused=False):
    if limit is not None and limit<1: raise ValueError('Invalid limit')
    from .reviewed_textbook import configuration
    req=request_plan(data,kinds)
    if not req: raise ValueError('No generation requests for selected sources/types')
    plan=dict(version=VERSION,implementation=b.file_hash(__file__),dataset=digest(data),configuration=configuration(router),requests=req)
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
        seen_stems=set()
        for (hist,) in db.execute("SELECT history FROM queue WHERE state='candidate'"):
            old=load_json(hist)[-1]['record']; seen_stems.add((old['language'],norm(old['question']['question'])))
        try:
            while limit is None or count<limit:
                db.execute('BEGIN IMMEDIATE'); row=db.execute("SELECT position,state,history,attempts FROM queue WHERE state IN ('pending','paused') ORDER BY CASE state WHEN 'paused' THEN 0 ELSE 1 END,position LIMIT 1").fetchone()
                if row is None or (row[1]=='paused' and not resume_paused): db.rollback(); break
                i,_,hist,attempts=row; r=req[i]
                result=router.route(**r,conceptual_application=r['kind']=='application')
                state='paused' if router.paused else result['status']
                if state not in ('candidate','failed','unsupported','paused'): raise ValueError('Invalid router state')
                if state=='candidate':
                    c=result['record']
                    if c['source']!=r['source'] or (c['question_type'],c['difficulty'],c['marks'])!=(r['kind'],r['difficulty'],r['marks']) or candidate(c['source'],c['question'],c['question_type'],c['difficulty'],c['marks'],c['engine'],c['engine_version'],c['history'])!=c: raise ValueError('Candidate integrity error')
                if state=='candidate':
                    key=(c['language'],norm(c['question']['question']))
                    if key in seen_stems:
                        result=dict(status='failed',quality_rejected=True,quality_flags=['repeated_exact_stem'],rejected_candidate=c,original_result=result); state='failed'
                    else: seen_stems.add(key)
                if state=='paused' and attempts+1>=2: state='exhausted'
                db.execute('UPDATE queue SET state=?,history=?,attempts=? WHERE position=?',(state,json.dumps(load_json(hist)+[result],ensure_ascii=False,allow_nan=False),attempts+1,i)); db.commit(); count+=1
                print(f'{i+1}/{len(req)} {r["source"]["language"]} {r["kind"]} {state}',flush=True)
                if router.paused: break
        except KeyboardInterrupt:
            db.rollback(); print('Interrupted: completed requests retained.',flush=True)
        db.execute('BEGIN IMMEDIATE'); rows=[dict(request_id=rid,state=state,history=load_json(hist),attempts=n) for rid,state,hist,n in db.execute('SELECT request_id,state,history,attempts FROM queue ORDER BY position')]
        summary=dict(total=len(req),processed_this_run=count,bank_eligible=0,**{s:sum(r['state']==s for r in rows) for s in ('pending','candidate','failed','unsupported','paused','exhausted')})
        summary['quality_rejected']=sum(r['state']=='failed' and r['history'][-1].get('quality_rejected',False) for r in rows)
        atomic_json(out/'results.json',rows); atomic_json(out/'summary.json',summary); atomic_json(out/'plan.json',plan); db.commit(); return summary
    finally: db.close()


def load_json(s): return b.load_json(s)

