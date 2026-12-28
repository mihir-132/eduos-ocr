import argparse,json
from pathlib import Path
from eduos_ocr.generation_schema import strict_json
from eduos_ocr.model_benchmark import atomic_json
from eduos_ocr.reviewed_textbook import review_template,run_textbook
from eduos_ocr.hybrid_generation import Router,MODEL
from eduos_ocr.client_v12 import CandidateClient

def main():
    p=argparse.ArgumentParser(); p.add_argument('--pages',required=True); p.add_argument('--structured',required=True); p.add_argument('--review',required=True); p.add_argument('--prepare',action='store_true'); p.add_argument('--output'); p.add_argument('--limit',type=int); p.add_argument('--resume-paused',action='store_true'); a=p.parse_args()
    def load(path): return strict_json(Path(path).read_text(encoding='utf-8'))
    pages,structured=load(a.pages),load(a.structured)
    if a.prepare:
        if Path(a.review).exists(): raise ValueError('Review file already exists')
        review=review_template(pages,structured); atomic_json(Path(a.review),review); print('Review candidates:',len(review['candidates'])); return
    if not a.output: p.error('--output required for generation')
    review=load(a.review)
    if not review['decisions']: raise ValueError('No reviewed passages')
    router=Router(CandidateClient())
    try: print(json.dumps(run_textbook(pages,structured,a.output,router,review=review,limit=a.limit,resume_paused=a.resume_paused)))
    finally:
        if router.identity is not None: router.client.unload(MODEL)
if __name__=='__main__': main()
