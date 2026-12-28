import argparse
from pathlib import Path
from eduos_ocr.generation_schema import strict_json
from eduos_ocr.scaled_textbook import build_requests,run_scaled
from eduos_ocr.hybrid_generation import Router,MODEL
from eduos_ocr.client_v12 import CandidateClient


def main():
    p=argparse.ArgumentParser()
    for name in ('pages','structured','review'): p.add_argument('--'+name,required=True)
    p.add_argument('--prior-results'); p.add_argument('--kinds',default='mcq,fill_blank,true_false,short_answer'); p.add_argument('--output'); p.add_argument('--limit',type=int); p.add_argument('--plan-only',action='store_true'); p.add_argument('--resume-paused',action='store_true'); a=p.parse_args()
    def load(path): return strict_json(Path(path).read_text(encoding='utf-8-sig'))
    pages,structured,review=load(a.pages),load(a.structured),load(a.review)
    prior=load(a.prior_results) if a.prior_results else []
    kinds=tuple(a.kinds.split(','))
    requests,imported,n=build_requests(pages,structured,review,kinds,prior)
    print(dict(reviewed_passages=n,new_requests=len(requests),imported_candidates=len(imported)),flush=True)
    if a.plan_only: return
    if not a.output: p.error('--output required unless --plan-only')
    router=Router(CandidateClient())
    try: print(run_scaled(pages,structured,review,kinds,prior,a.output,router,limit=a.limit,resume_paused=a.resume_paused))
    finally:
        if router.identity is not None: router.client.unload(MODEL)

if __name__=='__main__': main()
