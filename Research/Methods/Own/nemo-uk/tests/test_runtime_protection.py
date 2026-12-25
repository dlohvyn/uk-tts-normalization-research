"""Protection contracts and source-offset preservation; no neural models."""
from types import SimpleNamespace
import pytest
from uk_tn_runtime import RuntimeConfig, HybridRuntime, ProtectedSpan
from uk_tn_runtime.protection import validate_locks,detect_structural,ProtectedSelector,verify_protected_selection
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import AnalysisResult,ClassificationPath,Alternative
from nemo_text_processing.text_normalization.uk.contextual_selection import Decision,select_analysis,SelectionResult
from nemo_text_processing.text_normalization.uk.reconstruction import Choice


def test_caller_offsets():
    text="😀 «0428»"
    locks=validate_locks(text,[{"start":3,"end":7,"surface":"0428"}])
    assert locks==(ProtectedSpan(3,7,"0428"),)


@pytest.mark.parametrize("locks",[
    [{"start":0,"end":3,"surface":"bad"}],
    [{"start":-1,"end":2,"surface":"25"}],
    [{"start":0,"end":2,"surface":"25"},{"start":1,"end":2,"surface":"5"}],
    [{"start":0,"end":2,"surface":"25","reason":"opaque_identifier"}],
])
def test_invalid_locks(locks):
    with pytest.raises(ValueError):
        validate_locks("25",locks)


def test_structural_detection():
    text="Артикул AX-704; v4.18.7, report_2027-03-09.csv; test42@example.org. https://example.org/42."
    assert {s.surface for s in detect_structural(text)}=={
        "AX-704","v4.18.7","report_2027-03-09.csv","test42@example.org","https://example.org/42"}


def test_digit_only_remains_eligible():
    assert detect_structural("Ідентифікатор 59026; 25 книжок; 15.08.2026.")==()


def fixture():
    text="25  42"
    a=Span(0,2,"25","CARDINAL","classified","integer")
    b=Span(4,6,"42","CARDINAL","classified","integer")
    alts=(Alternative(0,a,None,(Candidate("двадцять п’ять",0),),(0,),"classifier",False),
          Alternative(1,b,None,(Candidate("сорок два",0),),(0,),"classifier",False))
    return AnalysisResult(text,"strict",None,(ClassificationPath(0,0,True,(a,b)),),alts,False,False,0,0)


def test_partial_lock_blocks_whole_candidate_and_preserves_spaces():
    analysis=fixture()
    calls=[]
    class Selector:
        def choose(self,c):
            calls.append(c.span.surface)
            return Decision(c.span,"selected","test",Choice(c.alternatives[0].alternative_id))
    locks=validate_locks(analysis.text,[ProtectedSpan(1,2,"5")])
    result=select_analysis(analysis,ProtectedSelector(Selector(),locks))
    assert calls==["42"] and result.text=="25  сорок два"
    assert result.decisions[0].reason=="protected_source_interval"
    verify_protected_selection(analysis,result,locks)


def test_reconstruction_rejects_intersecting_plugin_choice():
    a=fixture()
    decision=Decision(a.alternatives[0].span,"selected","test",Choice(0))
    with pytest.raises(ValueError,match="violation"):
        verify_protected_selection(a,SelectionResult("двадцять п’ять  42",(decision,)),(ProtectedSpan(0,2,"25"),))


def test_reconstruction_rejects_untracked_edit():
    with pytest.raises(ValueError,match="reconstruction"):
        verify_protected_selection(fixture(),SelectionResult("25 43",()),(ProtectedSpan(0,2,"25"),))


def test_deterministic_mode_rejects_locks():
    with pytest.raises(ValueError,match="contextual"):
        RuntimeConfig(mode="deterministic_routed",structural_protection=True)
    runtime=HybridRuntime(RuntimeConfig(mode="deterministic_routed"))
    with pytest.raises(ValueError,match="contextual"):
        runtime.normalize("25",protected_spans=[ProtectedSpan(0,2,"25")])


def test_runtime_rules_real_lock():
    # Exercise the installed Ukrainian overlay, not a stub.
    result=HybridRuntime(RuntimeConfig(mode="rules")).normalize(
        "25  книжок; кількість: 42.",protected_spans=[ProtectedSpan(0,2,"25")])
    assert result.text=="25  книжок; кількість: сорок два."
    assert result.protected_spans[0].surface=="25"
    assert not any(d.choice is not None and d.span.start<2 for d in result.decisions)
