"""ARCH-06 configurable morphology policy, no model downloads."""
from types import SimpleNamespace
import pytest

from uk_tn_runtime import RuntimeConfig
from uk_tn_runtime.selector import HybridSelector
from uk_tn_runtime.morphology import UDToken
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative
from nemo_text_processing.text_normalization.uk.contextual_selection import SelectionContext
from nemo_text_processing.text_normalization.uk.candidates import Candidate


def test_presets():
    assert RuntimeConfig().effective_morphology_policy=="none"
    assert RuntimeConfig(mode="hybrid_pll",semantic_head_path="head").effective_morphology_policy=="none"
    assert RuntimeConfig(mode="hybrid_spacy_pll",semantic_head_path="head").effective_morphology_policy=="hard"
    assert RuntimeConfig(mode="hybrid_spacy_pll",semantic_head_path="head",
        morphology_policy="none").effective_morphology_policy=="none"


@pytest.mark.parametrize("kwargs",[
    {"morphology_policy":"invalid"},
    {"morphology_policy":"soft"},
    {"morphology_policy":"hard","morphology_penalty":1.0},
    {"morphology_policy":"soft","morphology_penalty":float("nan")},
    {"max_candidates":33},
    {"max_scored_spans":-1},
])
def test_invalid_config(kwargs):
    with pytest.raises(ValueError):
        RuntimeConfig(mode="hybrid_spacy_pll",semantic_head_path="head",**kwargs)


def test_rule_policy_override_rejected():
    with pytest.raises(ValueError):
        RuntimeConfig(morphology_policy="hard")


def context():
    text="Є 2 книжки."
    span=Span(2,3,"2","CARDINAL","classified","integer")
    digit=Span(2,3,"2","DIGIT","hypothesis","digits")
    card=Alternative(0,span,None,(Candidate("два",0),Candidate("дві",1)),(0,),"classifier",False)
    other=Alternative(1,digit,None,(Candidate("два",0),),(0,),"probe",False)
    return SelectionContext(text,span,(card,other),0)


def run(policy,penalty=0.,*,with_provenance=True,max_scored_spans=16):
    # Deliberately incorrect masculine prediction, correct PLL prefers дві.
    class Parser:
        def parse(self,text):
            return [UDToken(1,"2",2,3,"NUM",{"Case":"Nom","Gender":"Masc"},None,"root")]
    calls=[]
    def score(text,start,end):
        value=text[start:end]
        calls.append(value)
        return SimpleNamespace(pll=-1. if value=="дві" else -3.,tokens=4)
    provenance={"2":{"два":[{"case":"nom","gender":"m","animacy":None}],
                      "дві":[{"case":"nom","gender":"f","animacy":None}]}}
    selector=HybridSelector(semantic=lambda r:{"CARDINAL":-1.,"DIGIT":-2.,"KEEP":-3.},
        score=score,parser=Parser(),provenance=provenance if with_provenance else {},
        morphology_policy=policy,morphology_penalty=penalty,max_scored_spans=max_scored_spans)
    result=selector.choose(context())
    return result,selector.trace[0],calls


def test_hard_filter_can_remove_reading():
    d,t,calls=run("hard")
    assert d.choice.candidate_index==0 and calls==[]
    assert t["retained_candidates"]==["два"]


def test_soft_retains_and_can_recover():
    d,t,calls=run("soft",1.)
    assert d.choice.candidate_index==1
    assert set(calls)=={"два","дві"}
    assert t["morphology_penalties"]=={"дві":1.}
    assert t["scores"][0]["pll"]==-1. and t["scores"][0]["rank_score"]==-2.


def test_soft_penalty_can_change_winner():
    d,t,calls=run("soft",3.)
    assert d.choice.candidate_index==0 and len(calls)==2


def test_soft_missing_provenance_no_penalty():
    d,t,calls=run("soft",1.,with_provenance=False)
    assert d.choice.candidate_index==1 and t["morphology_penalties"]=={}


def test_none_and_budget():
    d,t,calls=run("none")
    assert d.choice.candidate_index==1 and "morphology" not in t
    d,t,calls=run("soft",1.,max_scored_spans=0)
    assert d.reason=="hybrid_scoring_budget" and calls==[]
