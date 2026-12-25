"""Metrics and diagnostic capture contract; no neural inference."""
import sys
from pathlib import Path
from types import SimpleNamespace
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from evaluate_core_dev import summarize,evaluate
sys.path.pop(0)
from uk_tn_runtime import HybridRuntime,RuntimeConfig
from nemo_text_processing.text_normalization.uk.contracts import Span
from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative,AnalysisResult,ClassificationPath
from nemo_text_processing.text_normalization.uk.contextual_selection import Decision
from nemo_text_processing.text_normalization.uk.reconstruction import Choice


def test_capture_analysis_is_opt_in(monkeypatch):
    from uk_tn_runtime import runtime as rt
    a=object()
    monkeypatch.setattr(rt,"normalize_contextual",lambda text,**kw:(a,SimpleNamespace(text=text,decisions=())))
    engine=HybridRuntime()
    assert engine.normalize("Привіт").analysis is None
    assert engine.normalize("Привіт",include_analysis=True).analysis is a


def test_deterministic_has_no_analysis():
    with pytest.raises(ValueError,match="contextual"):
        HybridRuntime(RuntimeConfig(mode="deterministic_routed")).normalize("25",include_analysis=True)


def test_preservation_and_extra_edit_metrics():
    text="25 42"
    s=Span(0,2,"25","CARDINAL","classified","integer")
    t=Span(3,5,"42","CARDINAL","classified","integer")
    a=Alternative(0,s,None,(Candidate("двадцять п’ять",0),),(0,),"classifier",False)
    b=Alternative(1,t,None,(Candidate("сорок два",0),),(0,),"classifier",False)
    analysis=AnalysisResult(text,"strict",None,(ClassificationPath(0,0,True,(s,t)),),(a,b),False,False,0,0)
    row={"id":"x","text":text,"split":"calibration","review_status":"provisional",
         "accepted_outputs":["25 сорок два"],"targets":[
             {"start":0,"end":2,"surface":"25","action":"KEEP","semantic_class":"IDENTIFIER","protection_reason":"opaque_identifier"},
             {"start":3,"end":5,"surface":"42","action":"NORMALIZE","semantic_class":"CARDINAL","accepted":[{"class":"CARDINAL","interpretation":None,"text":"сорок два"}]}]}
    result=SimpleNamespace(text="двадцять п’ять сорок два",analysis=analysis,protected_spans=(),
        decisions=(Decision(s,"selected","test",Choice(0)),Decision(t,"selected","test",Choice(1))),trace=(),seconds=0)
    record=evaluate(row,result)
    m=summarize([record])
    assert m["keep_copy_success"]["numerator"]==0
    assert m["normalizable_span_success"]["numerator"]==1
    assert m["mixed_sentence_accuracy"]["numerator"]==0
    assert m["extra_edits"]==0


def test_missing_analysis_rejected():
    with pytest.raises(ValueError,match="analysis"):
        evaluate({"text":"x"},SimpleNamespace(analysis=None))
