"""Currency-qualified quantities. Unknown jurisdiction never silently resolved."""
from dataclasses import dataclass,replace
import re
from .quantity_common import *
from ..rule_contracts import RuleSpec
from ..context.guards import ProtectedRegion
from ..verbalization.quantity import verbalize_count
from ..verbalization.cardinal import sign_prefix
REG=read_json(ROOT/'currencies.json')
@dataclass(frozen=True)
class Designation:
 code:str|None
 kind:str
 noun:str
ALIASES={}
for code,d in REG.items():
 for kind in ('major','minor'):
  for a in d[kind+'_aliases']:
   if a in ALIASES and ALIASES[a]!=Designation(code,kind,d[kind]):raise ValueError('duplicate_currency_alias')
   ALIASES[a]=Designation(code,kind,d[kind])
for aliases,noun,kind in [(['$','дол.','долар','долари','доларів','долара','dollar','dollars'],'USD.major','major'),(['£','фунт','фунти','фунтів','фунта'],'generic_pound','major'),(['¥'],'JPY.major','major'),(['¢','цент','центи','центів','цента','cent','cents'],'cent','minor')]:
 for a in aliases:ALIASES[a]=Designation(None,kind,noun)
# Yen sign can also denote yuan. No generic reading chosen without context.
AMBIGUOUS_NO_READING={'¥'}
U=alternatives(ALIASES); SIG=r'[+−-]';
def patterns(locale):
 n=numeric(locale);s=scale_pattern(locale);v=rf'{n}(?:{O}{s})?';q=rf'(?:{SIG}?{U}{O}{v}|{n}(?:{O}{s}{S}|{O}){U})';b=rf'{n}(?:{O}{s})?'
 return {'range':rf'{L}(?:{q}{SEP}{q}|{b}{SEP}{q}|{U}{O}{b}{SEP}{b}){R}', 'composite':rf'{L}{q}{S}{q}{R}', 'simple':rf'{L}{q}{R}'}
def part(raw,locale):
 v=rf'(?P<n>{numeric(locale)})(?:{O}(?P<scale>{scale_pattern(locale)}))?'
 for pat,pos in [(rf'(?P<sign>{SIG})?(?P<u>{U}){O}{v}','PREFIX'),(rf'(?P<n>{numeric(locale)})(?:{O}(?P<scale>{scale_pattern(locale)}){S}|{O})(?P<u>{U})','SUFFIX')]:
  m=re.fullmatch(pat,raw)
  if m:
   n=m['n'];sign=m.groupdict().get('sign');
   if sign and n[0] in '+-−':raise ValueError('double_monetary_sign')
   val=parse_value((sign or '')+n,locale);a=m['u'];return (val,ALIASES[a],a,m['scale'],pos)
 raise ValueError('invalid_money')
def attrs(p):
 v,d,a,s,pos=p;amount=exact(v,s);digits=REG[d.code]['digits'] if d.code else None
 if d.kind=='minor' and digits is not None:amount/=10**digits
 return {**v.attributes(),'currency_code':d.code,'currency_designation':a,'currency_position':pos,'unit_type':d.kind.upper(),'currency_fraction_digits':digits,'input_fraction_digits':v.scale if isinstance(v,NumericValue) else None,'numeric_scale':s,'semantic_value':str(amount) if d.code else None,'exact_input_amount':str(exact(v,s))}
def speech(p,c):
 v,d,a,s,pos=p;noun=NOUNS[d.noun]
 if d.code=='USD' and d.kind=='major':
  from ..resources.nouns import NounLexeme
  from types import MappingProxyType
  noun=NounLexeme('USD.qualified',noun.gender,MappingProxyType({k:x+' США' for k,x in noun.forms.items()}),MappingProxyType({k:MappingProxyType({c:x+' США' for c,x in r.items()}) for k,r in noun.paradigm.items()}))
 if a in AMBIGUOUS_NO_READING:raise ValueError('unresolved_currency_symbol')
 if s and d.kind!='major':raise ValueError('scaled_minor_unit_unsupported')
 if d.code and d.kind=='major' and not s and isinstance(v,NumericValue) and v.fractional_digits is not None:
  reg=REG[d.code];digits=reg['digits'];minor=reg['minor']
  if minor and v.scale==digits:
   return sign_prefix(v.sign)+verbalize_count(v.integer,noun,case=c)+' '+verbalize_count(int(v.fractional_digits),NOUNS[minor],case=c)
 return render_scaled(v,noun,s,c)
def monetary_context(m):
 return bool(re.search(r'(?<!\w)(?:ціна|вартість|коштує|сума|price|cost|amount)'+O+rf'(?:[:—–-]{O})?\Z',m.string[:m.start()],re.I))
def allowed(p,m):
 if p[2] in ('p','gr') and not monetary_context(m):raise ValueError('money_minor_alias_ambiguous')
 # Generic cent requires no currency assignment; generic bare pound likewise.
 return p
def composite_parts(raw,locale):
 q=patterns(locale)['simple'][len(L):-len(R)];mm=re.fullmatch(rf'(?P<a>{q}){S}(?P<b>{q})',raw)
 if not mm:raise ValueError('invalid_money_composite')
 return part(mm['a'],locale),part(mm['b'],locale)
def compatible(a,b):
 return a[1].code is not None and a[1].code==b[1].code and a[1].kind=='major' and b[1].kind=='minor'
def parse(kind,m,locale):
 raw=m[0]
 if kind=='simple':
  p=allowed(part(raw,locale),m);return RenderedQuantity(consensus(m,lambda c:speech(p,c)),attrs(p))
 if kind=='composite':
  a,b=composite_parts(raw,locale);v,w=a[0],b[0]
  # Qualified major currency resolves a generic minor designation only when
  # registry confirms the exact corresponding unit (e.g. USD + cents).
  if a[1].code and b[1].code is None and b[1].kind=='minor' and REG[a[1].code]['minor']==b[1].noun:
   b=(b[0],Designation(a[1].code,'minor',b[1].noun),*b[2:])
  if not compatible(a,b) or a[3] or b[3] or v.number_type!='CARDINAL' or w.number_type!='CARDINAL' or w.sign or w.integer>=10**REG[a[1].code]['digits']:raise ValueError('unsupported_money_composite')
  amount=Fraction(v.integer)+Fraction(w.integer,10**REG[a[1].code]['digits']);amount=-amount if v.sign in ('-','−') else amount
  return RenderedQuantity(consensus(m,lambda c:speech(a,c)+' '+speech(b,c)),{'quantity_type':'COMPOSITE','currency_code':a[1].code,'components':[attrs(a),attrs(b)],'semantic_value':str(amount)})
 for dash in re.finditer(SEP,raw):
  l,r=raw[:dash.start()],raw[dash.end():]
  try:
   try:a=part(l,locale)
   except ValueError:a=None
   try:b=part(r,locale)
   except ValueError:b=None
   shared=a is None or b is None
   if a is None and b is not None:a=(parse_value(l,locale),b[1],b[2],b[3],b[4])
   elif b is None and a is not None:b=(parse_value(r,locale),a[1],a[2],a[3],a[4])
   if a is None or b is None:continue
  except ValueError:continue
  allowed(a,m);allowed(b,m)
  if a[0].sign or b[0].sign or a[1]!=b[1] or a[3]!=b[3] or exact(a[0],a[3])>exact(b[0],b[3]) or {a[0].number_type,b[0].number_type}=={'DECIMAL','FRACTION'}:raise ValueError('unsupported_money_range')
  # Shared unit only if neither bound requires major/minor rendering.
  sa,sb=speech(a,Case.GEN),speech(b,Case.GEN)
  if shared and not a[3] and (a[0].number_type==b[0].number_type=='CARDINAL' or a[0].number_type==b[0].number_type=='FRACTION'):sa=bare(a[0],NOUNS[a[1].noun].gender,Case.GEN)
  elif shared and a[3]:sa=bare(a[0],NOUNS[SCALES[a[3]][0]].gender,Case.GEN)
  return RenderedQuantity(range_prefix(m)+sa+' до '+sb,{'quantity_type':'RANGE','shared_unit':shared,'currency_code':a[1].code,'lower':attrs(a),'upper':attrs(b)})
 raise ValueError('invalid_money_range')
def rule(kind):
 def pattern(locale,units):return patterns(locale)[kind]
 def parser(m,locale,units):return parse(kind,m,locale)
 return RuleSpec('MONEY.'+kind,'MONEY',{'range':480,'composite':475,'simple':470}[kind],pattern,parser,render)
RULES=tuple(rule(k) for k in ('range','composite','simple'))
def independent_pairs(text,locale):
 # Explicit different currencies are separate amounts, never converted. Split only
 # complete repeated designations; ASCII no-space dash can look like a sign.
 for kind in ('range','composite'):
  for m in re.finditer(patterns(locale)[kind],text):
   q=patterns(locale)['simple'][len(L):-len(R)]
   join=rf'(?:{SPACE}*[-–—]{SPACE}*)' if kind=='range' else S
   mm=re.fullmatch(rf'(?P<a>{q}){join}(?P<b>{q})',m[0])
   if not mm:continue
   try:a,b=(part(mm[k],locale) for k in ('a','b'))
   except ValueError:continue
   if a[1].code and b[1].code and a[1].code!=b[1].code and a[1].kind==b[1].kind=='major':
    if kind=='range' and mm[0][mm.end('a'):mm.start('b')]=='-':continue
    yield m.span(),tuple((m.start()+mm.start(k),m.start()+mm.end(k)) for k in ('a','b'))
def spans(text,locale):
 splits=dict(independent_pairs(text,locale))
 for kind,pat in patterns(locale).items():
  for m in re.finditer(pat,text):
   if m.span() in splits:
    yield from splits[m.span()];continue
   if kind=='composite':
    try:a,b=composite_parts(m[0],locale)
    except ValueError:yield m.span();continue
    if a[1].kind==b[1].kind:continue
   yield m.span()
def deferred_regions(text,loc):
 from ..locales import LOCALES
 n=numeric(LOCALES[loc]);pat=rf'(?<!\w)(?:{n}{O}{U}|{U}{O}{n}){O}/[\w²³]+(?:/[\w²³]+)*(?!\w)'
 accounting=rf'\({SPACE}*(?:{SIG}?{U}{O}{n}|{n}{O}{U}){SPACE}*\)'
 return tuple(ProtectedRegion(m.start(),m.end(),reason) for p,reason in ((pat,'deferred_unit_price'),(accounting,'deferred_accounting_notation')) for m in re.finditer(p,text))
