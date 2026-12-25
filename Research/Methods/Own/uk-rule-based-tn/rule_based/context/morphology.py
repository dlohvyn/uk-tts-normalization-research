"""Interchangeable word-level noun analysis; never assume top parse is correct."""
from dataclasses import dataclass
from typing import Protocol
from ..resources import ROOT, read_json
from ..verbalization.morphology import Case

@dataclass(frozen=True)
class NounAnalysis:
    lemma: str
    gender: str | None
    animate: bool | None
    number: str
    case: Case
    def __post_init__(self):
        if self.gender not in ('m','f','n',None) or self.number not in ('singular','plural'):
            raise ValueError('invalid_noun_analysis')
        if self.animate is not None and type(self.animate) is not bool:
            raise ValueError('invalid_noun_animacy')
        object.__setattr__(self,'case',Case(self.case))

class NounAnalyzer(Protocol):
    def analyze(self, word: str) -> tuple[NounAnalysis,...]: ...

class LexiconAnalyzer:
    """Tiny explicit lexicon for engineering probes, not a production dictionary."""
    def __init__(self,path=None):
        self._index={}
        for lemma,row in read_json(path or ROOT/'grammar_probe_nouns.json').items():
            for number in ('singular','plural'):
                for case in Case:
                    word=row[number][case.value]
                    a=NounAnalysis(lemma,row['gender'],row['animate'],number,case)
                    self._index.setdefault(word.casefold(),[]).append(a)
    def analyze(self,word):
        return tuple(self._index.get(word.casefold(),()))

class PymorphyAnalyzer:
    """Optional Ukrainian dictionary adapter. Retain known noun parses only."""
    def __init__(self, analyzer=None):
        if analyzer is None:
            import pymorphy3
            analyzer=pymorphy3.MorphAnalyzer(lang='uk')
        self._analyzer=analyzer
    def analyze(self,word):
        cases={'nomn':Case.NOM,'gent':Case.GEN,'gen1':Case.GEN,'gen2':Case.GEN,
               'datv':Case.DAT,'accs':Case.ACC,'acc2':Case.ACC,'ablt':Case.INS,
               'loct':Case.LOC,'loc1':Case.LOC,'loc2':Case.LOC}
        genders={'masc':'m','femn':'f','neut':'n'}
        result=[]
        for p in self._analyzer.parse(word.casefold()):
            t=p.tag
            if not p.is_known or t.POS!='NOUN' or t.case not in cases or t.number not in ('sing','plur'):
                continue
            gender=genders.get(t.gender)
            if gender is None:
                gender=genders.get(p.normalized.tag.gender)
            a=NounAnalysis(p.normal_form,gender,{'anim':True,'inan':False}.get(t.animacy),
                           {'sing':'singular','plur':'plural'}[t.number],cases[t.case])
            if a not in result: result.append(a)
        return tuple(result)
