"""Lossless composition, protected intervals and honest source provenance."""
from dataclasses import replace
import pytest
from uk_tn_runtime import RuntimeConfig
from uk_tn_runtime.compound_composition import compose_selection
from uk_tn_runtime.protection import ProtectedSpan
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative,AnalysisResult,ClassificationPath
from nemo_text_processing.text_normalization.uk.contextual_selection import Decision,SelectionResult
from nemo_text_processing.text_normalization.uk.reconstruction import Choice,reconstruct


def fixture(raw="35",gap=" ",unit="хвилинами.",spoken="тридцятьма п’ятьма"):
    text=raw+gap+unit
    a=Span(0,len(raw),raw,"CARDINAL","classified","integer")
    b=Span(len(raw)+len(gap),len(text),unit,None,"unclassified","name")
    alt=Alternative(0,a,None,(Candidate(spoken,0),),(0,),"classifier",False)
    analysis=AnalysisResult(text,"strict",None,(ClassificationPath(0,0,True,(a,b)),),(alt,),False,False,0,0)
    selection=SelectionResult(spoken+gap+unit,(Decision(a,"selected","test",Choice(0)),
                    Decision(b,"unclassified","no_supported_hypothesis")))
    return analysis,selection


@pytest.mark.parametrize("raw,unit,spoken,case",[
    ("35","хвилинами.","тридцятьма п’ятьма","ins"),
    ("47","секундах","сорока семи","loc"),
    ("24","годинам!","двадцяти чотирьом","dat"),
    ("42","днями","сорока двома","ins"),
])
def test_composition(raw,unit,spoken,case):
    a,s=fixture(raw,unit=unit,spoken=spoken)
    updated,result,trace=compose_selection(a,s)
    assert result.text==s.text
    assert updated.paths==a.paths
    assert len(updated.alternatives)==2
    alt=updated.alternatives[-1]
    assert alt.span.surface==raw+" "+unit.rstrip(".!")
    assert alt.span.semiotic_class=="DURATION" and alt.path_ids==()
    assert trace[0]["case"]==case
    assert result.decisions[0].choice==Choice(1)
    assert reconstruct(updated,[Choice(1)])==s.text
    if unit.endswith((".","!")):
        assert result.decisions[-1].span.surface==unit[-1]
        assert result.decisions[-1].choice is None


@pytest.mark.parametrize("raw,gap,unit,spoken",[
    ("35"," ","книжками.","тридцятьма п’ятьма"),
    ("35"," ","хвилинами.","тридцять п’ять"),
    ("35","\n","хвилинами.","тридцятьма п’ятьма"),
    ("31"," ","хвилинами.","тридцятьма одним"),
    ("035"," ","хвилинами.","тридцятьма п’ятьма"),
    ("35"," ","хвилинами/с.","тридцятьма п’ятьма"),
])
def test_no_unsafe_composition(raw,gap,unit,spoken):
    a,s=fixture(raw,gap,unit,spoken)
    assert compose_selection(a,s)==(a,s,())


def test_protected_unit_not_consumed():
    a,s=fixture()
    lock=ProtectedSpan(3,3+len("хвилинами"),"хвилинами")
    # Caller may protect the unit while independently permitting the numeral.
    assert compose_selection(a,s,(lock,))==(a,s,())


def test_abstention_not_promoted():
    a,s=fixture()
    s=replace(s,text=a.text,decisions=(replace(s.decisions[0],choice=None,status="abstained"),s.decisions[1]))
    assert compose_selection(a,s)==(a,s,())


def test_whitespace_preserved():
    a,s=fixture(gap="  ")
    updated,result,trace=compose_selection(a,s)
    assert trace and result.text==s.text
    assert updated.alternatives[-1].candidates[0].text=="тридцятьма п’ятьма  хвилинами"


def test_multiple_nonoverlapping_compositions():
    a,s=fixture()
    offset=len(a.text)+1
    b,t=fixture("47",unit="секундах.",spoken="сорока семи")
    def shift(span):
        return replace(span,start=span.start+offset,end=span.end+offset)
    second=replace(b.alternatives[0],alternative_id=1,span=shift(b.alternatives[0].span))
    ds=tuple(replace(d,span=shift(d.span),choice=Choice(1) if d.choice is not None else None) for d in t.decisions)
    merged=replace(a,text=a.text+" "+b.text,alternatives=a.alternatives+(second,),
        paths=(replace(a.paths[0],spans=a.paths[0].spans+tuple(shift(x) for x in b.paths[0].spans)),))
    selection=SelectionResult(s.text+" "+t.text,s.decisions+ds)
    updated,result,trace=compose_selection(merged,selection)
    assert len(trace)==2 and result.text==selection.text
    assert [d.choice.alternative_id for d in result.decisions if d.choice] == [2,3]
    assert reconstruct(updated,[Choice(2),Choice(3)])==selection.text


def test_default_and_config():
    assert not RuntimeConfig().compound_composition
    with pytest.raises(ValueError):
        RuntimeConfig(mode="deterministic_routed",compound_composition=True)
