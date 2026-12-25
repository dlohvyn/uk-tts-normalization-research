"""Temporal realization with real reusable WFST components."""
from dataclasses import replace
import pytest
from uk_tn_runtime import RuntimeConfig
from uk_tn_runtime.temporal_realization import realize,realize_selection
from uk_tn_runtime.protection import ProtectedSpan
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative,AnalysisResult,ClassificationPath
from nemo_text_processing.text_normalization.uk.contextual_selection import Decision,SelectionResult
from nemo_text_processing.text_normalization.uk.reconstruction import Choice


def fixture(text,surface,kind,spoken):
    start=text.index(surface)
    span=Span(start,start+len(surface),surface,kind,"classified","value")
    alt=Alternative(0,span,None,(Candidate(spoken,0.),),(0,),"classifier",False)
    return alt


@pytest.mark.parametrize("text,surface,kind,spoken,expected",[
    ("Захід відбудеться 23.09.2027.","23.09.2027","DATE","двадцять третє вересня дві тисячі двадцять сьомого року","двадцять третього вересня дві тисячі двадцять сьомого року"),
    ("До 01.12.2028.","01.12.2028","DATE","перше грудня дві тисячі двадцять восьмого року","першого грудня дві тисячі двадцять восьмого року"),
    ("Початок о 14:27.","14:27","TIME","чотирнадцята година двадцять сім хвилин","чотирнадцятій годині двадцять сім хвилин"),
    ("Пристрій показує 09:41.","09:41","TIME","дев’ята година сорок одна хвилина","дев’яту годину сорок одна хвилина"),
    ("Початок опівночі о 00:00.","00:00","TIME","нульова година нуль хвилин","нульовій годині нуль хвилин"),
    ("Після 26 днів.","26 днів","DURATION","двадцять шість днів","двадцяти шести днів"),
    ("До 21 місяця.","21 місяця","DURATION","двадцять один місяць","двадцяти одного місяця"),
])
def test_realization(text,surface,kind,spoken,expected):
    assert realize(text,fixture(text,surface,kind,spoken),spoken)[0]==expected


@pytest.mark.parametrize("text,surface,kind,spoken",[
    ("Дата: 23.09.2027.","23.09.2027","DATE","двадцять третє вересня дві тисячі двадцять сьомого року"),
    ("Зараз 12:00.","12:00","TIME","дванадцята година нуль хвилин"),
    ("Після 24 хв.","24 хв.","DURATION","двадцять чотири хвилини"),
    ("До 24 години.","24 години","DURATION","двадцять чотири години"),
    ("Після 24 хвилин 5 секунд.","24 хвилин 5 секунд","DURATION","двадцять чотири хвилини п’ять секунд"),
    ("Початок о 14:27.","14:27","TIME","інше читання"),
])
def test_out_of_scope(text,surface,kind,spoken):
    assert realize(text,fixture(text,surface,kind,spoken),spoken) is None


def test_invalid_date_rejected():
    text="До 30.02.2027."
    alt=fixture(text,"30.02.2027","DATE","тридцяте лютого")
    with pytest.raises(ValueError):
        realize(text,alt,alt.candidates[0].text)


def test_preserved_selection_and_augmented_provenance():
    text="До 26 днів."
    alt=fixture(text,"26 днів","DURATION","двадцять шість днів")
    analysis=AnalysisResult(text,"strict",None,(ClassificationPath(0,0,True,(alt.span,)),),(alt,),False,False,0,0)
    selected=SelectionResult("До двадцять шість днів.",(Decision(alt.span,"selected","test",Choice(0)),))
    updated,result,trace=realize_selection(analysis,selected)
    assert result.text=="До двадцяти шести днів."
    assert result.decisions[0].choice==Choice(0,1)
    assert len(analysis.alternatives[0].candidates)==1
    assert len(updated.alternatives[0].candidates)==2
    assert trace[0]["reason"]=="duration_written_unit_genitive"
    # An abstained span is never promoted by realization.
    abstained=SelectionResult(text,(Decision(alt.span,"abstained","test"),))
    assert realize_selection(analysis,abstained)==(analysis,abstained,())
    assert realize_selection(analysis,selected,max_candidates=1)==(analysis,selected,())
    # A lock prevents realization (outer runtime still rejects any invalid original edit).
    lock=ProtectedSpan(alt.span.start,alt.span.end,alt.span.surface)
    assert realize_selection(analysis,selected,(lock,))==(analysis,selected,())


def test_config():
    assert not RuntimeConfig().temporal_realization
    with pytest.raises(ValueError):
        RuntimeConfig(mode="deterministic_routed",temporal_realization=True)


@pytest.mark.parametrize("surface", ["3.3.2023", "2023-03-03", "3 березня", "3 бер.", "3 березня 2023 року"])
def test_event_day_case(surface):
    for prefix in ("Заявку отримали ", "На "):
        text = prefix + surface
        spoken = "третє березня"
        result = realize(text, fixture(text, surface, "DATE", spoken), spoken)
        if prefix == "На ":
            assert result is None
        else:
            assert result[0] == "третього березня"
