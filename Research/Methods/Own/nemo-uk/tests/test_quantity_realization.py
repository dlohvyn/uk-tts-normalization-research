"""Realization tests with reusable actual WFST feature graphs."""
from dataclasses import replace
import pytest
from uk_tn_runtime import RuntimeConfig
from uk_tn_runtime.quantity_realization import realize
from uk_tn_runtime.temporal_realization import realize_selection
from uk_tn_runtime.protection import ProtectedSpan
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative,AnalysisResult,ClassificationPath
from nemo_text_processing.text_normalization.uk.contextual_selection import Decision,SelectionResult
from nemo_text_processing.text_normalization.uk.reconstruction import Choice


def fixture(text,raw,kind,spoken):
    start=text.index(raw)
    s=Span(start,start+len(raw),raw,kind,"classified","value")
    alt=Alternative(0,s,None,(Candidate(spoken,0.),),(0,),"classifier",False)
    a=AnalysisResult(text,"strict",None,(ClassificationPath(0,0,True,(s,)),),(alt,),False,False,0,0)
    sel=SelectionResult(text[:start]+spoken+text[s.end:],(Decision(s,"selected","test",Choice(0)),))
    return a,sel,alt


@pytest.mark.parametrize("text,raw,kind,spoken,expected",[
    ("До 3,5 бала.","3,5","DECIMAL","три цілих і п’ять десятих","трьох цілих і п’яти десятих"),
    ("До 2,03 бала.","2,03","DECIMAL","дві цілих і три сотих","двох цілих і трьох сотих"),
    ("До 1,01 бала.","1,01","DECIMAL","одна ціла й одна сота","однієї цілої й однієї сотої"),
    ("Бракує 24 кг матеріалу.","24 кг","MEASURE","двадцять чотири кілограми","двадцяти чотирьох кілограмів"),
    ("До 1 км.","1 км","MEASURE","один кілометр","одного кілометра"),
    ("Без 32 %.","32 %","MEASURE","тридцять два відсотки","тридцяти двох відсотків"),
    ("Сплатили 21 грн 51 коп. за товар.","21 грн 51 коп.","MONEY","двадцять одна гривня п’ятдесят одна копійка","двадцять одну гривню п’ятдесят одну копійку"),
    ("Витратили 34 грн 8 коп. за товар.","34 грн 8 коп.","MONEY","тридцять чотири гривні вісім копійок","тридцять чотири гривні вісім копійок"),
    ("Звіт опублікували 23 вересня 2028.","23 вересня 2028","DATE","двадцять третє вересня дві тисячі двадцять восьмого року","двадцять третього вересня дві тисячі двадцять восьмого року"),
])
def test_realization(text,raw,kind,spoken,expected):
    a,s,alt=fixture(text,raw,kind,spoken)
    result=realize(text,alt,spoken)
    assert result and result[0]==expected


@pytest.mark.parametrize("text,raw,kind,spoken",[
    ("Значення: 3,5.","3,5","DECIMAL","три цілих і п’ять десятих"),
    ("До 3,05.","3,05","DECIMAL","три цілих і п’ять десятих"),
    ("До 24 кг.","24 кг","MEASURE","двадцять чотири грами"),
    ("До 24 кг 3 г.","24 кг 3 г","MEASURE","двадцять чотири кілограми три грами"),
    ("Дата: 23 вересня 2028.","23 вересня 2028","DATE","двадцять третє вересня дві тисячі двадцять восьмого року"),
    ("Сплатили 24 грн 101 коп.","24 грн 101 коп.","MONEY","інше читання"),
    ("До або від 24 кг.","24 кг","MEASURE","двадцять чотири кілограми"),
])
def test_out_of_scope(text,raw,kind,spoken):
    a,s,alt=fixture(text,raw,kind,spoken)
    assert realize(text,alt,spoken) is None


def test_invalid_calendar():
    a,s,alt=fixture("До 30 лютого 2028.","30 лютого 2028","DATE","інше читання")
    with pytest.raises(ValueError):
        realize(a.text,alt,alt.candidates[0].text)


def test_shared_realization_contract():
    a,s,alt=fixture("До 24 кг.","24 кг","MEASURE","двадцять чотири кілограми")
    updated,result,trace=realize_selection(a,s,realizer=realize,decision_reason="quantity_context_realization")
    assert updated.paths==a.paths and len(a.alternatives[0].candidates)==1
    assert result.text=="До двадцяти чотирьох кілограмів."
    assert result.decisions[0].reason=="quantity_context_realization" and trace[0]["reason"]=="measure_genitive"
    assert realize_selection(a,s,max_candidates=1,realizer=realize)==(a,s,())
    lock=ProtectedSpan(alt.span.start,alt.span.end,alt.span.surface)
    assert realize_selection(a,s,(lock,),realizer=realize)==(a,s,())
    abstained=replace(s,text=a.text,decisions=(Decision(alt.span,"abstained","test"),))
    assert realize_selection(a,abstained,realizer=realize)==(a,abstained,())


def test_config():
    assert not RuntimeConfig().quantity_realization
    with pytest.raises(ValueError,match="contextual"):
        RuntimeConfig(mode="deterministic_routed",quantity_realization=True)


@pytest.mark.parametrize("text,raw,kind,spoken,expected", [
    ("До 1,01.", "1,01", "DECIMAL", "одна ціла й одна сота", "однієї цілої однієї сотої"),
    ("Це 0,05 м.", "0,05 м", "MEASURE", "нуль цілих і п’ять сотих метра", "нуль цілих п’ять сотих метра"),
])
def test_standard_decimal(text, raw, kind, spoken, expected):
    from uk_tn_runtime.quantity_realization import realize_standard

    _, _, alt = fixture(text, raw, kind, spoken)
    assert realize_standard(text, alt, spoken)[0] == expected
