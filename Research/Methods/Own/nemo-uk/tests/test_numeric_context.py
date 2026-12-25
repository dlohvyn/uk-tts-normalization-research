"""Numeric context evidence, exact-span provenance and safety controls."""
from dataclasses import replace
import pytest
from uk_tn_runtime import RuntimeConfig
from uk_tn_runtime.numeric_context import proposals,NumericSelector
from uk_tn_runtime.morphology import UDToken
from uk_tn_runtime.protection import ProtectedSpan
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative,AnalysisResult,ClassificationPath
from nemo_text_processing.text_normalization.uk.contextual_selection import select_analysis,RuleSelector
from nemo_text_processing.text_normalization.uk.reconstruction import Choice


def fixture(text,raw,kinds,locale="uk-UA"):
    start=text.index(raw)
    s=Span(start,start+len(raw),raw,kinds[0][0],"classified","value",format_locale=locale)
    alts=tuple(Alternative(i,replace(s,semiotic_class=kind,status="hypothesis"),None,
        (Candidate(spoken,0.),),(0,) if i==0 else (), "classifier" if i==0 else "probe",False)
        for i,(kind,spoken) in enumerate(kinds))
    return AnalysisResult(text,"strict",locale,(ClassificationPath(0,0.,True,(s,)),),alts,False,False,0,0)


def noun(text,word,case,number,gender):
    start=text.index(word)
    return UDToken(1,word,start,start+len(word),"NOUN",{"Case":case,"Number":number,"Gender":gender},None,"root",word)


def unexpected():
    raise AssertionError("Parser not required")


@pytest.mark.parametrize("text,raw,expected",[
    ("На 23 поверсі працює майстерня.","23","двадцять третьому"),
    ("У черзі вона була 9 серед гостей.","9","дев’ятою"),
    ("У черзі він став 14 серед заявників.","14","чотирнадцятим"),
])
def test_ordinal_context(text,raw,expected):
    a=fixture(text,raw,[("CARDINAL","count"),("DIGIT","digits")])
    updated,choices,trace=proposals(a,unexpected)
    assert updated.paths==a.paths and trace[0]["generated"]
    alt=updated.alternatives[-1]
    assert alt.span.semiotic_class=="ORDINAL" and not alt.path_ids
    assert alt.candidates[0].text==expected
    assert choices[(alt.span.start,alt.span.end)]==Choice(2)


def test_localized_ordinal():
    text="Це 63rd спроба."
    a=fixture(text,"63rd",[("ORDINAL","шістдесят третій")],"en-GB")
    updated,choices,trace=proposals(a,lambda:[noun(text,"спроба","Nom","Sing","Fem")])
    assert trace[0]["reading"]=="шістдесят третя"
    assert updated.alternatives[-1].span.semiotic_class=="ORDINAL"


def test_bad_english_suffix():
    text="Це 63th спроба."
    a=fixture(text,"63th",[("ORDINAL","wrong")],"en-GB")
    assert proposals(a,lambda:[noun(text,"спроба","Nom","Sing","Fem")])==(a,{},())


def test_grouped_cardinal():
    text="Тираж становить 2 460 примірників."
    reading="дві тисячі чотириста шістдесят"
    a=fixture(text,"2 460",[("CARDINAL",reading),("DIGIT","digits")])
    updated,choices,trace=proposals(a,lambda:[noun(text,"примірників","Gen","Plur","Masc")])
    assert choices and trace[0]["reading"]==reading and not trace[0]["generated"]
    assert updated.alternatives==a.alternatives


@pytest.mark.parametrize("text,raw,word",[
    ("У формулі задано дріб 13/7.","13/7",None),
    ("Частка дорівнює 16/9.","16/9",None),
    ("Відміряли 3/8 тканини.","3/8","тканини"),
])
def test_fraction_context(text,raw,word):
    a=fixture(text,raw,[("DATE","date"),("FRACTION","fraction")])
    updated,choices,trace=proposals(a,(lambda:[noun(text,word,"Gen","Sing","Fem")]) if word else unexpected)
    assert choices and trace[0]["class"]=="FRACTION"
    assert list(choices.values())==[Choice(1)] and updated.alternatives==a.alternatives


@pytest.mark.parametrize("text,raw,kinds",[
    ("На 23 столах лежать зошити.","23",[("CARDINAL","count"),("DIGIT","digits")]),
    ("У полі записано 13/7.","13/7",[("DATE","date"),("FRACTION","fraction")]),
    ("Це не дріб 13/7.","13/7",[("DATE","date"),("FRACTION","fraction")]),
    ("Дріб 13/7 або дата.","13/7",[("DATE","date"),("FRACTION","fraction")]),
    ("У черзі він була 9 серед гостей.","9",[("CARDINAL","count")]),
])
def test_unresolved_or_conflicting(text,raw,kinds):
    a=fixture(text,raw,kinds)
    assert proposals(a,unexpected)==(a,{},())


def test_explicit_lock_and_candidate_limit():
    a=fixture("На 23 поверсі.","23",[("CARDINAL","count")])
    s=a.paths[0].spans[0]
    lock=ProtectedSpan(s.start,s.end,s.surface)
    assert proposals(a,unexpected,(lock,))==(a,{},())
    limited=replace(a,alternatives=(replace(a.alternatives[0],candidate_limit_reached=True),))
    assert proposals(limited,unexpected)==(limited,{},())


def test_explicit_rule_not_overridden():
    a=fixture("Код: 23.","23",[("CARDINAL","count"),("DIGIT","digits")])
    assert proposals(a,unexpected)==(a,{},())


def test_missing_fraction_not_generated():
    a=fixture("Дріб 13/7.","13/7",[("DATE","date")])
    assert proposals(a,unexpected)==(a,{},())


def test_wrapper_reconstruction():
    a=fixture("На 23 поверсі.","23",[("CARDINAL","count")])
    updated,choices,trace=proposals(a,unexpected)
    class Delegate(RuleSelector):
        def __init__(self):
            self.trace=[]
    delegate=Delegate()
    result=select_analysis(updated,NumericSelector(delegate,choices,trace))
    assert result.text=="На двадцять третьому поверсі."
    assert delegate.trace[0]["masked_rows"]==0


def test_config():
    assert not RuntimeConfig().numeric_context
    with pytest.raises(ValueError,match="hybrid_spacy_pll"):
        RuntimeConfig(numeric_context=True)


@pytest.mark.parametrize("text,raw", [
    ("Кількість відповідей — 0.", "0"),
    ("Ціле число — 1000000000000.", "1000000000000"),
    ("Кількість переглядів — 1\u202f250.", "1\u202f250"),
])
def test_declared_count(text, raw):
    analysis = fixture(text, raw, [("CARDINAL", "count"), ("DIGIT", "digits")])
    _, choices, trace = proposals(analysis, unexpected)
    assert list(choices.values()) == [Choice(0)]
    assert trace[0]["reason"] == "declared_count"


@pytest.mark.parametrize("text,raw", [
    ("Число — 007.", "007"),
    ("Значення — 12 без змін.", "12"),
    ("Код, значення — 123.", "123"),
    ("Порядкове число — 4.", "4"),
    ("Кількість — 12 34.", "12 34"),
])
def test_no_declared_count(text, raw):
    analysis = fixture(text, raw, [("CARDINAL", "count"), ("DIGIT", "digits")])
    assert proposals(analysis, unexpected) == (analysis, {}, ())


@pytest.mark.parametrize("raw,kind,other", [
    ("1,250", "CARDINAL", "DECIMAL"),
    ("10.05", "DECIMAL", "DATE"),
])
def test_english_format_breaks_numeric_tie(raw, kind, other):
    analysis = fixture(raw, raw, [(kind, "localized"), (other, "default")], "en-GB")
    first, second = analysis.alternatives
    assert proposals(analysis, unexpected)[1] == {}
    localized = replace(first, span=replace(first.span, field="localized"))
    analysis = replace(analysis, alternatives=(localized, second))
    _, choices, trace = proposals(analysis, unexpected)
    assert choices[(0, len(raw))] == Choice(0)
    assert trace[0]["reason"] == "localized_number_format"
