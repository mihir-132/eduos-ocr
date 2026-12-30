"""Additive V2 CLI. No network except the existing local Ollama client."""
import argparse
from eduos_ocr import bulk_quality_v2 as q, bulk_pipeline as b
from eduos_ocr.candidate_validation import extract


def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('audit'); a.add_argument('--csv',required=True); a.add_argument('--output',required=True)
    a=sub.add_parser('prepare'); a.add_argument('--baseline',required=True); a.add_argument('--input',required=True); a.add_argument('--output',required=True); a.add_argument('--ocr-pages-per-book',type=int,default=6); a.add_argument('--per-book',type=int,default=12)
    a=sub.add_parser('generate'); a.add_argument('--prepared',required=True); a.add_argument('--output',required=True); a.add_argument('--kinds',default=','.join(q.KINDS)); a.add_argument('--limit',type=int); a.add_argument('--plan-only',action='store_true'); a.add_argument('--resume-paused',action='store_true')
    a=sub.add_parser('validate'); a.add_argument('--prepared',required=True); a.add_argument('--results',required=True); a.add_argument('--baseline-results'); a.add_argument('--prior-pages'); a.add_argument('--prior-structured'); a.add_argument('--prior-validation'); a.add_argument('--reviews'); a.add_argument('--output',required=True)
    a=p.parse_args()
    if a.command=='audit': print(q.audit_csv(a.csv,a.output))
    elif a.command=='prepare': print(q.prepare(b.prepared(a.baseline),a.input,a.output,ocr_count=a.ocr_pages_per_book,per_book=a.per_book))
    elif a.command=='generate':
        data=b.prepared(a.prepared); kinds=tuple(a.kinds.split(',')); req=q.request_plan(data,kinds)
        from collections import Counter
        print(dict(draft_requests=len(req),by_type=dict(Counter(r['kind'] for r in req)),by_language=dict(Counter(r['source']['language'] for r in req)),bank_eligible=0),flush=True)
        if not req: p.error('No generation requests; inspect preparation output or choose supported question types')
        if a.plan_only: return
        from eduos_ocr.client_v12 import CandidateClient
        router=q.QualityRouter(CandidateClient())
        try: print(q.run(data,a.output,router,kinds,limit=a.limit,resume_paused=a.resume_paused))
        finally:
            if router.identity is not None: router.client.unload(q.MODEL)
    else:
        paths=(a.prior_pages,a.prior_structured,a.prior_validation)
        if any(paths) and not all(paths): p.error('Provide all prior inputs together')
        prior=(b.load(paths[0]),b.load(paths[1]),[r['candidate'] for r in b.load(paths[2]) if r['candidate']['source']['source_kind']=='textbook']) if all(paths) else None
        records=list(extract(b.load(a.results)))
        if a.baseline_results: records=list(extract(b.load(a.baseline_results)))+records
        print(b.validate(b.prepared(a.prepared),records,a.output,b.load(a.reviews) if a.reviews else None,prior))

if __name__=='__main__': main()
