import argparse,json
from pathlib import Path
from eduos_ocr.unified_source import benchmark_source
from eduos_ocr.deterministic_generation import generate,UnsupportedRule

def main():
    p=argparse.ArgumentParser(); p.add_argument('--cases',required=True); p.add_argument('--output',required=True); a=p.parse_args()
    rows=[]
    for c in json.loads(Path(a.cases).read_text(encoding='utf-8')):
        try:
            q=generate(benchmark_source(c),c['question_type'],c['difficulty'],c['marks']); rows.append(dict(case_id=c['case_id'],status='candidate',record=q))
        except UnsupportedRule as e: rows.append(dict(case_id=c['case_id'],status='unsupported',reason=str(e)))
    out=Path(a.output); out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('x',encoding='utf-8') as f: json.dump(rows,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(total=len(rows),candidates=sum(r['status']=='candidate' for r in rows),unsupported=sum(r['status']=='unsupported' for r in rows),bank_eligible=0)))
if __name__=='__main__': main()
