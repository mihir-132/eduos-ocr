import argparse
import json
from pathlib import Path
from eduos_ocr.client_v12 import CandidateClient
from eduos_ocr.llm_config import MODELS
from eduos_ocr.model_benchmark import run_benchmark
from eduos_ocr.generation_schema import strict_json

def main():
    p=argparse.ArgumentParser(description='Local technical question benchmark')
    p.add_argument('--cases',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--model',choices=['qwen3:1.7b'],action='append')
    p.add_argument('--case-id',action='append')
    a=p.parse_args()
    cases=strict_json(a.cases.read_text(encoding='utf-8'))
    if a.case_id:
        if len(set(a.case_id))!=len(a.case_id) or not set(a.case_id)<= {c['case_id'] for c in cases}: p.error('Unknown or duplicate case ID')
        cases=[c for c in cases if c['case_id'] in a.case_id]
    print(json.dumps(run_benchmark(CandidateClient(),cases,a.output,tuple(a.model or ['qwen3:1.7b'])),indent=2))
if __name__=='__main__': main()
