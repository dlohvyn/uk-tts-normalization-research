"""Core lexical rules. Registry-driven meanings; conservative contextual spelling.
No inference of personal names, arbitrary acronyms or mixed-script identity.
"""
from dataclasses import dataclass
import re
from ..resources import ROOT, read_json
from ..patterns import SPACE
from ..rule_contracts import RuleSpec
from ..context.guards import ProtectedRegion
from ..punctuation import terminal_dot, line_boundary, POLICIES

_TEMPORAL_LABEL = re.compile(r'(?<!\w)(?:год:хв(?::с)?|хв:с)(?!\w)')

MODES={'EXPAND','SPELL_LETTERS','READ_AS_WORD','KEEP'}
UK='АБВГҐДЕЄЖЗИІЇЙКЛМНОПРСТУФХЦЧШЩЬЮЯ'
EN='ABCDEFGHIJKLMNOPQRSTUVWXYZ'

@dataclass(frozen=True)
class LexicalValue:
    replacement: str
    metadata: dict
    def attributes(self): return self.metadata

def render(v): return v.replacement

class LexicalRegistry:
    """Load replaceable JSON resources, validate duplicates and reading contracts."""
    def __init__(self, directory=ROOT):
        self.alphabets=read_json(directory/'alphabet_names.json')
        if set(self.alphabets)!= {'uk','en-GB','en-US'} or any(set(self.alphabets[k])!=set(UK if k=='uk' else EN) for k in self.alphabets):
            raise ValueError('invalid alphabet inventory')
        if any(not isinstance(v,str) or not v.strip() for a in self.alphabets.values() for v in a.values()):raise ValueError('invalid letter name')
        self.abbreviations=self._load(directory/'abbreviations.json',True)
        self.initialisms=self._load(directory/'initialisms.json',False)
    def _load(self,path,abb):
        out={}; ids=set()
        for row in read_json(path):
            if row['id'] in ids or not row['aliases'] or not row['source']:raise ValueError('invalid or duplicate lexical entry')
            ids.add(row['id'])
            if row['language'] not in ('uk','en'):raise ValueError('invalid lexical language')
            if abb:
                if not row['readings']:raise ValueError('empty readings')
                for opt in row['readings']:
                    if not isinstance(opt['output'],str) or not opt['output'].strip():raise ValueError('empty reading')
                    for side in ('left','right'):
                        if side in opt:re.compile(opt[side])
            elif row['mode'] not in MODES-{'KEEP'}:raise ValueError('invalid initialism reading mode')
            for alias in row['aliases']:
                key=canonical(alias)
                if not key or key in out:raise ValueError('duplicate lexical alias: '+key)
                out[key]=row
        return out

def canonical(s):return re.sub(r'[ \u00a0\u202f]+',' ',s)
def alias_pattern(mapping):
    return '(?:'+'|'.join(re.escape(s).replace(r'\ ',SPACE+'+') for s in sorted(mapping,key=lambda s:(-len(s),s)))+')'

def language_for(s):
    chars=s.replace(' ','').upper()
    if all(c in UK for c in chars):return 'uk'
    if all(c in EN for c in chars):return 'en'
    raise ValueError('unknown_or_mixed_alphabet')

class LexicalRules:
    def __init__(self,registry=None,*,latin_names='en-GB',initialism_mode=None,punctuation_policy='legacy'):
        self.registry=registry or LexicalRegistry()
        if latin_names not in ('en-GB','en-US'):raise ValueError('invalid Latin reading locale')
        if initialism_mode not in (None,'SPELL_LETTERS','EXPAND','READ_AS_WORD','KEEP'):raise ValueError('invalid initialism reading policy')
        if punctuation_policy not in POLICIES:raise ValueError('unknown punctuation policy')
        self.punctuation_policy=punctuation_policy
        self.latin_names=latin_names;self.initialism_mode=initialism_mode
        self.abb_pattern=r'(?<![\w/])'+alias_pattern(self.registry.abbreviations)+r'(?![\w/])'
        self.known_pattern=r'(?<!\w)'+alias_pattern(self.registry.initialisms)+r'(?!\w)'
        self.initial_pattern=rf'(?<!\w)[{UK}]\.(?!\w)'
        self.sequence_pattern=rf'(?<!\w)(?:[{UK}](?:{SPACE}+[{UK}]){{1,15}}|[{EN}](?:{SPACE}+[{EN}]){{1,15}}|[{UK}{EN}]+|[{UK.lower()}{EN.lower()}])(?!\w)'
    def spell(self,raw,lang):
        alphabet=self.registry.alphabets['uk' if lang=='uk' else self.latin_names]
        chars=canonical(raw).replace(' ','').upper()
        try:return ' '.join(alphabet[c] for c in chars)
        except KeyError as exc:raise ValueError('unsupported_letter_identity') from exc
    def value(self,raw,output,mode,lang,entry,**extra):
        return LexicalValue(output,{'reading_mode':mode,'language':lang,'letter_name_locale':'uk' if lang=='uk' else self.latin_names,'entry_id':entry,**extra})
    def abbreviation(self,m,loc,units):
        raw=m[0]; row=self.registry.abbreviations[canonical(raw)]
        left=m.string[:m.start()];right=m.string[m.end():]
        options={x['output'] for x in row['readings'] if ('left' not in x or re.search(r'(?<!\w)(?:'+x['left']+r')\Z',left)) and ('right' not in x or re.match(x['right'],right))}
        if len(options)!=1:raise ValueError('abbreviation_ambiguous_meaning')
        out=options.pop()
        if raw[0].isupper():out=out[0].upper()+out[1:]
        dot=False
        if raw.endswith('.'):
            # End of input or closing punctuation followed by end of input.
            # Capitalized next token can start a sentence or be a proper noun;
            # only known titles allow the latter without a sentence dot.
            if terminal_dot(right) or (self.punctuation_policy=='preserve_terminal' and not row['title'] and line_boundary(right)):dot=True
            elif re.match(r'\s+[А-ЯІЇЄҐA-Z]',right) and not row['title']:
                raise ValueError('abbreviation_sentence_boundary_ambiguous')
        # For standalone unit names, do not guess oblique morphology.
        if row['id'] not in ('region','editor','etc','similar','like','others') and re.search(r'(?<!\w)(?:до|від|без|після|перед|з|із|у|в|на)\s+\Z',left,re.I):
            raise ValueError('abbreviation_grammar_unresolved')
        return self.value(raw,out+('.' if dot else ''),'EXPAND',row['language'],row['id'],sentence_dot=dot)
    def initial_context(self,m):
        # A sequence of initials before a capitalized surname, or a single
        # initial before a surname. No full name invention. Require surname shape.
        left=m.string[:m.start()]; right=m.string[m.end():]
        surname=bool(re.match(rf'(?:{SPACE}*[{UK}]\.)*{SPACE}+[А-ЯІЇЄҐ][а-яіїєґ’ʼ-]{{2,}}\b',right))
        return surname and bool(re.search(rf'[{UK}]\.{SPACE}*\Z',left) or re.match(rf'{SPACE}*[{UK}]\.',right) or re.search(r'(?<!\w)(?:ім’я|ініціал|автор)\s+\Z',left,re.I))
    def initial(self,m,loc,units):
        if not self.initial_context(m):raise ValueError('initial_context_required')
        return self.value(m[0],self.spell(m[0][0],'uk'),'SPELL_LETTERS','uk','personal_initial')
    def known(self,m,loc,units):
        raw=m[0];row=self.registry.initialisms[raw];mode=self.initialism_mode or row['mode']
        if mode=='KEEP':raise ValueError('lexical_keep_pronunciation_unspecified')
        if raw=='IT' and not self.sequence_allowed(m):raise ValueError('initialism_ambiguous_reading')
        if mode=='SPELL_LETTERS':out=row.get('output') if row['mode']=='SPELL_LETTERS' and 'output' in row else self.spell(raw,row['language'])
        elif mode=='EXPAND':
            if not row.get('expansion'):raise ValueError('lexical_expansion_unavailable')
            if m.string[:m.start()].strip() or m.string[m.end():].strip(' .!?'):raise ValueError('lexical_expansion_context_unresolved')
            out=row['expansion']
        elif mode=='READ_AS_WORD':
            if row['mode']!='READ_AS_WORD':raise ValueError('lexical_word_reading_unavailable')
            out=row.get('output',raw)
        return self.value(raw,out,mode,row['language'],row['id'])
    def sequence_allowed(self,m):
        raw=m[0];left=m.string[:m.start()];right=m.string[m.end():]
        try:language_for(canonical(raw))
        except ValueError:return False
        # Require explicit metalinguistic context for arbitrary letter sequences.
        # For a single letter, support independent enumerations following a cue.
        cue=r'(?<!\w)(?:літера|літеру|літери|буква|букву|букви|послідовність літер|letters?|letter sequence)\s*(?:[:—]\s*)?(?:[А-ЯІЇЄҐA-Z](?:\s*[,;]\s*|\s+і\s+|\s+та\s+))*\Z'
        if re.search(cue,left,re.I):return True
        if len(raw)==1 and raw.upper() not in 'АІУВЗОЙЯAIVXLCDMKT' and not (left+right).strip(' .!?«»“”\"()'):
            return True
        if raw in ('Т','X','Y') and re.match(r'-(?:подібний|подібна|подібне|подібні)\b',right):return True
        return False
    def sequence(self,m,loc,units):
        if not self.sequence_allowed(m):raise ValueError('letter_context_required')
        lang=language_for(canonical(m[0]));return self.value(m[0],self.spell(m[0],lang),'SPELL_LETTERS',lang,'explicit_letter_sequence')
    def guard(self,ctx,spec):
        if spec.semiotic_class not in ('ABBREVIATION','LETTERS'):return None
        # A format label is recognition metadata, not an independent lexical reading.
        if any((m := _TEMPORAL_LABEL.match(ctx.source, pos)) is not None and ctx.end <= m.end()
               for pos in range(max(0, ctx.end - 8), ctx.start + 1)):return 'temporal_format_label'
        if spec.id=='LETTERS.registry' and ctx.original=='PIN' and re.match(r'-код\s*(?:[:—–-]\s*)?[0-9]',ctx.source[ctx.end:]):return 'deferred_identifier_label'
        if spec.id not in ('ABBREVIATION.initial','LETTERS.sequence'):return None
        pat=self.initial_pattern if spec.id=='ABBREVIATION.initial' else self.sequence_pattern
        m=re.compile(pat).match(ctx.source,ctx.start)
        if not m or m.end()!=ctx.end:return 'lexical_shape_mismatch'
        allowed=self.initial_context(m) if spec.id=='ABBREVIATION.initial' else self.sequence_allowed(m)
        return None if allowed else 'lexical_context_required'
    def rules(self):
        def r(id,priority,pat,parse):return RuleSpec(id,id.split('.')[0],priority,lambda l,u:pat,parse,render)
        return (r('ABBREVIATION.graphic',85,self.abb_pattern,self.abbreviation),r('ABBREVIATION.initial',86,self.initial_pattern,self.initial),r('LETTERS.registry',84,self.known_pattern,self.known),r('LETTERS.sequence',83,self.sequence_pattern,self.sequence))
    def deferred_regions(self,text,locale_id):
        # Alphanumeric identifiers and mixed script sequences: preserve only
        # explicit narrow shapes, without attempting extension normalization.
        pats=[(r'(?<!\w)(?:Ан|USB|HDMI|PIN)-[0-9]+(?!\w)','deferred_lexical_identifier'),(r'(?<!\w)[A-Za-zА-Яа-яІіЇїЄєҐґ]+(?!\w)','mixed_script')]
        result=[]
        for pat,reason in pats:
            for m in re.finditer(pat,text):
                if reason=='mixed_script' and not (re.search('[A-Za-z]',m[0]) and re.search('[А-Яа-яІіЇїЄєҐґ]',m[0])):continue
                result.append(ProtectedRegion(*m.span(),reason))
        return tuple(result)

DEFAULT_LEXICAL=LexicalRules()
