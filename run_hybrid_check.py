import argparse,json
from pathlib import Path
from eduos_ocr.model_benchmark import validate_cases,atomic_json
from eduos_ocr.generation_schema import strict_json
from eduos_ocr.unified_source import benchmark_source
from eduos_ocr.hybrid_generation import Router,MODEL
from eduos_ocr.client_v12 import CandidateClient

def main():
    p=argparse.ArgumentParser(); p.add_argument('--cases',required=True); p.add_argument('--output',required=True); a=p.parse_args()
    cases=validate_cases(strict_json(Path(a.cases).read_text(encoding='utf-8')))
    out=Path(a.output); out.mkdir(parents=True,exist_ok=False)
    router=Router(CandidateClient()); rows=[]
    try:
        for c in cases:
            row=router.route(benchmark_source(c),c['question_type'],c['difficulty'],c['marks'])
            rows.append(dict(case_id=c['case_id'],**row)); atomic_json(out/'results.json',rows)
            print(c['case_id'],row['status'],flush=True)
    finally:
        if router.identity is not None:
            try: router.client.unload(MODEL)
            except Exception as exc: print('Unload warning:',exc,flush=True)
    summary=dict(total=len(rows),deterministic=sum(r.get('record',{}).get('engine')=='deterministic' for r in rows),llm=sum(r.get('record',{}).get('engine')=='llm' for r in rows),paused=router.paused,bank_eligible=0)
    atomic_json(out/'summary.json',summary); print(json.dumps(summary))
if __name__=='__main__': main()
