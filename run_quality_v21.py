"""V2.1: offline repair/triage, individual review, approved-only export."""
import argparse
from eduos_ocr import quality_v21 as q, bulk_pipeline as b

def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('build'); a.add_argument('--prepared',required=True); a.add_argument('--v1-validation',required=True); a.add_argument('--v2-validation',required=True); a.add_argument('--prior-pages',required=True); a.add_argument('--prior-structured',required=True); a.add_argument('--output',required=True)
    a=sub.add_parser('review'); a.add_argument('--validation',required=True); a.add_argument('--decisions',required=True); a.add_argument('--reviewer',required=True); a.add_argument('--pdf-root',required=True); a.add_argument('--limit',type=int,default=20); a.add_argument('--include-deferred',action='store_true')
    a=sub.add_parser('finalize'); a.add_argument('--validation',required=True); a.add_argument('--decisions',required=True); a.add_argument('--output',required=True)
    a=p.parse_args()
    if a.command=='build': print(q.build(b.prepared(a.prepared),q.verified_results(a.v1_validation),q.verified_results(a.v2_validation),a.output,(b.load(a.prior_pages),b.load(a.prior_structured),[])))
    elif a.command=='review': print(q.review(a.validation,a.decisions,a.reviewer,a.pdf_root,a.limit,include_deferred=a.include_deferred))
    else: print(q.finalize(a.validation,a.decisions,a.output))
if __name__=='__main__': main()
