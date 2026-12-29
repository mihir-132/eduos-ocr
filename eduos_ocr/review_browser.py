"""Local-only review UI. All approvals use existing V2.1 checks and immutable sources."""
import argparse
import hashlib
import io
import json
import os
import secrets
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import quality_v21 as q, bulk_pipeline as b
from .candidate_validation import approved
from .model_benchmark import atomic_json, digest
from .generation_schema import validate_question


class ReviewStore:
    def __init__(self, validation, decisions, reviewer, pdf_roots, export_root):
        self.root=Path(validation).resolve()
        self.path=Path(decisions).resolve()
        self.repairs=self.path.with_name(self.path.stem+'_corrections.json')
        self.export_root=Path(export_root).resolve()
        self.reviewer=reviewer.strip()
        if not self.reviewer: raise ValueError('Reviewer required')
        # Never write review files inside the immutable validation directory.
        if self.root in self.path.parents or self.path==self.root or self.root in self.export_root.parents or self.export_root==self.root:
            raise ValueError('Use separate review and export paths outside validation directory')
        self.results=q.verified_results(self.root)
        self.results_digest=digest(self.results)
        self.index={r['candidate_id']:r for r in self.results}
        self.templates={r['candidate_id']:r for r in b.load(self.root/'review_queue.json')}
        self.order=b.load(self.root/'priority_review.json')
        ids=[r['candidate_id'] for r in self.order]
        if len(ids)!=len(set(ids)) or set(ids)!=set(self.index): raise ValueError('Invalid priority queue identities')
        for item in self.order:
            if item['candidate']!=self.index[item['candidate_id']]['candidate']: raise ValueError('Priority candidate mismatch')
        self.items={r['candidate_id']:r for r in self.order}
        self.files={}
        for root in pdf_roots:
            root=Path(root).resolve()
            if not root.is_dir(): raise ValueError('PDF root not found: '+str(root))
            for f in root.rglob('*'):
                if f.is_file() and f.suffix.lower()=='.pdf': self.files.setdefault(f.name, set()).add(f.resolve())
        self.previewed=set()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.saved()
        self.corrections()

    def saved(self):
        ds=b.load(self.path) if self.path.exists() else []
        q.check_decisions(ds); approved(self.results,ds)
        return ds

    def corrections(self):
        rows=b.load(self.repairs) if self.repairs.exists() else []
        if not isinstance(rows,list): raise ValueError('Invalid correction file')
        seen=set()
        for r in rows:
            cid=r['candidate_id']
            if cid in seen or cid not in self.index or r['candidate_digest']!=self.index[cid]['candidate_digest']: raise ValueError('Invalid correction identity')
            seen.add(cid)
        return rows

    def intact(self):
        if digest(q.verified_results(self.root))!=self.results_digest: raise ValueError('Validation changed; restart review')

    def state(self):
        ds=self.saved(); dmap={d['candidate_id']:d for d in ds}; repairs=self.corrections(); rids={r['candidate_id'] for r in repairs}
        rows=[]
        for item in self.order:
            cid=item['candidate_id']; r=self.index[cid]; c=r['candidate']; m=c['source']['metadata']; sp=c['source']['span']
            rows.append(dict(id=cid,priority=item['priority'],subject=m['subject'],language=c['language'],kind=c['question_type'],stem=c['question']['question'],filename=sp['source_filename'],page=sp['page_number'],decision=dmap.get(cid,{}).get('decision','pending'),correction=cid in rids,eligible=not r['errors'] and cid in self.templates))
        return dict(rows=rows,revision=digest(ds),correction_revision=digest(repairs),checks=list(q.CHECKS),reviewer=self.reviewer,counts=dict(total=len(rows),approved=sum(r['decision']=='approved' for r in rows),rejected=sum(r['decision']=='rejected' for r in rows),pending=sum(r['decision']=='pending' for r in rows),priority=sum(r['priority'] in ('new_rule_review','priority_review') and r['decision']=='pending' for r in rows),corrections=len(repairs)))

    def detail(self,cid):
        r=self.index[cid]; item=self.items[cid]; c=r['candidate']; ds=self.saved(); repairs=self.corrections()
        # Duplicates flagged in either direction, plus approved questions in the same subject/language.
        links={x['candidate_id']:x['kind'] for x in r['duplicates']}
        for other in self.results:
            if any(x['candidate_id']==cid for x in other['duplicates']): links[other['candidate_id']]='reverse_match'
        dmap={d['candidate_id']:d for d in ds}
        def summary(i):
            x=self.index[i]['candidate']; return dict(id=i,stem=x['question']['question'],answer=x['question']['answer'],decision=dmap.get(i,{}).get('decision','pending'))
        dup=[dict(summary(i),kind=k) for i,k in links.items() if i in self.index]
        same=[summary(d['candidate_id']) for d in ds if d['decision']=='approved' and d['candidate_id']!=cid and self.index[d['candidate_id']]['candidate']['language']==c['language'] and self.index[d['candidate_id']]['candidate']['source']['metadata']['subject']==c['source']['metadata']['subject']]
        return dict(record=r,priority=item['priority'],flags=item['screen_flags'],recommendation=item['recommendation'],decision=dmap.get(cid),correction=next((x for x in repairs if x['candidate_id']==cid),None),duplicates=dup,approved_related=same)

    def original(self,cid,cache=None):
        sp=self.index[cid]['candidate']['source']['span']; matches=[]
        for f in sorted(self.files.get(sp['source_filename'],())):
            if cache is not None and f in cache: actual=cache[f]; raw=None
            else:
                raw=f.read_bytes(); actual=hashlib.sha256(raw).hexdigest()
                if cache is not None: cache[f]=actual
            if actual==sp['source_sha256']: matches.append((f,raw))
        if len(matches)!=1: raise ValueError('Original PDF missing, hash mismatch, or multiple exact copies. Use one unambiguous source path.')
        f,raw=matches[0]
        return f,raw,sp['page_number']

    def preview(self,cid):
        import pypdfium2 as pdfium
        f,raw,page=self.original(cid)
        doc=pdfium.PdfDocument(raw)
        try:
            if type(page) is not int or not 1<=page<=len(doc): raise ValueError('Invalid physical page')
            pg=doc[page-1]
            try:
                scale=min(2.5,2200/max(pg.get_width(),pg.get_height()))
                bitmap=pg.render(scale=scale)
                try:
                    image=bitmap.to_pil(); out=io.BytesIO(); image.save(out,format='PNG'); content=out.getvalue()
                finally: bitmap.close()
            finally: pg.close()
        finally: doc.close()
        self.previewed.add(cid)
        return content

    def save(self,p):
        self.intact(); ds=self.saved()
        if p.get('revision')!=digest(ds): raise ValueError('Review file changed. Refresh before saving.')
        cid=p['id']; r=self.index[cid]; c=r['candidate']; action=p['action']
        if cid not in self.templates or r['errors']: raise ValueError('Structurally rejected candidate is read-only')
        if p.get('candidate_digest')!=r['candidate_digest']: raise ValueError('Candidate digest mismatch')
        if action not in ('approved','rejected'): raise ValueError('Invalid action')
        evidence=p.get('evidence','')
        if not isinstance(evidence,str) or not evidence.strip(): raise ValueError('Review evidence is required')
        old=next((d for d in ds if d['candidate_id']==cid),None)
        if old and old['decision']!='pending' and p.get('replace') is not True: raise ValueError('Confirm replacement of existing decision')
        d=dict(self.templates[cid]); d.update(decision=action,reviewer=self.reviewer,evidence=evidence.strip(),checks={k:False for k in q.CHECKS},replacement=None,source_pdf_compared=False,board_confirmed=False,chapter_number=None,chapter_name='',topic='')
        if action=='approved':
            if any(x['candidate_id']==cid for x in self.corrections()): raise ValueError('Correction proposal exists; reject or defer the original until revalidated')
            if cid not in self.previewed: raise ValueError('Load the original PDF preview first')
            # Recheck the actual bytes at approval time, not just the prior preview.
            self.original(cid)
            checks=p.get('checks',{})
            if set(checks)!=set(q.CHECKS) or any(checks[k] is not True for k in q.CHECKS): raise ValueError('Individually confirm all eight checks')
            d.update(checks=checks,source_pdf_compared=p.get('source_pdf_compared'),board_confirmed=p.get('board_confirmed'),chapter_number=p.get('chapter_number'),chapter_name=p.get('chapter_name'),topic=p.get('topic'))
        updated=[x for x in ds if x['candidate_id']!=cid]+[d]
        q.check_decisions(updated); approved(self.results,updated)
        atomic_json(self.path,updated)
        return self.state()

    def save_correction(self,p):
        self.intact(); rows=self.corrections()
        if p.get('correction_revision')!=digest(rows): raise ValueError('Corrections changed; refresh')
        cid=p['id']; r=self.index[cid]; c=r['candidate']
        if p.get('candidate_digest')!=r['candidate_digest']: raise ValueError('Candidate digest mismatch')
        notes=p.get('notes','')
        if not isinstance(notes,str) or not notes.strip(): raise ValueError('Correction notes required')
        if any(d['candidate_id']==cid and d['decision']=='approved' for d in self.saved()): raise ValueError('Reject the old approved decision before proposing a correction')
        proposed=p['question']; validate_question(json.dumps(proposed,ensure_ascii=False),c['question_type'])
        row=dict(candidate_id=cid,candidate_digest=r['candidate_digest'],question=proposed,notes=notes.strip(),reviewer=self.reviewer,status='proposal_pending_revalidation',bank_eligible=False)
        atomic_json(self.repairs,[x for x in rows if x['candidate_id']!=cid]+[row]); return self.state()

    def export(self,p):
        self.intact(); ds=self.saved()
        if p.get('revision')!=digest(ds): raise ValueError('Review file changed; refresh')
        cache={}
        for d in ds:
            if d['decision']=='approved': self.original(d['candidate_id'],cache)
        self.export_root.mkdir(parents=True,exist_ok=True)
        out=self.export_root/('approved_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        summary=q.finalize(self.root,self.path,out) if self.path.exists() else None
        if summary is None: raise ValueError('No saved decisions yet')
        return dict(path=str(out),summary=summary)


def create_server(store,port=8765):
    token=secrets.token_urlsafe(32)
    html=Path(__file__).with_name('review_browser.html').read_text(encoding='utf-8')
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,format,*args): pass
        def send(self,code,data,mime='application/json; charset=utf-8'):
            self.send_response(code); self.send_header('Content-Type',mime); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('X-Frame-Options','DENY'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'nonce-"+token+"'; style-src 'nonce-"+token+"'; img-src blob:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"); self.end_headers(); self.wfile.write(data)
        def js(self,data,code=200): self.send(code,json.dumps(data,ensure_ascii=False,allow_nan=False).encode('utf-8'))
        def authorized(self,post=False):
            host=f'127.0.0.1:{self.server.server_port}'
            if self.headers.get('Host')!=host: raise PermissionError('Local host required')
            if post and self.headers.get('Origin')!='http://'+host: raise PermissionError('Origin mismatch')
            if self.headers.get('X-Review-Token')!=token: raise PermissionError('Session token required')
        def fail(self,e):
            self.js({'error':str(e)},403 if isinstance(e,PermissionError) else 400)
        def do_GET(self):
            try:
                path=urlsplit(self.path).path
                if path=='/':
                    if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}': raise PermissionError('Local host required')
                    self.send(200,html.replace('__SESSION_NONCE__',token).encode('utf-8'),'text/html; charset=utf-8'); return
                self.authorized()
                if path=='/api/state': self.js(store.state())
                elif path.startswith('/api/detail/'): self.js(store.detail(path.split('/')[-1]))
                elif path.startswith('/api/preview/'): self.send(200,store.preview(path.split('/')[-1]),'image/png')
                else: self.js({'error':'Unknown route'},404)
            except Exception as e: self.fail(e)
        def do_POST(self):
            try:
                self.authorized(True)
                if self.headers.get('Content-Type','').split(';')[0]!='application/json': raise ValueError('JSON required')
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=100000: raise ValueError('Invalid request size')
                p=json.loads(self.rfile.read(size)); path=urlsplit(self.path).path
                if path=='/api/save': self.js(store.save(p))
                elif path=='/api/correction': self.js(store.save_correction(p))
                elif path=='/api/export': self.js(store.export(p))
                else: self.js({'error':'Unknown route'},404)
            except Exception as e: self.fail(e)
    return HTTPServer(('127.0.0.1',port),Handler)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--validation',required=True); p.add_argument('--decisions',required=True); p.add_argument('--reviewer',required=True)
    p.add_argument('--pdf-root',action='append',required=True); p.add_argument('--export-root',required=True); p.add_argument('--port',type=int,default=8765); p.add_argument('--no-open',action='store_true')
    a=p.parse_args(); store=ReviewStore(a.validation,a.decisions,a.reviewer,a.pdf_root,a.export_root)
    lock=store.path.with_name(store.path.name+'.browser.lock')
    try:
        with lock.open('x',encoding='utf-8') as f: f.write(str(os.getpid()))
    except FileExistsError: raise SystemExit('Review lock exists. Close other browser server; remove stale lock only after verifying no server is running.')
    try:
        with create_server(store,a.port) as server:
            url=f'http://127.0.0.1:{server.server_port}/'
            print('Local review:',url,'\nKeep this terminal open. Do not run terminal review concurrently. Ctrl+C to stop.',flush=True)
            if not a.no_open: webbrowser.open(url)
            try: server.serve_forever()
            except KeyboardInterrupt: print('\nReview server stopped. Saved decisions remain on disk.')
    finally: lock.unlink(missing_ok=True)
