"""Conservative validation; screening is never scientific certification."""
import json
import re
import unicodedata as ud
from collections import Counter
from difflib import SequenceMatcher
from .model_benchmark import digest
from .unified_question import candidate
from .unified_source import textbook_source, text_hash
from .generation_v12 import meaningful, repetitive

VERSION = '1.0'
CHECKS = ('scientific_accuracy','answer','explanation','grounding','language','difficulty_marks','question_type','duplicates')

def index_unique(items, key):
    out = {}
    for item in items:
        k = key(item)
        if k in out: raise ValueError('Duplicate input identity')
        out[k] = item
    return out

def page_key(p):
    return tuple(p[k] for k in ('source_filename','source_sha256','page_number'))

def extract(rows):
    for row in rows:
        if 'state' in row:
            if row['state'] != 'candidate': continue
            item = row['history'][-1]
        else:
            item = row
            if item['status'] != 'candidate': continue
        if item['status'] != 'candidate': raise ValueError('Inconsistent candidate state')
        yield item['record']

def norm(s):
    # Preserve case, signs, subscripts and negation in exact matching.
    return ' '.join(ud.normalize('NFC',s).split())

def screen(records, cases, pages, structured):
    ci = index_unique(cases,lambda c:c['case_id'])
    pi = index_unique(pages,page_key)
    bi = index_unique(structured['content_blocks'],lambda b:b['block_id'])
    results=[]; seen=[]
    for c in records:
        errors=[]; flags=[]; duplicates=[]
        try:
            rebuilt=candidate(c['source'],c['question'],c['question_type'],c['difficulty'],c['marks'],c['engine'],c['engine_version'],c['history'])
            if rebuilt != c: raise ValueError('Candidate identity or envelope mismatch')
            s=c['source']; q=c['question']
            if s['source_kind']=='benchmark':
                if ci[s['case']['case_id']] != s['case']: raise ValueError('Benchmark reference mismatch')
            else:
                sp=s['span']; p=pi[page_key(sp)]; b=bi[s['block_id']]
                if textbook_source(p,b,sp['start_offset'],sp['end_offset']) != s: raise ValueError('Textbook reference mismatch')
            for field,t in [('question',q['question']),('answer',q['answer']),('explanation',q['explanation'])]+[('option',o) for o in q['options']]:
                if not meaningful(t) or repetitive(t) or len(t)>4000 or re.search(r'[\ufffd\ue000-\uf8ff\x00-\x08\x0b\x0c\x0e-\x1f]',t): errors.append('invalid_content:'+field)
            stem=q['question']; lang=c['language']
            ranges={'eng':r'[A-Za-z]','guj':r'[\u0a80-\u0aff]','hin':r'[\u0900-\u097f]'}
            if not re.search(ranges[lang],stem): flags.append('question_language_review')
            if re.search(r'\b(?:the passage|above figure|given diagram|as shown|above text)\b',stem,re.I): flags.append('context_dependency')
            if c['question_type'] in ('short_answer','long_answer','mcq') and not re.search(r'[?？]|^(?:define|explain|describe|state|name|identify|list|compare|calculate)\b',stem,re.I) and lang=='eng': flags.append('question_form_review')
            if c['question_type']=='numerical' or c['question_type']=='application': flags.append('independent_calculation_required')
            if c['question_type']=='mcq': flags.append('single_correct_option_review')
            for other in seen:
                a=norm(stem); b=norm(other['question']['question'])
                if c['language']!=other['language']: continue
                if a==b: duplicates.append({'candidate_id':other['candidate_id'],'kind':'exact_stem'})
                elif SequenceMatcher(None,a,b,autojunk=False).ratio()>=.85: duplicates.append({'candidate_id':other['candidate_id'],'kind':'near_text'})
            if duplicates: flags.append('duplicate_review')
            if not errors: seen.append(c)
        except (ValueError,KeyError,TypeError,AttributeError,IndexError) as e:
            errors.append('integrity:'+str(e))
        results.append(dict(candidate_id=c.get('candidate_id'),candidate_digest=digest(c),candidate=c,errors=errors,flags=flags,duplicates=duplicates,status='rejected' if errors else 'review_required',scientific_correctness_verified=False,bank_eligible=False))
    return results

def review_template(results):
    return [dict(candidate_id=r['candidate_id'],candidate_digest=r['candidate_digest'],decision='pending',reviewer='',evidence='',checks={k:False for k in CHECKS},replacement=None) for r in results if not r['errors']]

def approved(results, decisions):
    ri=index_unique(results,lambda r:r['candidate_id']); di=index_unique(decisions,lambda d:d['candidate_id']); bank=[]; stems=set()
    for cid,d in di.items():
        r=ri[cid]; c=r['candidate']
        if d['candidate_digest']!=digest(c): raise ValueError('Review digest mismatch')
        if d['decision']!='approved': continue
        if r['errors'] or c['source']['source_kind']!='textbook' or d.get('replacement') is not None: raise ValueError('Ineligible approval')
        if d['checks']!={k:True for k in CHECKS} or any(d['checks'][k] is not True for k in CHECKS): raise ValueError('Incomplete review')
        if any(not isinstance(d[k],str) or not d[k].strip() for k in ('reviewer','evidence')): raise ValueError('Missing review evidence')
        key=(c['language'],norm(c['question']['question']))
        if key in stems: raise ValueError('Duplicate approved stem')
        stems.add(key)
        bank.append(dict(candidate=c,review=d,bank_eligible=True,scientific_correctness_verified=True,verification_method='explicit_human_review'))
    return bank
