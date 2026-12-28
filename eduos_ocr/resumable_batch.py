"""Single-writer, transactional benchmark queue. Candidates remain unapproved."""
import json
import sqlite3
from pathlib import Path
from .model_benchmark import digest, atomic_json, validate_cases
from .unified_source import benchmark_source
from .hybrid_generation import MODEL, DIGEST


def run_batch(cases, output, router, *, resume_paused=False, limit=None):
    cases = validate_cases(cases)
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError('Invalid limit')
    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    plan = dict(version='1.0', model=MODEL, model_digest=DIGEST, cases=cases)
    fingerprint = digest(plan)
    db = sqlite3.connect(out / 'batch.sqlite', timeout=0)
    try:
        db.execute('PRAGMA synchronous=FULL')
        db.execute('CREATE TABLE IF NOT EXISTS plan (id INTEGER PRIMARY KEY CHECK(id=1), fingerprint TEXT, body TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS queue (position INTEGER PRIMARY KEY, request_id TEXT UNIQUE, state TEXT, result TEXT, attempts INTEGER DEFAULT 0)')
        db.execute('BEGIN IMMEDIATE')
        saved = db.execute('SELECT fingerprint,body FROM plan WHERE id=1').fetchone()
        if saved is None:
            db.execute('INSERT INTO plan VALUES (1,?,?)',(fingerprint,json.dumps(plan,ensure_ascii=False)))
            db.executemany('INSERT INTO queue(position,request_id,state) VALUES (?,?,?)',[(i,digest([fingerprint,c]),'pending') for i,c in enumerate(cases)])
        elif saved[0]!=fingerprint or json.loads(saved[1])!=plan:
            raise ValueError('Batch plan changed; use a new output directory')
        db.commit()
        processed=0
        while True:
            # Hold write reservation throughout generation; process death rolls back.
            db.execute('BEGIN IMMEDIATE')
            paused=db.execute("SELECT position FROM queue WHERE state='paused'").fetchone()
            if paused and not resume_paused:
                db.rollback(); break
            if limit is not None and processed>=limit:
                db.rollback(); break
            item=db.execute("SELECT position,request_id,attempts FROM queue WHERE state IN ('pending','paused') ORDER BY position LIMIT 1").fetchone()
            if item is None:
                db.rollback(); break
            i,rid,attempts=item
            c=cases[i]
            if attempts>=2:
                db.rollback(); break
            row=router.route(benchmark_source(c),c['question_type'],c['difficulty'],c['marks'])
            state='paused' if router.paused else row['status']
            if state not in ('candidate','failed','unsupported','paused'):
                raise ValueError('Unexpected router status')
            if state=='candidate':
                record=row['record']
                if record['bank_eligible'] is not False or record['scientific_correctness_verified'] is not False or record['review_status']!='pending':
                    raise ValueError('Unexpected approval')
            # Retain previous attempts when explicitly retrying a paused request.
            old=db.execute('SELECT result FROM queue WHERE position=?',(i,)).fetchone()[0]
            history=json.loads(old)['batch_history'] if old else []
            history.append(row)
            result=dict(case_id=c['case_id'],request_id=rid,**row,batch_history=history)
            db.execute('UPDATE queue SET state=?,result=?,attempts=attempts+1 WHERE position=?',(state,json.dumps(result,ensure_ascii=False,allow_nan=False),i))
            db.commit(); processed+=1
            print(c['case_id'],state,flush=True)
            if state=='paused': break
        db.execute('BEGIN IMMEDIATE')
        rows=db.execute('SELECT state,result FROM queue ORDER BY position').fetchall()
        summary=dict(total=len(rows),processed_this_run=processed,bank_eligible=0)
        for state in ('pending','candidate','failed','unsupported','paused'):
            summary[state]=sum(s==state for s,_ in rows)
        atomic_json(out/'results.json',[json.loads(r) for _,r in rows if r is not None])
        atomic_json(out/'summary.json',summary)
        db.commit()
        return summary
    finally:
        db.close()
