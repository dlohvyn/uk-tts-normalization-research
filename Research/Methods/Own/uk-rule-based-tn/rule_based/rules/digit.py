"""Explicit DIGIT instruction only; specialized entities remain outside Core."""
import re
from ..patterns import SPACE, alternatives
from ..context.suffix import literal_suffix
from ..parsing.digit import parse_digit, DIGIT_SEQUENCE
from ..verbalization.digit import verbalize_digit
from ..rule_contracts import RuleSpec
from ..resources import ROOT, read_json
from ..context.guards import ProtectedRegion
from .local_context import right_word

_CUES=read_json(ROOT/'digit_context.json')

def _left_pattern(phrases):
    return re.compile(r'(?<![\w-])'+alternatives(phrases)+rf'{SPACE}*(?:[:—–-]{SPACE}*)?\Z',re.I)

_DIGIT_LEFT=_left_pattern(_CUES['digit_left'])
_EXTENSION_LEFT=_left_pattern(_CUES['extension_left'])
def has_digit_cue(left):
    return literal_suffix(left,_CUES['digit_left'])

# Protect common explicitly labelled extension shapes; not a complete extension parser.
_EXTENSION_SHAPE=re.compile(rf'(?<!\w)[+−-]?[0-9]+(?:(?:{SPACE}+|[-–./⁄])(?:[0-9]+))*(?!\w)')

def extension_regions(text,locale_id):
    return tuple(ProtectedRegion(m.start(),m.end(),'deferred_digit_extension') for m in _EXTENSION_SHAPE.finditer(text)
                 if literal_suffix(text[:m.start()],_CUES['extension_left']) and not any(c in m[0] for c in "/⁄"))


def digit_guard(context,rule):
    if rule.semiotic_class=='DIGIT' and not has_digit_cue(context.source[:context.start]):
        return 'digit_context_required'
    return None


def pattern(locale,units): return DIGIT_SEQUENCE


def parse(match,locale,units):
    if not has_digit_cue(match.string[:match.start()]): raise ValueError('digit_context_required')
    if (right_word(match) or '').casefold() in _CUES['quantity_right']:
        raise ValueError('digit_conflicting_quantity_context')
    return parse_digit(match[0],locale)

RULE=RuleSpec('DIGIT.explicit_sequence','DIGIT',345,pattern,parse,verbalize_digit)
