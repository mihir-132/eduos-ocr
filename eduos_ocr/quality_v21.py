"""Conservative source-matched repair pilot and explicit review workflow."""
import re
from collections import Counter
from pathlib import Path
from . import bulk_pipeline as b, bulk_quality_v2 as v2
from .candidate_validation import norm, approved, CHECKS
from .unified_question import candidate
from .unified_source import validate_source
from .model_benchmark import digest, atomic_json
from .bulk_exports import export_questions
from .quality_v21_rules import RULES, PILOT_REVIEW

VERSION='2.1'
META_GUJ=re.compile(r'શકશો|કરીશું|શીખીશું|અધ્યયનના હેતુ|સ્વતંત્ર ઉપયોગ આધારિત પ્રશ્ન|આપણે|બીજી બાજુ|હવે પછી')

def extra_flags(c):
    q=c['question']; t=q['question']; a=q['answer']; e=q['explanation']; lang=c['language']; kind=c['question_type']
    f=v2.quality_flags(q,kind,lang)
    if lang=='guj':
        if META_GUJ.search(c['source']['text']) or META_GUJ.search(t): f.append('gujarati_context_or_curriculum')
        if c['engine']=='llm': f.append('gujarati_language_review_required')
    if kind=='true_false':
        if re.search(r'\b(?:intended answer|question asks for a false|to make it false|actually true|actually false|need to change|correct answer is true|correct answer is false)\b',e,re.I): f.append('tf_prompt_leak_or_contradiction')
    if re.search(r'\b(?:write a statement|return only|standalone application question)\b',t,re.I) or 'એક વિધાન લખો' in t: f.append('prompt_leak')
    if norm(t).rstrip('?.').casefold()==norm(a).rstrip('?.').casefold() and kind!='true_false': f.append('answer_repeats_stem')
    for text in (a,e):
        ss=[norm(x) for x in re.split(r'[.!?\n]+',text) if len(norm(x))>=20]
        if len(set(ss))<len(ss): f.append('repeated_sentences'); break
    return sorted(set(f))

def rule_candidates(s):
    validate_source(s)
    if s['source_kind']!='textbook': return []
    key=(s['language'],s['metadata']['subject'],norm(s['text']))
    out=[]
    for r in RULES.get(key,[]):
        rid,kind,marks,stem,answer,explanation,options=r
        c=candidate(s,dict(question=stem,answer=answer,explanation=explanation,options=options),kind,'medium' if marks>1 else 'easy',marks,'deterministic',rid+':2.1',[])
        out.append(c)
    # Only exact English definition cloze, and only if no other curated rule for that source.
    # No arbitrary Gujarati false-label generation or inferred formulas.
    if not out and s['language']=='eng' and not v2.source_reason(s['text'],'eng'):
        c=b.cloze(s)
        if c and not extra_flags(c): out.append(c)
    return out

def build(data,v1,v2rows,out,prior=None):
    out=Path(out)
    if out.exists(): raise ValueError('Use a new output directory')
    inputs={}; existing=[]
    for r in list(v1)+list(v2rows):
        c=r['candidate']; cid=c['candidate_id']
        if c['source']['source_kind']!='textbook': continue
        if cid in inputs and inputs[cid]!=c: raise ValueError('Conflicting candidate identity')
        if cid not in inputs: inputs[cid]=c; existing.append(c)
    keys=set(); fresh=[]; sources=list(data['sources'])+[c['source'] for c in existing]
    for s in sources:
        for c in rule_candidates(s):
            key=(c['language'],c['source']['metadata']['subject'],norm(c['question']['question']))
            if key in keys or c['candidate_id'] in inputs: continue
            keys.add(key); fresh.append(c)
    validation=b.validate(data,existing+fresh,out,prior=prior)
    results=b.load(out/'validation_results.json'); q=b.load(out/'review_queue.json')
    templates={r['candidate_id']:r for r in q}; priority=[]; newids={c['candidate_id'] for c in fresh}
    for r in results:
        c=r['candidate']; cid=c['candidate_id']; f=extra_flags(c); note=PILOT_REVIEW.get(cid)
        if r['errors']: group='rejected'
        elif note and note[0]!='retain': group='repair_or_defer'
        elif cid in newids: group='new_rule_review'
        elif note and note[0]=='retain': group='priority_review'
        elif not f and not r['flags']: group='priority_review'
        else: group='repair_or_defer'
        priority.append(dict(candidate_id=cid,priority=group,screen_flags=f,prior_flags=r['flags'],recommendation=note[1] if note else '',candidate=c))
    rank={'new_rule_review':0,'priority_review':1,'repair_or_defer':2,'rejected':3}
    priority.sort(key=lambda x:(rank[x['priority']],x['candidate']['language'],x['candidate']['source']['metadata']['subject'],x['candidate_id']))
    ordered=[templates[r['candidate_id']] for r in priority if r['candidate_id'] in templates]
    atomic_json(out/'review_queue.json',ordered); atomic_json(out/'priority_review.json',priority)
    lines=['DRAFT TRIAGE ONLY - PDF AND HUMAN REVIEW REQUIRED','']
    for i,r in enumerate(priority,1):
        c=r['candidate']; s=c['source']; question=c['question']; lines += [f'{i}. {r["priority"]} | {s["metadata"]["subject"]} | {c["language"]} | {c["question_type"]}',question['question'], 'OPTIONS: '+ ' | '.join(question['options']), 'ANSWER: '+question['answer'], 'EXPLANATION: '+question['explanation'], f'SOURCE: {s["span"]["source_filename"]} PDF page {s["span"]["page_number"]}', s['text'], 'FLAGS: '+', '.join(r['screen_flags']+r['prior_flags']), 'RECOMMENDATION: '+r['recommendation'], 'ID: '+c['candidate_id'],'']
    (out/'priority_review.txt').write_text('\n'.join(lines),encoding='utf-8')
    summary=dict(validation,imported_unique=len(existing),new_rule_candidates=len(fresh),new_by_type=dict(Counter(c['question_type'] for c in fresh)),new_by_language=dict(Counter(c['language'] for c in fresh)),triage=dict(Counter(r['priority'] for r in priority)),scientifically_approved=0)
    atomic_json(out/'v21_summary.json',summary)
    return summary

def verified_results(root):
    root=Path(root); results=b.load(root/'validation_results.json'); manifest=b.load(root/'validation_manifest.json')
    if manifest['results_digest']!=digest(results): raise ValueError('Validation results changed')
    return results

def review(root,decisions,reviewer,pdf_root,limit=20,*,include_deferred=False):
    """Interactive individual decisions; no approve-all or default approval."""
    if not reviewer.strip() or limit<1: raise ValueError('Reviewer and positive limit required')
    root=Path(root); path=Path(decisions); results=verified_results(root); index={r['candidate_id']:r for r in results}
    templates={r['candidate_id']:r for r in b.load(root/'review_queue.json')}; order=b.load(root/'priority_review.json')
    saved=b.load(path) if path.exists() else []; done={r['candidate_id']:r for r in saved}
    if len(done)!=len(saved): raise ValueError('Duplicate saved decisions')
    check_decisions(saved)
    approved(results,saved) # verify existing decisions before modifying
    if not path.exists(): atomic_json(path,[])
    files={}
    for f in Path(pdf_root).rglob('*.pdf'): files.setdefault(f.name,[]).append(f)
    hashes={}; n=0
    for item in order:
        cid=item['candidate_id']
        if cid in done or cid not in templates or (item['priority']=='repair_or_defer' and not include_deferred): continue
        if n>=limit: break
        r=index[cid]; c=r['candidate']; s=c['source']; sp=s['span']; q=c['question']; m=s['metadata']; d=dict(templates[cid]); n+=1
        print('\n'+('='*60),f'\n{item["priority"]} | {m["subject"]} | {c["language"]} | {c["question_type"]} | {c["marks"]} marks\n{q["question"]}\n'+ '\n'.join(q['options'])+f'\nANSWER: {q["answer"]}\nEXPLANATION: {q["explanation"]}\nSOURCE: {s["text"]}\nPDF: {sp["source_filename"]}, physical page {sp["page_number"]}\nFLAGS: {item["screen_flags"]+r["flags"]}\n{item["recommendation"]}')
        paths=[]
        for f in files.get(sp['source_filename'],[]):
            if f not in hashes: hashes[f]=b.file_hash(f)
            if hashes[f]==sp['source_sha256']: paths.append(f)
        for f in paths: print('Original PDF:',f)
        action=input('Approve after PDF review [a], reject [r], skip [s], quit [q]: ').strip().lower()
        if action=='q': break
        if action not in ('a','r'): continue
        d['reviewer']=reviewer.strip()
        if action=='a':
            if len(paths)!=1: print('Original PDF missing or ambiguous; cannot approve.'); continue
            print('Confirm each of the following checks independently: '+', '.join(CHECKS))
            if input('Type VERIFIED only after checking all eight items against the original PDF and existing approved questions: ')!='VERIFIED': continue
            try: chapter=int(input('Verified chapter number: '))
            except ValueError: continue
            name=input('Verified chapter name: ').strip(); topic=input('Verified topic: ').strip(); evidence=input('Review evidence / calculation / PDF comparison notes: ').strip()
            if chapter<1 or not name or not topic or not evidence or input(f'Confirm board {m["board"]}, standard {m["standard"]}, medium {m["medium"]}, subject {m["subject"]} [yes]: ').strip()!='yes': continue
            d.update(decision='approved',checks={k:True for k in CHECKS},source_pdf_compared=True,board_confirmed=True,chapter_number=chapter,chapter_name=name,topic=topic,evidence=evidence)
        else:
            evidence=input('Reason for rejection: ').strip()
            if not evidence: continue
            d.update(decision='rejected',evidence=evidence)
        try: approved(results,list(done.values())+[d])
        except ValueError as e: print('Decision not saved:',e); continue
        done[cid]=d; atomic_json(path,list(done.values())); print('Decision saved.')
    return dict(decisions=len(done),approved=sum(d['decision']=='approved' for d in done.values()))

def check_decisions(ds):
    for d in ds:
        if d.get('decision') not in ('approved','rejected','pending'): raise ValueError('Unknown review decision')
        if d['decision']=='approved' and (d.get('source_pdf_compared') is not True or d.get('board_confirmed') is not True or type(d.get('chapter_number')) is not int or d['chapter_number']<1 or not all(isinstance(d.get(k),str) and d[k].strip() for k in ('chapter_name','topic'))): raise ValueError('Missing source or metadata review')

def finalize(root,decisions,out):
    out=Path(out)
    if out.exists(): raise ValueError('Use a new output directory')
    results=verified_results(root); ds=b.load(decisions); check_decisions(ds)
    bank=approved(results,ds)
    for r in bank:
        d=r['review']; r['verified_metadata']={**r['candidate']['source']['metadata'],**{k:d[k] for k in ('chapter_number','chapter_name','topic')}}
    out.mkdir(parents=True,exist_ok=False); atomic_json(out/'validated_question_bank.json',bank); export_questions(bank,out/'approved_exports',approved=True)
    summary=dict(total_candidates=len(results),approved=len(bank),by_subject=dict(Counter(r['verified_metadata']['subject'] for r in bank)),by_language=dict(Counter(r['candidate']['language'] for r in bank)),by_type=dict(Counter(r['candidate']['question_type'] for r in bank)),results_digest=digest(results),decisions_digest=digest(ds))
    atomic_json(out/'summary.json',summary); return summary
