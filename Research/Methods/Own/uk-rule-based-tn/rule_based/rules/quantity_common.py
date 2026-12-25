"""Shared exact quantity helpers for Core MONEY and MEASURE rules."""
from fractions import Fraction
from functools import lru_cache
from dataclasses import dataclass,replace
import re
from ..patterns import SPACE, alternatives, number
from ..fraction_patterns import simple_fraction_pattern
from ..parsing.numeric import parse_number, NumericValue, MAX_INTEGER_DIGITS, MAX_FRACTION_DIGITS
from ..parsing.fraction import parse_fraction
from ..resources import ROOT,read_json,load_nouns
from ..resources.nouns import make_noun
from ..verbalization.quantity import verbalize_quantity
from ..verbalization.cardinal import verbalize_cardinal
from ..verbalization.decimal import verbalize_decimal
from ..verbalization.fraction import verbalize_fraction
from ..verbalization.morphology import Case
from .local_context import adjacent_cases
from ..context.suffix import literal_suffix
S=SPACE+'+';O=SPACE+'*';SEP=O+r'[-–—]'+O
L=r'(?<![\w./:+−-])';R=r'(?!\w|[./:][0-9]|[/·⋅^]|[²³])'
NOUNS={**load_nouns(),**{k:make_noun(k,v) for k,v in read_json(ROOT/'monetary_nouns.json').items()}}
SCALES={'тис.':('thousand',1000),'тис':('thousand',1000),'млн':('million',10**6),'млрд':('billion',10**9),'трлн':('trillion',10**12),'k':('thousand',1000),'K':('thousand',1000),'M':('million',10**6),'bn':('billion',10**9),'B':('billion',10**9),'tn':('trillion',10**12),'T':('trillion',10**12)}
def scale_pattern(locale):return alternatives([k for k in SCALES if k in ('тис.','тис','млн','млрд','трлн') or locale.decimal=='.'])
def numeric(locale):return rf'(?:{simple_fraction_pattern()}|{number(locale)})'
def parse_value(raw,locale,*,max_fraction_digits=MAX_FRACTION_DIGITS):
 if re.fullmatch(simple_fraction_pattern(),raw):return parse_fraction(raw,locale)
 try:return parse_number(raw,locale,max_fraction_digits=max_fraction_digits)
 except ValueError as exc:
  # Explicit unit/currency establishes a quantity. Keep the original surface;
  # padded integer components are not reclassified as digit sequences.
  if str(exc)!='leading_zero_or_digit_sequence':raise
  m=re.fullmatch(r'([+−-]?)(0+)([0-9]+)(.*)',raw)
  if not m or len(m[2]+m[3])>MAX_INTEGER_DIGITS or not re.fullmatch(r'(?:'+re.escape(locale.decimal)+r'[0-9]+)?',m[4]):raise
  return replace(parse_number(m[1]+(m[3].lstrip('0') or '0')+m[4],locale,max_fraction_digits=max_fraction_digits),original=raw)
def bare(v,gender,case):
 if v.number_type=='CARDINAL':return verbalize_cardinal(v,gender=gender,case=case)
 if v.number_type=='DECIMAL':return verbalize_decimal(v,case=case)
 return verbalize_fraction(v,case=case)
def render_scaled(v,noun,scale,case):
 if not scale:return verbalize_quantity(v,noun,case=case)
 key,_=SCALES[scale];return verbalize_quantity(v,NOUNS[key],case=case)+' '+noun.form('plural','genitive')
def exact(v,scale=None):return Fraction(v.exact)*(SCALES[scale][1] if scale else 1)
def context_cases(m):
 left=m.string[:m.start()]
 for p,c in [('протягом|упродовж',Case.GEN),('дорівнює',Case.DAT),('понад|за',Case.ACC)]:
  if literal_suffix(left,p.split('|'),boundary=r'(?<!\w)',required_space=True,separator=False):return {c}
 cases,found=adjacent_cases(m);return cases if found else {Case.NOM}
def consensus(m,render):
 forms={render(c) for c in context_cases(m)}
 if len(forms)!=1:raise ValueError('quantity_ambiguous_grammar')
 return forms.pop()
def range_prefix(m):
 left=m.string[:m.start()]
 if literal_suffix(left,('до','після','на','протягом'),boundary=r'(?<!\w)',required_space=True,separator=False):raise ValueError('quantity_range_context_unresolved')
 return '' if literal_suffix(left,('від',),boundary=r'(?<!\w)',required_space=True,separator=False) else 'від '
@dataclass(frozen=True)
class RenderedQuantity:
 replacement:str
 metadata:dict
 def attributes(self):return self.metadata

def render(v):return v.replacement
