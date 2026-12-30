"""Conservative input metadata; unknown files require explicit declarations."""
import json
import re
from pathlib import Path, PurePosixPath

MANIFEST = 'eduos_metadata.json'
SUBJECTS = {'bo':'Biology','ch':'Chemistry','mh':'Mathematics','ph':'Physics'}
LANGUAGES = {'eng':'English','guj':'Gujarati','hin':'Hindi'}
FIELDS = ('board','standard','medium','language','subject','chapter_number','chapter_name')
CLASS11_PHYSICS = (
    'Units and Measurement',
    'Motion in a Straight Line',
    'Motion in a Plane',
    'Laws of Motion',
    'Work, Energy and Power',
    'System of Particles and Rotational Motion',
    'Gravitation',
    'Mechanical Properties of Solids',
    'Mechanical Properties of Fluids',
    'Thermal Properties of Matter',
    'Thermodynamics',
    'Kinetic Theory',
    'Oscillations',
    'Waves',
)


def infer_new(name):
    """Recognize the demonstrated class-11 Physics naming family; never guess unknowns."""
    n=Path(name).name.lower()
    m=re.fullmatch(r'keph([12])([0-9]{2})\.pdf',n)
    if m:
        part,index=map(int,m.groups())
        if not 1<=index<=7: return None
        chapter=(part-1)*7+index
        return dict(board='CBSE',standard=11,medium='English',language='eng',
                    subject='Physics',chapter_number=chapter,
                    chapter_name=CLASS11_PHYSICS[chapter-1],part=part,
                    metadata_status='filename_inferred')
    m=re.match(r'std[-_ ]*(9|10|11|12)(?![0-9])',n)
    if m and n.endswith('.pdf') and 'gujarati' in n:
        subject=next((v for k,v in [('chemistry','Chemistry'),('physics','Physics'),
                                    ('maths','Mathematics'),('mathematics','Mathematics'),
                                    ('biology','Biology')] if k in n),None)
        if not subject: return None
        part=re.search(r'part[-_ ]*([12])(?![0-9])',n)
        return dict(board='GSHSEB',standard=int(m[1]),medium='Gujarati',language='guj',
                    subject=subject,chapter_number=None,
                    chapter_name='Unresolved chapter (whole textbook)',
                    part=int(part[1]) if part else None,
                    metadata_status='subject_and_medium_classified_chapter_unresolved')
    return None


def supplementary(name):
    return bool(re.fullmatch(r'keph[12](?:a[0-9]|an|ps)\.pdf',Path(name).name.lower()))


def _unique(pairs):
    d={}
    for k,v in pairs:
        if k in d: raise ValueError('Duplicate manifest key: '+k)
        d[k]=v
    return d


def read_manifest(root):
    """Exact relative path -> explicit metadata or role=supplement. Reject typos."""
    root=Path(root)
    path=root/MANIFEST
    if not path.exists(): return {}
    obj=json.loads(path.read_text(encoding='utf-8-sig'),object_pairs_hook=_unique)
    if not isinstance(obj,dict): raise ValueError('Metadata manifest must be an object')
    result={}
    for key,row in obj.items():
        pos=PurePosixPath(key)
        if (not key or '\\' in key or ':' in key or pos.is_absolute()
                or '..' in pos.parts or pos.as_posix()!=key or pos.suffix.lower()!='.pdf'):
            raise ValueError('Use exact relative PDF path in manifest: '+key)
        p=root/key
        if not p.is_file() or not p.resolve().is_relative_to(root.resolve()):
            raise ValueError('Manifest PDF missing or outside input root: '+key)
        if not isinstance(row,dict): raise ValueError('Expected metadata object: '+key)
        if row=={'role':'supplement'}:
            result[key]=None
            continue
        if set(row)-set(FIELDS)-{'part','role'} or any(k not in row for k in FIELDS):
            raise ValueError('Missing or unknown metadata fields: '+key)
        if row.get('role','textbook')!='textbook': raise ValueError('Invalid role: '+key)
        for k in ('board','medium','language','subject','chapter_name'):
            if not isinstance(row[k],str) or not row[k].strip():
                raise ValueError('Missing '+k+': '+key)
        if type(row['standard']) is not int or row['standard'] not in (9,10,11,12):
            raise ValueError('Standard must be 9-12: '+key)
        if row['language'] not in LANGUAGES or row['medium']!=LANGUAGES[row['language']]:
            raise ValueError('Language/medium mismatch: '+key)
        if row['chapter_number'] is not None and (type(row['chapter_number']) is not int or row['chapter_number']<1):
            raise ValueError('Chapter must be positive or null: '+key)
        if row.get('part') is not None and (type(row['part']) is not int or row['part'] not in (1,2)):
            raise ValueError('Part must be 1, 2 or null: '+key)
        result[key]={**{k:row[k] for k in FIELDS},'part':row.get('part'),
                     'metadata_status':'user_declared_pending_verification'}
    return result


def chapter_hint(meta,titles12):
    n=meta['chapter_number']
    if meta['standard']==12 and meta['language']=='eng' and re.fullmatch(r'Chapter [0-9]+ \(title pending verification\)',meta['chapter_name']) and type(n) is int:
        titles=titles12.get(meta['subject'],[])
        return titles[n-1] if 1<=n<=len(titles) else None
    title=meta['chapter_name']
    if title.startswith('Unresolved chapter') or re.fullmatch(r'Chapter [0-9]+ \(title pending verification\)',title): return None
    return title


def page_metadata(pages):
    if not pages: raise ValueError('No source pages')
    meta={k:pages[0][k] for k in FIELDS}
    if any(any(p[k]!=v for k,v in meta.items()) for p in pages):
        raise ValueError('Inconsistent source metadata')
    return meta


def require_sources(sources,where):
    if not sources:
        raise ValueError('No usable source passages in '+str(where)+
                         '; inspect prepare_summary.json and inventory.json. '
                         'Supply valid textbook metadata or adjust extraction; use a fresh output directory.')
