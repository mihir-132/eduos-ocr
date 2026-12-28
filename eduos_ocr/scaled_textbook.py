"""Resumable generation from explicitly reviewed textbook passages only."""
import hashlib
import json
import sqlite3
from pathlib import Path
from collections import Counter
from .model_benchmark import digest, atomic_json
from .reviewed_textbook import plan_reviewed, configuration
from .unified_question import candidate

KINDS = {'mcq': ('easy', 1), 'fill_blank': ('easy', 1), 'true_false': ('easy', 1),
         'short_answer': ('easy', 1), 'long_answer': ('medium', 3), 'application': ('medium', 2)}


def build_requests(pages, structured, review, kinds, prior=()):
    if not kinds or len(set(kinds)) != len(kinds) or any(k not in KINDS for k in kinds):
        raise ValueError('Select distinct supported question types; numerical needs a verified rule')
    decisions = review['decisions']
    if not isinstance(decisions, list) or not decisions:
        raise ValueError('No explicitly reviewed passages')
    sources = {}
    # Preserve the existing review contract, including source digests and checks.
    for i in range(0, len(decisions), 10):
        requests, _ = plan_reviewed(pages, structured, {**review, 'decisions': decisions[i:i+10]})
        for r in requests:
            s = r['source']; sid = s['source_id']
            if sid in sources: raise ValueError('Duplicate reviewed source')
            sources[sid] = s
    used = set(); ids = set(); imported = []
    for r in prior:
        if r['state'] != 'candidate': continue
        row = r['history'][-1]; c = row['record']; s = c['source']
        if row['status'] != 'candidate' or sources.get(s['source_id']) != s:
            raise ValueError('Prior candidate not in reviewed sources')
        if candidate(s,c['question'],c['question_type'],c['difficulty'],c['marks'],c['engine'],c['engine_version'],c['history']) != c:
            raise ValueError('Prior candidate integrity failure')
        key = (s['source_id'], c['question_type'])
        if key in used or r['request_id'] in ids: raise ValueError('Duplicate prior request')
        used.add(key); ids.add(r['request_id']); imported.append(r)
    requests = []
    for s in sources.values():
        for kind in kinds:
            if (s['source_id'],kind) in used: continue
            difficulty, marks = KINDS[kind]
            requests.append(dict(source=s,kind=kind,difficulty=difficulty,marks=marks))
    return requests, imported, len(sources)


def run_scaled(pages, structured, review, kinds, prior, output, router, *, limit=None, resume_paused=False):
    if limit is not None and (type(limit) is not int or limit < 1): raise ValueError('Invalid limit')
    requests, imported, n = build_requests(pages,structured,review,kinds,prior)
    plan = dict(version='1.0', inputs=digest([pages,structured,review['decisions'],prior]),
                configuration=configuration(router), implementation=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), requests=requests, prior_digest=digest(imported))
    fingerprint = digest(plan)
    out=Path(output); out.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(out/'scaled.sqlite',timeout=0)
    try:
        db.execute('PRAGMA synchronous=FULL')
        db.execute('CREATE TABLE IF NOT EXISTS plan (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS queue (position INTEGER PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, state TEXT NOT NULL, history TEXT NOT NULL, attempts INTEGER NOT NULL)')
        expected=[(i,digest([fingerprint,r])) for i,r in enumerate(requests)]
        db.execute('BEGIN IMMEDIATE')
        saved=db.execute('SELECT body FROM plan WHERE id=1').fetchone()
        if saved is None:
            db.execute('INSERT INTO plan VALUES (1,?)',(json.dumps(plan,ensure_ascii=False),))
            db.executemany('INSERT INTO queue VALUES (?,?,?,?,?)',[(i,rid,'pending','[]',0) for i,rid in expected])
        elif json.loads(saved[0])!=plan: raise ValueError('Plan changed; use a new output directory')
        if db.execute('SELECT position,request_id FROM queue ORDER BY position').fetchall()!=expected:
            raise ValueError('Queue identity mismatch')
        db.commit(); processed=0
        try:
            while limit is None or processed<limit:
                db.execute('BEGIN IMMEDIATE')
                item=db.execute("SELECT position,request_id,state,history,attempts FROM queue WHERE state IN ('pending','paused') ORDER BY CASE state WHEN 'paused' THEN 0 ELSE 1 END, position LIMIT 1").fetchone()
                if item is None or (item[2]=='paused' and not resume_paused): db.rollback(); break
                i,rid,old,history,attempts=item
                r=requests[i]
                row=router.route(**r,conceptual_application=r['kind']=='application')
                state='paused' if router.paused else row['status']
                if state not in ('candidate','failed','unsupported','paused'): raise ValueError('Invalid router state')
                if state=='candidate':
                    c=row['record']
                    if c['source']!=r['source'] or (c['question_type'],c['difficulty'],c['marks'])!=(r['kind'],r['difficulty'],r['marks']): raise ValueError('Candidate request mismatch')
                    if candidate(c['source'],c['question'],c['question_type'],c['difficulty'],c['marks'],c['engine'],c['engine_version'],c['history'])!=c: raise ValueError('Candidate integrity failure')
                if state=='paused' and attempts+1>=2: state='exhausted'
                db.execute('UPDATE queue SET state=?,history=?,attempts=? WHERE position=?',(state,json.dumps(json.loads(history)+[row],ensure_ascii=False,allow_nan=False),attempts+1,i))
                db.commit(); processed+=1
                print(f'{i+1}/{len(requests)} {r["kind"]} {state}',flush=True)
                if router.paused or state=='paused': break
        except KeyboardInterrupt:
            db.rollback()
            print('Interrupted; committed requests preserved.',flush=True)
        db.execute('BEGIN IMMEDIATE')
        rows=[dict(request_id=rid,state=state,history=json.loads(history),attempts=attempts) for rid,state,history,attempts in db.execute('SELECT request_id,state,history,attempts FROM queue ORDER BY position')]
        summary=dict(reviewed_passages=n,new_requests=len(requests),imported_candidates=len(imported),processed_this_run=processed,bank_eligible=0,**{s:sum(r['state']==s for r in rows) for s in ('pending','candidate','failed','unsupported','paused','exhausted')})
        summary['total_candidates']=summary['candidate']+len(imported)
        atomic_json(out/'plan.json',plan); atomic_json(out/'results.json',imported+rows); atomic_json(out/'summary.json',summary)
        db.commit(); return summary
    finally: db.close()
