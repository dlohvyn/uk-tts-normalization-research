"""Small shared helpers for rule-local grammar, no global classifier required."""
import re
from functools import lru_cache
from ..context.grammar import load_grammar_cues
from ..context.morphology import LexiconAnalyzer
from ..resources import ROOT
from ..patterns import SPACE
from ..context.suffix import literal_suffix
from ..verbalization.morphology import Case

@lru_cache(maxsize=1)
def noun_analyzers():
    return (LexiconAnalyzer(), LexiconAnalyzer(ROOT / 'ordinal_context_nouns.json'))

def analyze_noun(word):
    return tuple(a for analyzer in noun_analyzers() for a in analyzer.analyze(word))

@lru_cache(maxsize=1)
def grammar_cues():
    return load_grammar_cues()


def adjacent_cases(match):
    left=match.string[:match.start()]
    cases=set(Case); found=False
    for cue in grammar_cues():
        if literal_suffix(left, cue.phrases, boundary=r"(?<![\w’'ʼ-])", required_space=True, separator=False):
            cases.intersection_update(cue.cases); found=True
    return cases,found


def right_word(match):
    m=re.match(SPACE+r'+([^\W\d_]+(?:[’\'ʼ][^\W\d_]+)*)',match.string[match.end():])
    return m[1] if m else None


def isolated(match):
    return bool(re.fullmatch(r'[\s.!?…«»“”"()]*',match.string[:match.start()]+match.string[match.end():]))
