import argparse,json
from pathlib import Path
from eduos_ocr.generation_schema import strict_json
from eduos_ocr.hybrid_generation import Router,MODEL
from eduos_ocr.client_v12 import CandidateClient
from eduos_ocr.resumable_batch import run_batch

def main():
    p=argparse.ArgumentParser(); p.add_argument('--cases',required=True); p.add_argument('--output',required=True); p.add_argument('--limit',type=int); p.add_argument('--resume-paused',action='store_true'); a=p.parse_args()
    router=Router(CandidateClient())
    try:
        print(json.dumps(run_batch(strict_json(Path(a.cases).read_text(encoding='utf-8')),a.output,router,limit=a.limit,resume_paused=a.resume_paused)))
    finally:
        if router.identity is not None:
            try: router.client.unload(MODEL)
            except Exception as exc: print('Unload warning:',exc)
if __name__=='__main__': main()
