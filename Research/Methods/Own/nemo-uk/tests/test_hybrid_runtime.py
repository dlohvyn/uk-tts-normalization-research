"""Facade and on-demand cache contracts, no model downloads."""
from pathlib import Path
from types import SimpleNamespace
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import hybrid_runtime as rt
sys.path.pop(0)


def test_invalid_config():
    for kwargs in ({"mode":"bad"},{"device":"bad"},{"semantic_margin":float("nan")},{"provenance_cache_size":0}):
        with pytest.raises(ValueError):
            rt.RuntimeConfig(**kwargs)


def test_lru():
    calls=[]
    def builder(values):
        calls.extend(values)
        return {s:{"reading":[{"case":"nom"}]} for s in values}
    c=rt.ProvenanceCache(2,builder)
    c.get("1"); c.get("2"); c.get("1"); c.get("3"); c.get("2")
    assert calls==["1","2","3","2"]
    assert c.stats()["entries"]==2 and c.stats()["hits"]==1
    assert c.get("001") is None


def test_provenance_error():
    def builder(values):
        raise ValueError("unavailable")
    c=rt.ProvenanceCache(builder=builder)
    assert c.get("2") is None and c.stats()["failures"]==1
    assert c.stats()["entries"]==0


def test_rules_does_not_initialize_models(monkeypatch):
    monkeypatch.setattr(rt,"normalize_contextual",lambda text,**kw: (None,SimpleNamespace(text=text,decisions=())))
    runtime=rt.HybridRuntime()
    assert runtime.normalize("25").text=="25"
    assert runtime.providers.metadata=={}


def test_deterministic(monkeypatch):
    monkeypatch.setattr(rt,"normalize_routed",lambda text,**kw:"два")
    r=rt.HybridRuntime(rt.RuntimeConfig(mode="deterministic_routed")).normalize("2")
    assert r.text=="два" and r.decisions is None


def test_hybrid_new_selector_each_sentence(monkeypatch):
    monkeypatch.setattr(rt,"normalize_contextual",lambda text,**kw:(text,None))
    calls=[]
    def selector(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(trace=[])
    monkeypatch.setattr(rt,"HybridSelector",selector)
    monkeypatch.setattr(rt,"select_analysis",lambda a,s:SimpleNamespace(text=a,decisions=()))
    providers=SimpleNamespace(semantic=None,score=None)
    r=rt.HybridRuntime(rt.RuntimeConfig(mode="hybrid_spacy_pll"),providers=providers)
    r.normalize("2"); r.normalize("3")
    assert calls[0]["cache"] is not calls[1]["cache"]
    assert calls[0]["provenance"] is calls[1]["provenance"]
    assert calls[0]["use_morphology"]


def test_input_limit():
    with pytest.raises(ValueError):
        rt.HybridRuntime().normalize("а"*4097)
