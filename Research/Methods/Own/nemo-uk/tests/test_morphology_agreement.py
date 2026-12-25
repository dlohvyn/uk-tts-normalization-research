"""Source-only agreement hypothesis tests; no model download."""
from dataclasses import replace
from types import SimpleNamespace
import pytest
from uk_tn_runtime import RuntimeConfig
from uk_tn_runtime.morphology import UDToken,predict_features
from uk_tn_runtime.selector import HybridSelector
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative
from nemo_text_processing.text_normalization.uk.contextual_selection import SelectionContext
from nemo_text_processing.text_normalization.uk.candidates import Candidate


def fixture(surface="2",word="родинам",numeral_case="Nom",noun_case="Dat",
            numeral_gender="Fem",noun_gender="Fem",relation="nummod",gap=" "):
    text=surface+gap+word
    n=UDToken(1,surface,0,len(surface),"NUM",{"Case":numeral_case,"Gender":numeral_gender},2,relation)
    t=UDToken(2,word,len(surface)+len(gap),len(text),"NOUN",{"Case":noun_case,"Gender":noun_gender},None,"root",word)
    return text,[n,t]


@pytest.mark.parametrize("case,expected",[("Dat","dat"),("Ins","ins"),("Loc","loc")])
def test_oblique_agreement(case,expected):
    text,tokens=fixture(noun_case=case)
    assert predict_features(text,0,1,tokens)["features"]["case"] is None
    result=predict_features(text,0,1,tokens,strategy="agreement")
    assert result["features"]["case"]==expected
    assert result["sources"]["case"]=="adjacent_noun_oblique"


def test_governed_genitive_is_not_numeral_case():
    text,tokens=fixture(surface="34",word="гостей",noun_case="Gen",relation="nummod:gov")
    assert predict_features(text,0,2,tokens,strategy="agreement")["features"]["case"]=="nom"


def test_governed_oblique_not_overridden():
    text,tokens=fixture(relation="nummod:gov")
    assert predict_features(text,0,1,tokens,strategy="agreement")["features"]["case"]=="nom"


@pytest.mark.parametrize("surface,expected",[("951","m"),("12",None),("22","m")])
def test_gender_agreement(surface,expected):
    text,tokens=fixture(surface=surface,word="квиток",noun_case="Acc",noun_gender="Masc")
    result=predict_features(text,0,len(surface),tokens,strategy="agreement")
    assert result["features"]["gender"]==expected


def test_no_cross_punctuation_override():
    text,tokens=fixture(gap="; ")
    result=predict_features(text,0,1,tokens,strategy="agreement")
    assert result["features"]["case"] is None
    assert result["agreement"]["overrides"]=={}


def test_unknown_noun_case_not_invented():
    text,tokens=fixture(noun_case="Dat,Ins")
    result=predict_features(text,0,1,tokens,strategy="agreement")
    assert result["features"]["case"]=="nom"


def test_wrong_alignment_rejected():
    text,tokens=fixture()
    result=predict_features(text,0,1,[replace(tokens[0],start=1),tokens[1]],strategy="agreement")
    assert result["status"]=="unaligned"


def test_default_unchanged():
    text,tokens=fixture()
    assert predict_features(text,0,1,tokens)==predict_features(text,0,1,tokens,strategy="dependency")
    assert "agreement" not in predict_features(text,0,1,tokens)


def test_config_validation():
    with pytest.raises(ValueError):
        RuntimeConfig(morphology_strategy="agreement")
    with pytest.raises(ValueError):
        RuntimeConfig(morphology_strategy="unknown")
    assert RuntimeConfig(mode="hybrid_spacy_pll",semantic_head_path="head",morphology_strategy="agreement").morphology_strategy=="agreement"


def test_selector_uses_agreement_before_ranking():
    text,tokens=fixture()
    span=Span(0,1,"2","CARDINAL","classified","integer")
    alt=Alternative(0,span,None,(Candidate("двом",0),Candidate("двома",1)),(0,),"classifier",False)
    context=SelectionContext(text,span,(alt,),0)
    def unexpected(*args):
        raise AssertionError("Singleton should not need MLM")
    provenance={"2":{"двом":[{"case":"dat","gender":"f","animacy":None}],
                     "двома":[{"case":"ins","gender":"f","animacy":None}]}}
    selector=HybridSelector(semantic=lambda r:{"CARDINAL":-1.,"KEEP":-2.},
        score=unexpected,parser=SimpleNamespace(parse=lambda text:tokens),provenance=provenance,
        morphology_policy="hard",morphology_strategy="agreement")
    decision=selector.choose(context)
    assert decision.choice.candidate_index==0
    assert selector.trace[0]["morphology"]["sources"]["case"]=="adjacent_noun_oblique"
