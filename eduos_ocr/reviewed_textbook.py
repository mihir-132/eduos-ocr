"""Conservative textbook pilot; never approves sources or candidates."""
import hashlib
import json
import sqlite3
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from .model_benchmark import digest, atomic_json
from .unified_source import textbook_source
from .hybrid_generation import MODEL, DIGEST


def review_queue(pages, structured):
    index = {}
    for p in pages:
        key = (p['source_filename'], p['source_sha256'], p['page_number'])
        if key in index: raise ValueError('Duplicate page')
        index[key] = p
    items = []
    seen = set()
    for b in structured['content_blocks']:
        if b['block_id'] in seen: raise ValueError('Duplicate block')
        seen.add(b['block_id'])
        if b['content_type'] not in ('unclassified','explanatory_text','definition','explanation','concept_explanation','summary'): continue
        if len(b['source_spans']) != 1 or len(b['text']) < 40: continue
        s = b['source_spans'][0]
        p = index[(s['source_filename'],s['source_sha256'],s['page_number'])]
        source = textbook_source(p,b,s['start_offset'],s['end_offset'])
        items.append(dict(block=b,page=p,source=source))
    return items


def review_template(pages, structured):
    return dict(input_digest=digest([pages,structured]), decisions=[], candidates=[dict(block_id=i['block']['block_id'],page=i['page']['page_number'],start=i['source']['span']['start_offset'],end=i['source']['span']['end_offset'],text=i['source']['text'],block_flags=i['block']['structuring_flags'],page_flags=i['page']['quality_flags'],inherited_flags=i['block']['inherited_quality_flags'],context_required=i['block']['context_required']) for i in review_queue(pages,structured)])


def plan_reviewed(pages, structured, review, maximum=10):
    if type(maximum) is not int or not 1<=maximum<=10: raise ValueError('Invalid maximum')
    if review['input_digest'] != digest([pages,structured]): raise ValueError('Review inputs changed')
    index={i['block']['block_id']:i for i in review_queue(pages,structured)}
    requests=[]; seen=set()
    for d in review['decisions']:
        if d['decision'] != 'approved_for_draft': raise ValueError('Only explicit draft approvals accepted')
        if any(not isinstance(d[k],str) or not d[k].strip() for k in ('reviewer','evidence','topic')): raise ValueError('Missing review evidence')
        if d['checks'] != dict(pdf_compared=True,standalone=True,scientific_text_intact=True,explanatory=True,flags_resolved_for_span=True): raise ValueError('Incomplete review')
        i=index[d['block_id']]; source=textbook_source(i['page'],i['block'],d['start'],d['end'])
        if source['text']!=d['text'] or not 40<=len(source['text'])<=2000 or source['source_id'] in seen: raise ValueError('Invalid or duplicate passage')
        seen.add(source['source_id']); requests.append(dict(source=source,kind='short_answer',difficulty='easy',marks=1))
    if len(requests)>maximum: raise ValueError('Too many approvals')
    return requests,dict(selected=len(requests),review_digest=digest(review['decisions']))


def configuration(router):
    root=Path(__file__).parent
    names=('reviewed_textbook','textbook_integration','content_structuring','unified_source','unified_question','unified_adapters','hybrid_generation','deterministic_generation','generation_schema','generation_v12','client_v12','stream_v12','llm_client','llm_config','model_benchmark')
    return dict(model=MODEL,model_digest=DIGEST,settings=asdict(router.client.settings),files={n:hashlib.sha256((root/(n+'.py')).read_bytes()).hexdigest() for n in names})


def run_textbook(pages, structured, output, router, *, review, maximum=10, limit=None, resume_paused=False):
    if limit is not None and (type(limit) is not int or limit<1): raise ValueError('Invalid limit')
    requests,audit=plan_reviewed(pages,structured,review,maximum)
    plan=dict(version='1.0',inputs=digest([pages,structured,review['decisions']]),configuration=configuration(router),requests=requests)
    fingerprint=digest(plan)
    out=Path(output); out.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(out/'textbook.sqlite',timeout=0)
    try:
        db.execute('PRAGMA synchronous=FULL')
        db.execute('CREATE TABLE IF NOT EXISTS plan (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS queue (position INTEGER PRIMARY KEY, request_id TEXT UNIQUE, state TEXT, history TEXT, attempts INTEGER)')
        db.execute('BEGIN IMMEDIATE')
        saved=db.execute('SELECT body FROM plan WHERE id=1').fetchone()
        if saved is None:
            db.execute('INSERT INTO plan VALUES (1,?)',(json.dumps(plan,ensure_ascii=False),))
            db.executemany('INSERT INTO queue VALUES (?,?,?,?,?)',[(i,digest([fingerprint,r]),'pending','[]',0) for i,r in enumerate(requests)])
        elif json.loads(saved[0])!=plan: raise ValueError('Plan changed; use a new output directory')
        db.commit(); processed=0
        while limit is None or processed<limit:
            db.execute('BEGIN IMMEDIATE')
            if not resume_paused and db.execute("SELECT 1 FROM queue WHERE state='paused'").fetchone(): db.rollback(); break
            item=db.execute("SELECT position,request_id,history,attempts FROM queue WHERE state IN ('pending','paused') ORDER BY position LIMIT 1").fetchone()
            if item is None: db.rollback(); break
            i,rid,history,attempts=item
            row=router.route(**requests[i]); history=json.loads(history)+[row]
            state='paused' if router.paused else row['status']
            if state not in ('candidate','failed','unsupported','paused'): raise ValueError('Invalid state')
            if state=='candidate':
                c=row['record']
                if c['source']!=requests[i]['source'] or c['bank_eligible'] is not False or c['scientific_correctness_verified'] is not False or c['review_status']!='pending': raise ValueError('Invalid candidate')
            if state=='paused' and attempts+1>=2: state='exhausted'
            db.execute('UPDATE queue SET state=?,history=?,attempts=? WHERE position=?',(state,json.dumps(history,ensure_ascii=False,allow_nan=False),attempts+1,i)); db.commit(); processed+=1
            if router.paused or state=='paused': break
        db.execute('BEGIN IMMEDIATE')
        rows=db.execute('SELECT request_id,state,history,attempts FROM queue ORDER BY position').fetchall()
        summary=dict(total=len(rows),processed_this_run=processed,bank_eligible=0,**{s:sum(r[1]==s for r in rows) for s in ('pending','candidate','failed','unsupported','paused','exhausted')})
        atomic_json(out/'screening.json',audit); atomic_json(out/'plan.json',plan)
        atomic_json(out/'results.json',[dict(request_id=r[0],state=r[1],history=json.loads(r[2]),attempts=r[3]) for r in rows]); atomic_json(out/'summary.json',summary)
        db.commit(); return summary
    finally: db.close()
