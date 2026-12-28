"""Immutable-by-digest source snapshots; no automatic source approval."""
import hashlib
from .model_benchmark import digest, validate_cases


def text_hash(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def benchmark_source(case):
    validate_cases([case])
    body = {'source_kind':'benchmark', 'case':case, 'text':case['source_text'], 'language':case['language'], 'bank_eligible':False}
    from copy import deepcopy
    return {'source_id':digest(body), **deepcopy(body)}


def textbook_source(page, block, start, end):
    from .content_structuring import make_source_span, make_block_id
    if type(start) is not int or type(end) is not int:
        raise ValueError('Invalid offsets')
    span = make_source_span(page,start,end)
    spans = block['source_spans']
    if len(spans)!=1 or spans[0]!=make_source_span(page,spans[0]['start_offset'],spans[0]['end_offset']):
        raise ValueError('Unsupported or invalid block provenance')
    s=spans[0]
    if not s['start_offset']<=start<end<=s['end_offset'] or block['text']!=page['cleaned_text'][s['start_offset']:s['end_offset']] or block['block_id']!=make_block_id(block['chapter_id'],spans):
        raise ValueError('Block mismatch')
    body={'source_kind':'textbook','text':page['cleaned_text'][start:end],'language':page['language'],'span':span,'block_id':block['block_id'],'metadata':{k:page[k] for k in ('board','standard','medium','subject','chapter_number','chapter_name')},'bank_eligible':False,'review_status':'pending'}
    return {'source_id':digest(body),**body}


def validate_source(source):
    body={k:v for k,v in source.items() if k!='source_id'}
    if source['source_id']!=digest(body) or source['bank_eligible'] is not False:
        raise ValueError('Source integrity or eligibility violation')
    if source['source_kind']=='benchmark':
        if source!=benchmark_source(source['case']): raise ValueError('Benchmark mismatch')
    elif source['source_kind']=='textbook':
        if source['review_status']!='pending' or not source['text'].strip(): raise ValueError('Invalid textbook snapshot')
    else: raise ValueError('Unknown source kind')
    return source
