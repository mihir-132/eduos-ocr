import argparse
from pathlib import Path
from collections import Counter
from eduos_ocr.generation_schema import strict_json
from eduos_ocr.model_benchmark import atomic_json,digest
from eduos_ocr.candidate_validation import screen,extract,review_template,approved,VERSION

def main():
    p=argparse.ArgumentParser()
    for name in ('benchmark','textbook','cases','pages','structured','output'): p.add_argument('--'+name,required=True)
    p.add_argument('--reviews'); a=p.parse_args()
    def load(path): return strict_json(Path(path).read_text(encoding='utf-8-sig'))
    inputs={k:load(getattr(a,k)) for k in ('benchmark','textbook','cases','pages','structured')}
    records=list(extract(inputs['benchmark']))+list(extract(inputs['textbook']))
    rows=screen(records,inputs['cases'],inputs['pages'],inputs['structured'])
    decisions=load(a.reviews) if a.reviews else []
    bank=approved(rows,decisions) if decisions else []
    out=Path(a.output); out.mkdir(parents=True,exist_ok=False)
    summary=dict(total=len(rows),**Counter(r['status'] for r in rows),bank_eligible=len(bank),flag_counts=dict(Counter(f for r in rows for f in r['flags'])))
    for name,value in [('validation_results',rows),('validation_summary',summary),('review_queue',review_template(rows)),('rejected_candidates',[r for r in rows if r['errors']]),('validated_question_bank',bank),('validation_manifest',dict(version=VERSION,inputs={k:digest(v) for k,v in inputs.items()},reviews_digest=digest(decisions),results_digest=digest(rows)))]: atomic_json(out/(name+'.json'),value)
    print(summary)
if __name__=='__main__': main()
