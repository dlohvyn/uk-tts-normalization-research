"""Conservative contextual grammar: constrain hypotheses, then compare realizations."""
from dataclasses import dataclass, field
import re
from ..resources import ROOT, read_json
from ..parsing.numeric import NumericValue
from ..parsing.quantities import Quantity
from ..verbalization.morphology import Case, Grammar
from ..verbalization.quantity import cardinal_noun_features
from .view import ContextView
from .morphology import LexiconAnalyzer, NounAnalysis, NounAnalyzer

_SPACE=r'[ \u00a0\u202f]'
_WORD=r"[^\W\d_]+(?:[’'ʼ][^\W\d_]+)*"

@dataclass(frozen=True)
class GrammarCue:
    id: str
    phrases: tuple[str,...]
    cases: tuple[Case,...]
    def __post_init__(self):
        if not self.id or isinstance(self.phrases,str) or not self.phrases or any(not p.strip() for p in self.phrases) or not self.cases:
            raise ValueError('invalid_grammar_cue')
        object.__setattr__(self,'phrases',tuple(self.phrases))
        object.__setattr__(self,'cases',tuple(Case(c) for c in self.cases))

def load_grammar_cues(path=None):
    cues=tuple(GrammarCue(r['id'],tuple(r['phrases']),tuple(r['cases'])) for r in read_json(path or ROOT/'grammar_cues.json'))
    if len({c.id for c in cues})!=len(cues): raise ValueError('duplicate_grammar_cue')
    return cues

@dataclass(frozen=True)
class GrammarResolution:
    start: int
    end: int
    original: str
    rule_id: str
    cues: tuple[str,...]
    noun_word: str | None
    analyses: tuple[NounAnalysis,...]
    hypotheses: tuple[Grammar,...]
    outputs: tuple[str,...]
    selected: Grammar | None
    replacement: str | None
    reason: str

@dataclass(frozen=True)
class GrammarConfig:
    analyzer: NounAnalyzer = field(default_factory=LexiconAnalyzer)
    cues: tuple[GrammarCue,...] = field(default_factory=load_grammar_cues)
    window: int = 64
    def __post_init__(self):
        if type(self.window) is not int or self.window<1: raise ValueError('invalid_grammar_window')
        if not callable(getattr(self.analyzer,'analyze',None)): raise TypeError('invalid_noun_analyzer')
        object.__setattr__(self,'cues',tuple(self.cues))
        if any(not isinstance(c,GrammarCue) for c in self.cues) or len({c.id for c in self.cues})!=len(self.cues):
            raise ValueError('invalid_grammar_cues')

    def resolve(self, view, spec, parsed):
        cases=set(Case); cue_ids=[]
        # Match adjacent whole phrases; no crossing punctuation or newlines.
        left=view.left
        offset=view.start-len(left)
        if offset and re.match(r"[\w’'ʼ-]",view.source[offset-1]):
            # A cropped context cannot create a new word/phrase boundary.
            left=re.sub(r"^[\w’'ʼ-]+", "", left)
        for cue in self.cues:
            if any(re.search(r"(?<![\w’'ʼ-])"+re.escape(p)+_SPACE+r'+\Z',left,re.I) for p in cue.phrases):
                cases.intersection_update(cue.cases); cue_ids.append(cue.id)
        unit=parsed.unit if isinstance(parsed,Quantity) else None
        value=parsed.value if unit is not None else parsed
        if not isinstance(value,NumericValue): raise ValueError('unsupported_grammar_value')
        direct_isolated=bool(re.fullmatch(r'[\s.!?…«»“”"()]*',view.source[:view.start]+view.source[view.end:]))
        if direct_isolated: cases.intersection_update({Case.NOM}); cue_ids.append('isolated_default')
        match=re.match(_SPACE+r'+('+_WORD+r')',view.right) if unit is None else None
        word=match[1] if match else None
        if match and match.end()==len(view.right) and view.end+len(view.right)<len(view.source):
            if re.match(r"[\w’'ʼ-]",view.source[view.end+len(view.right)]): word=None
        analyses=tuple(self.analyzer.analyze(word)) if word else ()
        hypotheses=set()
        if unit is not None:
            for case in cases: hypotheses.add(Grammar(case,unit.gender,unit.noun.animate if unit.noun else False))
        elif analyses:
            for a in analyses:
                for case in cases:
                    for gender in (('m','f','n') if a.gender is None else (a.gender,)):
                        for animate in ((False,True) if a.animate is None else (a.animate,)):
                            expected=cardinal_noun_features(value.integer,case,animate=animate) if value.fractional_digits is None else ('singular',Case.GEN)
                            if (a.number,a.case)==expected:
                                hypotheses.add(Grammar(case,gender,animate))
        else:
            for case in cases:
                for gender in (('m',) if direct_isolated else ('m','f','n')):
                    for animate in ((False,) if direct_isolated else (False,True)):
                        hypotheses.add(Grammar(case,gender,animate))
        hs=tuple(sorted(hypotheses,key=lambda g:(g.case.value,g.gender or '',str(g.animate))))
        outputs=set(); failed=False
        for h in hs:
            try:
                rendered=spec.contextual_render(parsed,h)
                if not isinstance(rendered,str): raise TypeError('contextual renderer must return str')
                outputs.add(rendered)
            except ValueError: failed=True
        ordered=tuple(sorted(outputs)); replacement=None; selected=None
        if not cases: reason='conflicting_government'
        elif not hs: reason='incompatible_noun_agreement'
        elif failed: reason='unsupported_grammatical_realization'
        elif len(ordered)!=1: reason='ambiguous_grammatical_realization'
        else:
            replacement=ordered[0]; selected=hs[0] if len(hs)==1 else None
            reason='unique_hypothesis' if selected else 'realization_consensus'
        return GrammarResolution(view.start,view.end,view.original,spec.id,tuple(cue_ids),word,analyses,hs,ordered,selected,replacement,reason)
