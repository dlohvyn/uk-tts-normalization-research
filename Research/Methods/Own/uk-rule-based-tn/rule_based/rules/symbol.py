"""Standalone symbol readings, separate from punctuation and compound entities.
Names are provisional Ukrainian readings, not Unicode-wide verbalization.
"""
import re
from pathlib import Path
from ..resources import ROOT, read_json
from ..patterns import SPACE, alternatives
from ..rule_contracts import RuleSpec
from ..context.guards import ProtectedRegion
from .lexical import LexicalValue, render
from .local_context import adjacent_cases

# Explicit metalinguistic context; no arbitrary punctuation substitution.
NAMED = re.compile(r'(?<!\w)(?:символ|символи|знак|знаки|клавіша|клавішу|позначка|позначку|symbol|sign|key)\s*(?:[:—]\s*)?[«“"]?\Z', re.I)
# Unambiguous lowercase Ukrainian conjunction context only. Proper names,
# letter enumeration, Latin brand names and mathematics need other policies.
CONJ_LEFT = re.compile(r'(?<!\w)[а-яіїєґ]{2,}\s+\Z')
CONJ_RIGHT = re.compile(r'\s+[а-яіїєґ]{2,}(?!\w)')
CASES = {'genitive','dative','instrumental','locative','nominative','accusative','vocative'}

class SymbolRules:
    def __init__(self, path=None, *, mode='READ_SYMBOL'):
        if mode not in ('READ_SYMBOL','KEEP'): raise ValueError('invalid symbol reading mode')
        self.mode=mode
        self.entries={}
        for row in read_json(Path(path) if path else ROOT/'symbols.json'):
            raw=row['symbol']
            if not isinstance(raw,str) or not raw or any(c.isalnum() or c.isspace() for c in raw) or raw in self.entries:
                raise ValueError('invalid or duplicate symbol')
            if not isinstance(row['name'],str) or not row['name'].strip():raise ValueError('invalid symbol reading')
            if not isinstance(row['group'],str) or not row['group']:raise ValueError('invalid symbol group')
            if any(k not in CASES or not isinstance(v,str) or not v.strip() for k,v in row.get('forms',{}).items()):raise ValueError('invalid symbol forms')
            self.entries[raw]=row
        if not self.entries:raise ValueError('empty symbol registry')
        # Longest registered group first; do not fragment repeated signs.
        self.pattern=alternatives(self.entries)
        self.compiled=re.compile(self.pattern)
        self.chars=set(''.join(self.entries))
    def reading_kind(self,m):
        raw=m[0];row=self.entries[raw];left=m.string[:m.start()];right=m.string[m.end():]
        # Do not consume subparts of unregistered repetitions or decoration.
        named = bool(NAMED.search(left))
        # In an explicitly named symbol, a different following sentence mark
        # is external punctuation, not a repeated symbol.
        if (left and left[-1] in self.chars):return None
        if right and right[0] in self.chars and not (named and right[0] in '.,;:!?' and right[0] not in raw):return None
        if named:return 'named'
        if row.get('explicit_only'):return None
        if row.get('conjunction') and CONJ_LEFT.search(left) and CONJ_RIGHT.match(right):return 'conjunction'
        if row.get('reference') and re.match(r'\s+[0-9]',right):return 'reference'
        if not (left+right).strip(' \t\r\n\u00a0\u202f«»“”"'):return 'isolated'
        # Legal marks between a preceding word and whitespace/end: no need
        # to turn typography or attached trademark marks into detached words.
        return None
    def guard(self,ctx,spec):
        if spec.semiotic_class!='SYMBOL':return None
        m=self.compiled.match(ctx.source,ctx.start)
        if m is None or m.end()!=ctx.end or self.reading_kind(m) is None:return 'symbol_context_required'
        return None
    def parse(self,m,locale,units):
        row=self.entries[m[0]];kind=self.reading_kind(m)
        if kind is None:raise ValueError('symbol_context_required')
        if self.mode=='KEEP':raise ValueError('symbol_keep_pronunciation_unspecified')
        out=row['name'];case='nominative'
        if kind=='conjunction':out=row['conjunction']
        if kind=='reference' and row.get('forms'):
            cases,found=adjacent_cases(m)
            if found:
                values={row['forms'].get(c.value, out if c.value in ('nominative','accusative') else None) for c in cases}
                if len(values)!=1 or None in values:raise ValueError('symbol_ambiguous_grammar')
                out=values.pop();case=next(iter(cases)).value if len(cases)==1 else None
        meta={'reading_mode':'READ_SYMBOL','symbol':m[0],'symbol_group':row['group'],'reading_kind':kind,'components':list(m[0]),'case':case,'language':'uk'}
        if 'currency_code' in row:meta['currency_code']=row['currency_code']
        return LexicalValue(out,meta)
    def rules(self):
        return (RuleSpec('SYMBOL.registry','SYMBOL',80,lambda l,u:self.pattern,self.parse,render),)
    def deferred_regions(self,text,locale_id):
        # Narrow extension protection, not an ELECTRONIC or MATH parser.
        # Protect complete compact references until separator insertion policy
        # is audited; numeric subspans must not produce glued words.
        patterns=(
          (r'(?<!\w)(?:№|§+|¶|©)[0-9]+(?:[–-][0-9]+)?(?!\w)','deferred_compact_reference'),
          (r'(?<![\w@])[\w.+-]+@[\w-]+(?:\.[\w-]+)+','deferred_electronic_email'),
          (r'(?<!\w)https?://[^\s<>«»]+','deferred_electronic_url'),
          (r'(?<!\w)[@#][\w]+','deferred_electronic_or_tag'),
          (r'(?<!\w)§{3,}\s+[0-9]+(?:[–-][0-9]+)?(?!\w)','unsupported_reference_repetition'),
          # Extend legacy numeric scanner only for uncovered operator shapes.
          (r'(?<![\w.,:])(?:[0-9]+(?:[.,][0-9]+)?|[A-Za-z])(?:\s*[=±<>≤≥^]\s*(?:[0-9]+(?:[.,][0-9]+)?|[A-Za-z]))+(?![\w.,:])','deferred_math_expression'),
          (r'(?<!\w)[A-Za-z]\s*[+−×÷*/-]\s*[0-9]+(?![\w.,:])','deferred_math_expression'),
        )
        return tuple(ProtectedRegion(*m.span(),reason) for p,reason in patterns for m in re.finditer(p,text))

DEFAULT_SYMBOL=SymbolRules()
