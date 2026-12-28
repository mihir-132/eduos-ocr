import argparse
import json
from pathlib import Path
from eduos_ocr.unified_source import benchmark_source
from eduos_ocr.model_benchmark import validate_cases

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--cases',required=True); a=p.parse_args()
    cases=validate_cases(json.loads(Path(a.cases).read_text(encoding='utf-8')))
    sources=[benchmark_source(c) for c in cases]
    assert len({s['source_id'] for s in sources})==len(cases)
    print(json.dumps({'sources':len(sources),'bank_eligible':sum(s['bank_eligible'] for s in sources),'status':'contract_check_passed'}))
