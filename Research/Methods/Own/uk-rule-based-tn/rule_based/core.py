"""Opt-in functional Standard Core profile. Legacy default remains unchanged."""
import re
from .engine import Normalizer
from .registry import RuleRegistry
from .rules import DEFAULT_REGISTRY, ordinal, fraction, digit, date, temporal, core_measure, money, core_numeric
from .context.guards import GuardConfig, ProtectedRegion, slash_tail_regions, merge_regions
from .fraction_patterns import simple_fraction_pattern
from .patterns import SPACE, alternatives
from .resources import load_guard_aliases, ROOT, load_units
from .locales import LOCALES
from functools import lru_cache
from contextvars import ContextVar
from bisect import bisect_right
from .rules.lexical import DEFAULT_LEXICAL, LexicalRules, LexicalRegistry
from .rules.symbol import DEFAULT_SYMBOL, SymbolRules

NUMERIC_CORE_REGISTRY=RuleRegistry((*core_numeric.RULES,*core_measure.RULES,*money.RULES,ordinal.RULE,ordinal.ROMAN_RULE,ordinal.PAGE_RULE,fraction.RULE,digit.RULE,*date.RULES,*temporal.RULES))

CORE_REGISTRY=RuleRegistry((*NUMERIC_CORE_REGISTRY.rules,*DEFAULT_LEXICAL.rules(),*DEFAULT_SYMBOL.rules()))

@lru_cache(maxsize=3)
def _deferred_patterns(locale_id):
    # Protect whole ordinal ranges even if the legacy scanner recognizes two
    # separate suffix-bearing endpoints. This is a deferred format, not two spans.
    suffix=r'(?:-[^\W\d_]+|st|nd|rd|th)'
    endpoint=rf'[0-9]+(?:{SPACE}[0-9]{{3}}|,[0-9]{{3}})*{suffix}?'
    # Both plain numeric ranges are already protected by legacy scanner; restrict
    # this extra guard to at least one explicit ordinal ending.
    marked=rf'[0-9]+(?:{SPACE}[0-9]{{3}}|,[0-9]{{3}})*{suffix}'
    sep=rf'{SPACE}*[-–—]{SPACE}*'
    ranges=re.compile(rf'(?<!\w)(?:{marked}{sep}{endpoint}|{endpoint}{sep}{marked})(?!\w)')
    aliases=load_guard_aliases()
    # Extra oblique spelled-out money/duration units not in legacy scanner.
    words=set().union(*aliases.values())|{'долара','гривні','гривнею','копійки','фунта','цента','злотого','єни',
        'року','місяця','тижня','дня','години','хвилини','секунди','літра','тонни','метра','кілограма'}
    f=simple_fraction_pattern()
    composite=re.compile(rf'(?<!\w){f}{SPACE}*{alternatives(words)}(?!\w)')
    # malformed slash chains and adjacent letter tails, including fractions
    # not starting at an ASCII digit (e.g. a vulgar fraction plus unknown tail).
    tail=re.compile(rf'(?<!\w){f}(?:[/⁄∕][\w]+|[^\W\d_][\w]*)(?!\w)')
    # The ORDINAL specification assigns calendar positions to DATE. Protect
    # the most evident cases until DATE rules own the complete span.
    calendar_words=('століття','столітті','століттям','тисячоліття','тисячолітті',
        'роки','роках','років','року','рік','році','роком','century','millennium','decade')
    calendar_period=re.compile(rf'(?<!\w)(?:[IVXLCDM]+|{marked}){SPACE}+{alternatives(calendar_words)}(?!\w)',re.I)
    month_words=('січня','лютого','березня','квітня','травня','червня','липня','серпня','вересня','жовтня','листопада','грудня',
        'січ','лют','бер','квіт','трав','черв','лип','серп','вер','жовт','лист','груд',
        'January','February','March','April','May','June','July','August','September','October','November','December',
        'Jan','Feb','Mar','Apr','Jun','Jul','Aug','Sep','Sept','Oct','Nov','Dec')
    month=alternatives(month_words)+r'\.?(?!\w)'
    ordinal_day=re.compile(rf'(?<!\w)(?:{marked}{SPACE}+{month}(?:,?{SPACE}+[0-9]{{2,4}}(?:{SPACE}+року)?)?|{month}{SPACE}+{marked}(?:,?{SPACE}+[0-9]{{2,4}})?)',re.I)
    roman_range=re.compile(rf'(?<!\w)[IVXLCDM]+{sep}[IVXLCDM]+(?!\w)')
    return ((calendar_period,'deferred_calendar_period'),(ordinal_day,'deferred_ordinal_date'),(roman_range,'deferred_roman_range'),(ranges,'deferred_ordinal_range'),(composite,'deferred_fraction_composite'),(tail,'unsupported_fraction_tail'))


# Only the current normalization owns these immutable structural facts.
# No document content is retained across calls; nested calls get their own scope.
_FACTS = ContextVar('core_structural_facts', default=None)

class _CoreNormalizer(Normalizer):
    def inspect_candidates(self, text):
        token = _FACTS.set({})
        try:
            return super().inspect_candidates(text)
        finally:
            _FACTS.reset(token)


def _facts(text, locale_id, units):
    cache = _FACTS.get()
    key = (text, locale_id, id(units))
    if cache is not None and key in cache:
        return cache[key]
    locale = LOCALES[locale_id]
    value = (tuple(date.calendar_spans(text,locale_id)),
             tuple(temporal.temporal_spans(text,locale_id)),
             tuple(core_measure.spans(text,locale,units)),
             tuple(money.spans(text,locale)))
    if cache is not None:
        cache[key] = value
    return value


class _Containment:
    def __init__(self, intervals):
        self.starts = []
        self.max_ends = []
        end = -1
        for a,b in sorted(intervals):
            self.starts.append(a)
            end = max(end,b)
            self.max_ends.append(end)
    def contains(self,a,b):
        i = bisect_right(self.starts,a)-1
        return i >= 0 and self.max_ends[i] >= b


def deferred_regions(text,locale_id,units=None):
    units=units or load_units(ROOT/'core_units.json')
    calendar, temporal_regions, measure_regions, money_regions = _facts(text,locale_id,units)
    calendar_index = _Containment(calendar)
    quantity_index = _Containment(temporal_regions+measure_regions+money_regions)
    return tuple(ProtectedRegion(m.start(),m.end(),reason)
                 for pattern,reason in _deferred_patterns(locale_id) for m in pattern.finditer(text)
                 if not (reason in {'deferred_calendar_period','deferred_ordinal_date','unsupported_fraction_tail'}
                         and calendar_index.contains(m.start(),m.end()))
                 and not (reason=='deferred_fraction_composite' and quantity_index.contains(m.start(),m.end())))


# Core-only adapter: union calendar envelopes with existing scanner recognition.
# The legacy scanner and execution algorithms remain unchanged.
class _Span:
    def __init__(self,a,b): self._span=(a,b)
    def span(self): return self._span


class _CoreScanner:
    def __init__(self,base,locale_id,units): self.base=base; self.locale_id=locale_id; self.units=units
    def finditer(self,text):
        calendar, temporal_regions, measure_regions, money_regions = _facts(text,self.locale_id,self.units)
        independent=dict(money.independent_pairs(text,LOCALES[self.locale_id]))
        base=[]
        ordered_calendar = sorted(calendar)
        active_calendar = []
        next_calendar = 0
        for m in self.base.finditer(text):
            a,b=m.span()
            if (a,b) in independent:
                base.extend(independent[a,b]);continue
            # DATE + TIME are separate entities. Split only an exact numeric
            # full-date prefix followed by a standalone clock shape.
            while next_calendar < len(ordered_calendar) and ordered_calendar[next_calendar][0] <= a:
                active_calendar.append(ordered_calendar[next_calendar]); next_calendar += 1
            active_calendar = [(x,y) for x,y in active_calendar if y > a]
            splits=[(x,y) for x,y in active_calendar if x<=a<y<b and
                    any(date.COMPILED[k].fullmatch(text[x:y]) and date.COMPILED[k].fullmatch(text[x:y]).groupdict().get('year') for k in ('iso','numeric','named_dmy','named_mdy')) and
                    re.fullmatch(rf'{SPACE}+[0-9]{{1,2}}:[0-9]{{2}}(?::[0-9]{{2}})?',text[y:b])]
            if splits:
                _,y=max(splits,key=lambda p:p[1]); z=y
                while text[z] in (' ','\u00a0','\u202f'): z+=1
                base.extend(((a,y),(z,b)))
            else: base.append((a,b))
        envelopes,_=merge_regions(tuple(base)+calendar+temporal_regions+measure_regions+money_regions+tuple(core_numeric.spans(text,LOCALES[self.locale_id])),())
        return (_Span(a,b) for a,b in envelopes)


def calendar_deferred_regions(text,locale_id,units=None):
    # Explicitly unsupported DATE ranges and machine timestamps must not split.
    # A unit-qualified decimal duration range in an English input locale can
    # contain a dot-separated shape that looks like a DATE range. Release the
    # smaller calendar guard only for an explicit unit range with no calendar cue.
    ranges=[m.span() for m in re.finditer(temporal.patterns(locale_id)['duration_range'],text)
            if ':' not in m[0] and temporal._allowed('duration_range',m[0],text[:m.start()])
            and not date._cue(text[:m.start()],'calendar_left')]
    units=units or load_units(ROOT/'core_units.json')
    for pat in (core_measure.patterns(LOCALES[locale_id],units)['range'],money.patterns(LOCALES[locale_id])['range']):
        ranges.extend(m.span() for m in re.finditer(pat,text) if not date._cue(text[:m.start()],'calendar_left'))
    # Numeric-only dot ranges overlap potential DATE ranges. Release only for
    # explicit numeric cues or a scale marker, never for a calendar cue.
    numeric_ranges=[m.span() for m in re.finditer(core_numeric.patterns(LOCALES[locale_id])['range'],text)
                    if not date._cue(text[:m.start()],'calendar_left') and
                    (core_numeric.cue(text[:m.start()],core_numeric.CUES['quantity_left']) or m['scale'])]
    range_index = _Containment(ranges)
    numeric_index = _Containment(numeric_ranges)
    return tuple(r for r in date.deferred_regions(text,locale_id)
                 if not (r.reason=='deferred_date_range' and (range_index.contains(r.start,r.end+1)
                         or numeric_index.contains(r.start,r.end))))


def core_normalizer(locale='uk-UA',*,units_path=None,lexical_directory=None,latin_names='en-GB',initialism_mode=None,symbols_path=None,symbol_mode='READ_SYMBOL',punctuation_policy='preserve_terminal'):
    """Use protected candidate/greedy, no global classifier or grammar pass.

    The new rules use original match context; do not use them in scanner-first
    or ordered rewriting modes as a substitute for this profile.
    """
    units_path=units_path or ROOT/'core_units.json'
    units=load_units(units_path)
    from pathlib import Path
    lexical=LexicalRules(LexicalRegistry(Path(lexical_directory)) if lexical_directory else None,latin_names=latin_names,initialism_mode=initialism_mode,punctuation_policy=punctuation_policy)
    symbols=SymbolRules(symbols_path,mode=symbol_mode)
    registry=RuleRegistry((*NUMERIC_CORE_REGISTRY.rules,*lexical.rules(),*symbols.rules()))
    n=_CoreNormalizer(locale,units_path=units_path,registry=registry,strategy='candidate',
                      protect_envelopes=True,punctuation_policy=punctuation_policy,guards=GuardConfig(region_finders=(slash_tail_regions,lambda t,l:deferred_regions(t,l,units),digit.extension_regions,lambda t,l:calendar_deferred_regions(t,l,units),temporal.deferred_regions,money.deferred_regions,lexical.deferred_regions,symbols.deferred_regions),
                                         candidate_guards=(digit.digit_guard,date.date_guard,temporal.temporal_guard,core_numeric.numeric_guard,lexical.guard,symbols.guard)))
    units = n.units  # same resource snapshot for scanner and guards
    n.scan=_CoreScanner(n.scan,locale,units)
    return n
