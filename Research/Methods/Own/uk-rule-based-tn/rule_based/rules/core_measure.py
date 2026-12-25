"""Core-only measurement extensions; legacy registry untouched."""
import re
from .quantity_common import *
from ..rule_contracts import RuleSpec
from ..resources import UnitLexeme
PAIRS={('meter','centimeter'):100,('kilometer','meter'):1000,('kilogram','gram'):1000,('liter','milliliter'):1000,('foot','inch'):12}
def patterns(locale,units):
 u=alternatives(a for a,v in units.items() if v.category=='measurement');n=numeric(locale);sc=scale_pattern(locale);q=rf'{n}(?:{S}{sc}{S}|{O}){u}';b=rf'{n}(?:{S}{sc})?'
 return {'range':rf'{L}(?:{q}{SEP}{q}|{b}{SEP}{q}){R}', 'composite':rf'{L}{q}{S}{q}{R}','simple':rf'{L}{q}{R}'}
def part(raw,locale,units):
 u=alternatives(a for a,v in units.items() if v.category=='measurement');m=re.fullmatch(rf'(?P<n>{numeric(locale)})(?:{S}(?P<scale>{scale_pattern(locale)}){S}|{O})(?P<u>{u})',raw)
 if not m:raise ValueError('invalid_measure')
 return parse_value(m['n'],locale),units[m['u']],m['u'],m['scale']
def attrs(p):
 v,u,a,s=p;return {**v.attributes(),'unit':u.id,'unit_alias':a,'unit_coverage':u.coverage,'numeric_scale':s,'exact_quantity':str(exact(v,s))}
def speech(p,c):
 v,u,_,s=p;return render_scaled(v,u.noun,s,c)
def parse(kind,m,locale,units):
 raw=m[0]
 if kind=='simple':
  p=part(raw,locale,units);return RenderedQuantity(consensus(m,lambda c:speech(p,c)),attrs(p))
 if kind=='composite':
  # Named captures use same lexical definition as discovery.
  q=patterns(locale,units)['simple'][len(L):-len(R)];mm=re.fullmatch(rf'(?P<a>{q}){S}(?P<b>{q})',raw)
  a,b=(part(mm[k],locale,units) for k in ('a','b'));v,w=a[0],b[0];limit=PAIRS.get((a[1].id,b[1].id))
  if limit is None or any(p[3] or p[0].number_type!='CARDINAL' for p in (a,b)) or w.sign or w.integer>=limit:raise ValueError('unsupported_measure_composite')
  return RenderedQuantity(consensus(m,lambda c:speech(a,c)+' '+speech(b,c)),{'quantity_type':'COMPOSITE','components':[attrs(a),attrs(b)]})
 # Find separator by trying all dash occurrences; signs on bounds deferred.
 for dash in re.finditer(SEP,raw):
  l,r=raw[:dash.start()],raw[dash.end():]
  try:
   b=part(r,locale,units)
   try:a=part(l,locale,units);shared=False
   except ValueError:
    a=(parse_value(l,locale),b[1],b[2],b[3]);shared=True
  except ValueError:continue
  if a[0].sign or b[0].sign or a[1].id!=b[1].id or a[3]!=b[3] or exact(a[0],a[3])>exact(b[0],b[3]):raise ValueError('unsupported_measure_range')
  if {a[0].number_type,b[0].number_type}=={'DECIMAL','FRACTION'}:raise ValueError('mixed_fraction_decimal_range')
  left=bare(a[0],NOUNS[SCALES[a[3]][0]].gender if a[3] else a[1].gender,Case.GEN) if shared else speech(a,Case.GEN)
  return RenderedQuantity(range_prefix(m)+left+' до '+speech(b,Case.GEN),{'quantity_type':'RANGE','shared_unit':shared,'lower':attrs(a),'upper':attrs(b)})
 raise ValueError('invalid_measure_range')
def rule(kind):
 def pattern(locale,units):return patterns(locale,units)[kind]
 def parser(m,locale,units):return parse(kind,m,locale,units)
 return RuleSpec('MEASURE.'+('simple_quantity' if kind=='simple' else kind),'MEASURE',{'range':460,'composite':455,'simple':300}[kind],pattern,parser,render)
RULES=tuple(rule(k) for k in ('range','composite','simple'))
def spans(text,locale,units):
 for kind,pat in patterns(locale,units).items():
  for m in re.finditer(pat,text):
   if kind=='composite':
    q=patterns(locale,units)['simple'][len(L):-len(R)]
    mm=re.fullmatch(rf'(?P<a>{q}){S}(?P<b>{q})',m[0])
    if mm:
     try:a,b=(part(mm[k],locale,units) for k in ('a','b'))
     except ValueError:pass
     else:
      x,y=a[1].id,b[1].id
      # Same-family reversed/overflow pairs stay protected, unlike unrelated dimensions.
      if x!=y and (x,y) not in PAIRS and (y,x) not in PAIRS:continue
   yield m.span()
