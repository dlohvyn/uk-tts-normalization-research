"""Integer semantic evidence contracts, no model downloads."""
from dataclasses import replace
from types import SimpleNamespace
import pytest
from uk_tn_runtime import RuntimeConfig
from uk_tn_runtime.integer_evidence import lexical_integer_evidence,syntactic_integer_evidence
from uk_tn_runtime.morphology import UDToken
from uk_tn_runtime.selector import HybridSelector
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative
from nemo_text_processing.text_normalization.uk.contextual_selection import SelectionContext
from nemo_text_processing.text_normalization.uk.candidates import Candidate


@pytest.mark.parametrize("text,surface,label",[
    ("Ваш код підтвердження — 68015.","68015","DIGIT"),
    ("Номер бронювання 3508 дійсний.","3508","DIGIT"),
    ("Ідентифікатор запису 68014 треба зберегти дослівно.","68014","KEEP"),
    ("Інвентарний ключ 59026 залиште у первісному записі.","59026","KEEP"),
    ("Код 14; купили 25 книжок.","25",None),
    ("Це не код 42.","42",None),
    ("У полі є 0073.","0073",None),
])
def test_lexical(text,surface,label):
    a=text.index(surface)
    assert lexical_integer_evidence(text,a,a+len(surface))[0]==label


def quantity_tokens():
    return [UDToken(1,"2",2,3,"NUM",{"NumType":"Card"},2,"nummod"),
            UDToken(2,"книжки",4,10,"NOUN",{"Gender":"Fem"},None,"root","книжка")]


@pytest.mark.parametrize("change,expected",[
    ("none","CARDINAL"),("ordinal",None),("wrong_relation",None),
    ("reference",None),("unaligned",None),("proper",None),
])
def test_syntax(change,expected):
    t,n=quantity_tokens()
    if change=="ordinal":t=replace(t,feats={"NumType":"Ord"})
    if change=="wrong_relation":t=replace(t,deprel="dep")
    if change=="reference":n=replace(n,lemma="номер")
    if change=="unaligned":n=replace(n,start=3)
    if change=="proper":n=replace(n,upos="PROPN")
    assert syntactic_integer_evidence("Є 2 книжки.",2,3,[t,n])[0]==expected


def make_context(text,surface,kind="CARDINAL"):
    a=text.index(surface)
    span=Span(a,a+len(surface),surface,kind,"classified","integer")
    alt=Alternative(0,span,None,(Candidate("два",0),),(0,),"classifier",False)
    if kind=="DIGIT":
        return SelectionContext(text,span,(alt,),0)
    other=Alternative(1,replace(span,semiotic_class="DIGIT"),None,
                      (Candidate("два",0),),(0,),"probe",False)
    return SelectionContext(text,span,(alt,other),0)


def unexpected(*args):
    raise AssertionError("Provider should not be called")


def test_syntax_precedes_encoder():
    parser=SimpleNamespace(parse=lambda text:quantity_tokens())
    s=HybridSelector(semantic=unexpected,score=unexpected,parser=parser,integer_evidence=True)
    d=s.choose(make_context("Є 2 книжки.","2"))
    assert d.choice.alternative_id==0
    assert s.trace[0]["semantic_source"]=="integer_evidence"


def test_label_precedes_encoder():
    s=HybridSelector(semantic=unexpected,score=unexpected,integer_evidence=True)
    d=s.choose(make_context("Код доступу 2.","2"))
    assert d.choice.alternative_id==1


def test_leading_zero_without_label_abstains():
    s=HybridSelector(semantic=unexpected,score=unexpected,integer_evidence=True)
    d=s.choose(make_context("Запис 0073.","0073","DIGIT"))
    assert d.choice is None and s.trace[0]["integer_evidence_reason"]=="leading_zero_without_context"


def test_leading_zero_with_label_eligible():
    s=HybridSelector(semantic=unexpected,score=unexpected,integer_evidence=True)
    d=s.choose(make_context("Код доступу 0073.","0073","DIGIT"))
    assert d.choice is not None


def test_no_override_by_default():
    s=HybridSelector(semantic=lambda r:{"CARDINAL":-3.,"DIGIT":-2.,"KEEP":-1.},
                     score=unexpected,parser=SimpleNamespace(parse=unexpected))
    assert s.choose(make_context("Є 2 книжки.","2")).choice is None


def test_config_rejects_nonhybrid():
    with pytest.raises(ValueError,match="hybrid"):
        RuntimeConfig(integer_evidence=True)
