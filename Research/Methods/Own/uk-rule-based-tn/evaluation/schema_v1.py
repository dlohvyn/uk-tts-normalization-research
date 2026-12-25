"""Executable subset of the frozen TN Dataset Schema v1.0.
This is structural validation, NOT linguistic validation or approval of gold.
Reserved component/reading-policy encodings remain opaque.
"""
from rule_based.rule_contracts import CORE_CLASSES
from rule_based.locales import LOCALES
FEATURES = frozenset('GROUPED SIGNED SCALED RANGE SHARED_UNIT LEADING_ZEROS TRAILING_ZEROS ROMAN'.split())
FORMS = frozenset(('NUM','WORD','SYMBOL'))


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def validate_record(row):
    require(isinstance(row,dict), 'record must be an object')
    require(isinstance(row.get('id'),str) and bool(row['id'].strip()), 'nonempty id required')
    require(isinstance(row.get('text'),str), 'text must be a string')
    require(isinstance(row.get('spans'),list), 'spans must be an array')
    cursor=0
    for s in row['spans']:
        require(isinstance(s,dict), 'span must be an object')
        a,b=s.get('start'),s.get('end')
        require(type(a) is int and type(b) is int and cursor<=a<b<=len(row['text']), 'invalid or overlapping code-point offsets')
        cursor=b
        require(isinstance(s.get('class'),str) and s['class'] in CORE_CLASSES, 'invalid Core class')
        require('locale' not in s or isinstance(s['locale'],str) and s['locale'] in LOCALES, 'invalid input locale')
        require(isinstance(s.get('targets'),list) and bool(s['targets']), 'targets must be a nonempty array')
        for t in s['targets']:
            require(isinstance(t,dict) and isinstance(t.get('text'),str), 'target text required')
            require('reading_mode' not in t or isinstance(t['reading_mode'],str) and bool(t['reading_mode']), 'reading mode must be a nonempty string')
        if 'structural_pattern' in s:
            require(isinstance(s['structural_pattern'],str) and all(f in FORMS for f in s['structural_pattern'].split('_')), 'invalid structural pattern')
        if 'features' in s:
            f=s['features'];require(isinstance(f,list) and all(isinstance(x,str) and x in FEATURES for x in f) and len(set(f))==len(f), 'invalid features')
        if 'coverage_ids' in s:
            require(isinstance(s['coverage_ids'],list) and all(isinstance(x,str) for x in s['coverage_ids']), 'coverage IDs must be strings')
    return row


def validate_dataset(rows):
    seen=set()
    for row in rows:
        validate_record(row); require(row['id'] not in seen,'duplicate record id: '+row['id']);seen.add(row['id'])
    return rows


def preferred_text(row):
    parts=[];cursor=0
    for s in row['spans']:
        parts.extend((row['text'][cursor:s['start']],s['targets'][0]['text']));cursor=s['end']
    return ''.join(parts)+row['text'][cursor:]


def compatible_text(row, output):
    """Text-only match with explicitly independent per-span references.
    Uses reachable output positions, not Cartesian enumeration. Dependent
    alternatives are NOT supported; caller must use a compatible manifest.
    """
    positions={0};cursor=0
    for s in row['spans']:
        gap=row['text'][cursor:s['start']]
        positions={p+len(gap) for p in positions if output.startswith(gap,p)}
        positions={p+len(t['text']) for p in positions for t in s['targets'] if output.startswith(t['text'],p)}
        if not positions:return False
        cursor=s['end']
    return any(output[p:]==row['text'][cursor:] for p in positions)
