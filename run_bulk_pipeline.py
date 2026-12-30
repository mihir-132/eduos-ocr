"""Local bulk draft generation and explicitly reviewed question-bank export."""
import argparse
import json
from pathlib import Path
from eduos_ocr import bulk_pipeline as b


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('prepare',help='Extract and screen sources; no model calls')
    a.add_argument('--input',required=True); a.add_argument('--output',required=True)
    a.add_argument('--per-book',type=int,default=8); a.add_argument('--guj-per-book',type=int,default=24)
    a.add_argument('--ocr-mode',choices=['never','auto','always'],default='never')
    a.add_argument('--languages',default='eng,guj'); a.add_argument('--skip-existing-pilot',action='store_true')
    a=sub.add_parser('generate',help='Resume a fixed draft generation plan')
    a.add_argument('--prepared',required=True); a.add_argument('--output',required=True)
    a.add_argument('--kinds',default='mcq,short_answer,fill_blank'); a.add_argument('--limit',type=int)
    a.add_argument('--resume-paused',action='store_true'); a.add_argument('--plan-only',action='store_true')
    a=sub.add_parser('validate',help='Screen and optionally export explicitly approved questions')
    a.add_argument('--prepared',required=True); a.add_argument('--results',required=True); a.add_argument('--output',required=True)
    a.add_argument('--prior-pages'); a.add_argument('--prior-structured'); a.add_argument('--prior-validation'); a.add_argument('--reviews')
    a=sub.add_parser('query',help='Retrieve only explicitly approved bank records')
    a.add_argument('--bank',required=True); a.add_argument('--subject'); a.add_argument('--language',choices=['eng','guj','hin']); a.add_argument('--chapter',type=int); a.add_argument('--kind',choices=b.KINDS); a.add_argument('--limit',type=int,default=20)
    a=p.parse_args()
    if a.command=='prepare':
        langs=tuple(a.languages.split(','))
        if not langs or len(set(langs))!=len(langs) or any(l not in ('eng','guj') for l in langs): p.error('Use eng,guj or one of them')
        print(b.prepare(a.input,a.output,per_book=a.per_book,guj_per_book=a.guj_per_book,ocr_mode=a.ocr_mode,languages=langs,skip_existing_pilot=a.skip_existing_pilot))
    elif a.command=='generate':
        data=b.prepared(a.prepared); kinds=tuple(a.kinds.split(',')); plan=b.request_plan(data,kinds)
        print(dict(draft_requests=len(plan),source_review_status='pending',bank_eligible=0),flush=True)
        if not plan: p.error('No generation requests; inspect preparation output or choose supported question types')
        if a.plan_only: return
        from eduos_ocr.hybrid_generation import Router,MODEL
        from eduos_ocr.client_v12 import CandidateClient
        router=Router(CandidateClient())
        try: print(b.run(data,a.output,router,kinds,limit=a.limit,resume_paused=a.resume_paused))
        finally:
            if router.identity is not None: router.client.unload(MODEL)
    elif a.command=='validate':
        paths=(a.prior_pages,a.prior_structured,a.prior_validation)
        if any(paths) and not all(paths): p.error('All three prior inputs are required together')
        prior=None
        if all(paths):
            prior=(b.load(a.prior_pages),b.load(a.prior_structured),[r['candidate'] for r in b.load(a.prior_validation) if r['candidate']['source']['source_kind']=='textbook'])
        data=b.prepared(a.prepared); records=list(b.extract(b.load(a.results)))
        print(b.validate(data,records,a.output,b.load(a.reviews) if a.reviews else None,prior))
    else:
        if a.limit<1: p.error('Positive limit required')
        print(json.dumps(b.query(b.load(a.bank),a.subject,a.language,a.chapter,a.kind,a.limit),ensure_ascii=False,indent=2))

if __name__=='__main__': main()
