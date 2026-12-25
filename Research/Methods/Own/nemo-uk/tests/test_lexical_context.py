"""Registry-backed lexical resolution contracts; no model downloads."""
from dataclasses import replace
import pytest
from uk_tn_runtime import RuntimeConfig
from uk_tn_runtime.lexical_context import refine
from uk_tn_runtime.morphology import UDToken
from uk_tn_runtime.protection import ProtectedSpan
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative,AnalysisResult,ClassificationPath
from nemo_text_processing.text_normalization.uk.contextual_selection import Decision,SelectionResult
from nemo_text_processing.text_normalization.uk.reconstruction import Choice,reconstruct


def fixture(text,raw,kind=None,readings=(),selected=False,suffix=""):
    start=text.index(raw)
    s=Span(start,start+len(raw),raw,kind,"classified" if kind else "unclassified","value",suffix=suffix)
    alternatives=(Alternative(0,s,None,tuple(Candidate(t,i) for i,t in enumerate(readings)),(0,),"classifier",False),) if readings else ()
    a=AnalysisResult(text,"strict",None,(ClassificationPath(0,0.,True,(s,)),),alternatives,False,False,0,0)
    d=Decision(s,"selected" if selected else "abstained" if kind else "unclassified",
               "wf_st_default" if selected else "unresolved_lexical_reading" if kind else "no_supported_hypothesis",
               Choice(0) if selected else None)
    return a,SelectionResult(reconstruct(a,[Choice(0)]) if selected else text,(d,))


def unexpected(text):
    raise AssertionError("No parser expected")


@pytest.mark.parametrize("raw,expanded",[
    ("Вид-во","Видавництво"),("Ін-т","Інститут"),("Проф.","Професор"),("Р-н","Район"),
])
def test_initial_abbreviation(raw,expanded):
    a,s=fixture(raw+" повідомляє про подію.",raw)
    updated,result,trace=refine(a,s,unexpected)
    assert result.text==expanded+" повідомляє про подію."
    assert updated.paths==a.paths and updated.alternatives[-1].path_ids==()
    assert trace[0]["generated"] and result.decisions[0].span.semiotic_class=="ABBREVIATION"


@pytest.mark.parametrize("text,raw",[
    ("Невід. повідомив про подію.","Невід."),
    ("Б-к повідомив про подію.","Б-к"),  # unknown one-letter hyphen form
    ("Р. повідомив про подію.","Р."),  # personal initial remains out of scope
    ("Р-Н повідомив про подію.","Р-Н"),  # no all-uppercase recovery
    ("Авт. подав рукопис.","Авт."),
    ("У тексті Вид-во повідомило.","Вид-во"),
    ("Проф.","Проф."),
    ("ПРОФ. повідомив про подію.","ПРОФ."),
])
def test_no_arbitrary_capitalization(text,raw):
    a,s=fixture(text,raw)
    assert refine(a,s,unexpected)==(a,s,())


def test_symbol_name_and_ambiguity():
    a,s=fixture("Символ § наведено в посібнику.","§","SYMBOL",("параграф","розділ"))
    updated,result,trace=refine(a,s,unexpected)
    assert result.text=="Символ параграф наведено в посібнику."
    assert trace[0]["reason"]=="explicit_symbol_name" and not trace[0]["generated"]
    a,s=fixture("Тут § наведено в посібнику.","§","SYMBOL",("параграф","розділ"))
    assert refine(a,s,unexpected)==(a,s,())


def test_lexical_subject_agreement():
    a,s=fixture("У журналі ред. написав вступ.","ред.","ABBREVIATION",("редактор","редакція"))
    def parse(text):
        word="редактор" if "редактор" in text else "редакція"
        i=text.index(word)
        j=text.index("написав")
        return [UDToken(1,word,i,i+len(word),"NOUN",{"Case":"Nom","Number":"Sing","Gender":"Masc" if word=="редактор" else "Fem"},2,"nsubj"),
                UDToken(2,"написав",j,j+7,"VERB",{"Number":"Sing","Gender":"Masc"},None,"root")]
    updated,result,trace=refine(a,s,parse)
    assert result.text=="У журналі редактор написав вступ."
    assert trace[0]["reason"]=="lexical_subject_agreement" and not trace[0]["generated"]
    assert updated.alternatives==a.alternatives
    assert refine(a,s,lambda text:[])==(a,s,())
    assert refine(a,s,parse,max_parse_calls=1)==(a,s,())


def test_terminal_letter_boundary():
    a,s=fixture("У завданні треба назвати Д.","Д.","ABBREVIATION",("де",),True,suffix=".")
    updated,result,trace=refine(a,s,unexpected)
    assert result.text==s.text=="У завданні треба назвати де."
    assert result.decisions[0].span.surface=="Д"
    assert result.decisions[0].span.semiotic_class=="LETTERS"
    assert result.decisions[1].span.surface=="." and result.decisions[1].choice is None
    assert trace[0]["original_interval"]==[a.paths[0].spans[0].start,a.paths[0].spans[0].end]
    assert updated.paths==a.paths


def test_personal_initial_not_reclassified():
    a,s=fixture("Доповідь виголосив Д. Іваненко.","Д.","ABBREVIATION",("де",),True)
    assert refine(a,s,unexpected)==(a,s,())


def test_protection_and_truncation():
    a,s=fixture("Проф. повідомив про подію.","Проф.")
    span=s.decisions[0].span
    lock=ProtectedSpan(span.start,span.end,span.surface)
    assert refine(a,s,unexpected,(lock,))==(a,s,())
    a,s=fixture("Знак § наведено окремо.","§","SYMBOL",("параграф","розділ"))
    a=replace(a,alternatives=(replace(a.alternatives[0],candidate_limit_reached=True),))
    assert refine(a,s,unexpected)==(a,s,())


def test_config():
    assert not RuntimeConfig().lexical_context
    with pytest.raises(ValueError,match="hybrid_spacy_pll"):
        RuntimeConfig(lexical_context=True)
