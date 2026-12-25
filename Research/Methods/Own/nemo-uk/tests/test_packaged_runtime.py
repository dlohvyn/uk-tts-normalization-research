"""Tests for installed runtime; no downloads or actual neural inference."""
import importlib
import subprocess
import sys
from types import SimpleNamespace
import pytest

from uk_tn_runtime import HybridRuntime,RuntimeConfig
from uk_tn_runtime import runtime as rt
from uk_tn_runtime.semantic import choose
from uk_tn_runtime.morphology import permits


def test_default_and_hybrid_requires_artifact():
    assert RuntimeConfig().shared_backbone
    assert RuntimeConfig().mode=="rules"
    for mode in ("hybrid_pll","hybrid_spacy_pll"):
        with pytest.raises(ValueError,match="saved semantic head"):
            RuntimeConfig(mode=mode)


def test_missing_artifact_fails_before_inference(tmp_path):
    with pytest.raises(FileNotFoundError):
        HybridRuntime(RuntimeConfig(mode="hybrid_pll",
                      semantic_head_path=str(tmp_path/"missing.json")))


def test_invalid_artifact_fails_before_inference(tmp_path):
    artifact=tmp_path/"head.json"
    artifact.write_text("{}")
    with pytest.raises(ValueError):
        HybridRuntime(RuntimeConfig(mode="hybrid_pll",semantic_head_path=str(artifact)))


def test_rule_mode_does_not_initialize_models(monkeypatch):
    monkeypatch.setattr(rt,"normalize_contextual",lambda text,**kw:
        (None,SimpleNamespace(text=text,decisions=())))
    runtime=HybridRuntime()
    assert runtime.normalize("Привіт.").text=="Привіт."
    assert runtime.providers.encoder is None
    assert runtime.providers.mlm is None
    assert runtime.providers.parser is None


def test_policy_contract():
    assert choose({"KEEP":-3,"CARDINAL":-1,"DIGIT":-2},("KEEP","DIGIT"))[0]=="DIGIT"
    assert permits({"case":"ins","gender":"f","animacy":None},
                   {"case":"ins","gender":"f","animacy":"animate"},"predicted_features")


def test_isolated_import(tmp_path):
    code = """import sys
from uk_tn_runtime import HybridRuntime,RuntimeConfig
r=HybridRuntime()
assert r.providers.mlm is None
for name in ('generate_context_dev','generate_context_dev_v02','context_classifier',
             'evaluate_hybrid','evaluate_ud_morphology','hybrid_selector','hybrid_runtime'):
    assert name not in sys.modules, name
print('OK')
"""
    result=subprocess.run([sys.executable,"-I","-c",code],cwd=tmp_path,
                          capture_output=True,text=True,check=False)
    assert result.returncode==0,result.stderr
    assert result.stdout.strip()=="OK"
