"""Non-capturing fragments; captures belong to individual rules."""
import re
from functools import lru_cache
from .locales import Locale
from .fraction_patterns import VULGAR, TYPOGRAPHIC, MIXED_SEPARATOR

DIGIT = r'[0-9]'
SIGN = r'[+\-−]'
SPACE = r'[ \u00a0\u202f]'


def alternatives(values):
    return _alternatives(tuple(sorted(set(values), key=lambda x: (-len(x), x))))


@lru_cache(maxsize=512)
def _alternatives(values):
    if not values or any(not s for s in values):
        raise ValueError('nonempty literals required')
    return '(?:' + '|'.join(re.escape(s) for s in values) + ')'


def optional(pattern):
    return rf'(?:{pattern})?'


def capture(name, pattern):
    return rf'(?P<{name}>{pattern})'


def integer(locale: Locale):
    grouped = [rf'{DIGIT}{{1,3}}(?:{re.escape(sep)}{DIGIT}{{3}})+'
               for sep in locale.grouping]
    return '(?:' + '|'.join([*grouped, rf'{DIGIT}+']) + ')'


def decimal(locale: Locale):
    return rf'{integer(locale)}{re.escape(locale.decimal)}{DIGIT}+'


def number(locale: Locale):
    return rf'{optional(SIGN)}(?:{decimal(locale)}|{integer(locale)})'


def measure(locale: Locale, aliases):
    return rf'{capture("value", number(locale))}{SPACE}*{capture("unit", alternatives(aliases))}'


def scanner(aliases, guards):
    # Recognition-only envelope: unsupported structures must not be split into
    # apparently successful cardinals. This is not a complete detector.
    # Broad guard, not a FRACTION classifier. Preserve original code points.
    # Include vulgar/typographic atoms and joiners before generic numerals.
    special = rf'(?:{VULGAR}|{TYPOGRAPHIC})'
    atom = rf'(?:{DIGIT}+(?:{MIXED_SEPARATOR}?{special})?|{special}|⅟{DIGIT}+)'
    sep = rf'(?:[.,:]|{SPACE}*[/⁄∕]+{SPACE}*{optional(SIGN)}|{SPACE}+|\u2060|{SPACE}*[-–—−+×*÷]{SPACE}*{optional(SIGN)})'
    numeric = rf'{optional(SIGN)}{atom}(?:{sep}{atom})*(?:[/⁄∕]+(?![\w]))?'
    all_aliases = set(aliases).union(*(set(v) for v in guards.values()))
    def designation(values):
        # Keep a following exponent/operator tail intact; match the longest alias first.
        return rf'{alternatives(values)}(?:[²³0-9]+)?(?:[/·⋅^][\w]+)*(?!\w)'
    def quantity(values):
        return rf'{numeric}{SPACE}*{designation(values)}'
    q = quantity(all_aliases)
    # Repeated-unit ranges are deferred as whole expressions.
    repeated_range = rf'{q}{SPACE}*[-–—]{SPACE}*{q}'
    # Adjacent compatible components: conservative envelope, not a final semantic decision.
    composites = [rf'{quantity(guards[key])}(?:{SPACE}+{quantity(guards[key])})+' for key in ('length','mass','volume','duration','money')]
    currency = alternatives(guards['money'])
    prefixed_money = rf'{currency}{SPACE}*{numeric}(?!\w)'
    attached = r'(?:[\-][^\W\d_]+|[^\W\d_][\w]*|_\w+)'
    generic = rf'(?:[.,](?=[0-9]))?{numeric}(?:{SPACE}*{designation(all_aliases)}|{attached})?'
    body = '|'.join([repeated_range,*composites,prefixed_money,q,generic])
    return re.compile(rf'(?<![\w])(?:{body})(?!\w)')
