"""LM-15 contract tests using fake models and actual selector dataclasses."""
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from hybrid_selector import HybridSelector,shape_for,filter_choices
from mlm_resolver import aggregate_scores
sys.path.pop(0)
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative
from nemo_text_processing.text_normalization.uk.contextual_selection import SelectionContext
from nemo_text_processing.text_normalization.uk.candidates import Candidate


def context(text="Є 2 книжки.", limited=False, typed=True):
    start=text.index("2")
    span=Span(start,start+1,"2","CARDINAL" if typed else None,
              "classified" if typed else "unclassified","integer")
    card=Alternative(0,span,None,(Candidate("два",0),Candidate("дві",1)),(0,),"classifier",limited)
    digit=Alternative(1,Span(start,start+1,"2","DIGIT","hypothesis","digits"),
                      None,(Candidate("два",0),),(0,),"explicit_probe",False)
    return SelectionContext(text,span,(card,digit) if typed else (),0)


def semantic(r):
    return {"CARDINAL":-1,"DIGIT":-2,"KEEP":-3}


def score(text,a,b):
    return aggregate_scores([-1 if text[a:b]=="дві" else -3],[0])


def test_shapes():
    assert shape_for("25",None)=="integer"
    assert shape_for("007",None) is None
    assert shape_for("2:30",None)=="colon"
    assert shape_for("3/4",None) is None
    assert shape_for("3/4","en-US")=="slash"


def test_semantic_then_pll():
    s=HybridSelector(semantic=semantic,score=score)
    result=s.choose(context())
    assert result.status=="selected" and result.choice.alternative_id==0 and result.choice.candidate_index==1
    assert s.trace[0]["masked_rows"]==2


def test_keep():
    s=HybridSelector(semantic=lambda r:{"CARDINAL":-2,"DIGIT":-3,"KEEP":-1},score=score)
    assert s.choose(context()).status=="abstained"


def test_explicit_rule_priority():
    def fail(*a):
        raise AssertionError("Semantic model must not override explicit label")
    s=HybridSelector(semantic=fail,score=score)
    d=s.choose(context("Код: 2."))
    assert d.choice.alternative_id==1 and d.reason=="hybrid_singleton"


def test_unclassified_unchanged():
    s=HybridSelector(semantic=semantic,score=score)
    assert s.choose(context(typed=False)).status=="unclassified"


def test_truncated_candidates_abstain():
    s=HybridSelector(semantic=semantic,score=score)
    assert s.choose(context(limited=True)).reason=="hybrid_candidate_budget"


def test_provider_failure():
    def fail(*a):
        raise ValueError("token limit")
    s=HybridSelector(semantic=semantic,score=fail)
    assert s.choose(context()).reason=="hybrid_provider_error"


def test_provenance_mismatch_keeps_all():
    choices={"два":0,"дві":1}
    assert filter_choices(choices,{"два":[]},{"case":"nom","gender":"f","animacy":None})==(choices,"provenance_unavailable")


def test_empty_filter_not_replaced_with_guess():
    choices={"два":0}
    retained,reason=filter_choices(choices,{"два":[{"case":"nom","gender":"m","animacy":None}]},
                                  {"case":"ins","gender":None,"animacy":None})
    assert not retained and reason=="predicted_features"


def test_cached_scores_across_ablations():
    calls=[]
    def counted(*args):
        calls.append(args)
        return score(*args)
    cache={}
    for _ in range(2):
        s=HybridSelector(semantic=semantic,score=counted,cache=cache)
        assert s.choose(context()).status=="selected"
    assert len(calls)==2
