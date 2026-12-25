"""Shared encoder identity and lazy provider ownership; no model downloads."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from context_encoder import Encoder
from hybrid_runtime import RuntimeConfig,LocalProviders
from verify_shared_backbone import parameter_inventory
sys.path.pop(0)


def fake_mlm():
    backbone=Mock()
    backbone.eval.return_value=backbone
    backbone.pooler=None
    backbone.parameters.return_value=[SimpleNamespace(numel=lambda:100)]
    model=SimpleNamespace(config=SimpleNamespace(model_type="xlm-roberta"),base_model=backbone)
    return SimpleNamespace(model=model,tokenizer=SimpleNamespace(is_fast=True),
                           torch=object(),device="cpu",revision="pinned")


def test_borrow_backbone():
    mlm=fake_mlm()
    enc=Encoder.from_mlm(mlm)
    assert enc.model is mlm.model.base_model
    assert enc.tokenizer is mlm.tokenizer
    assert enc.parameters==100 and enc.revision=="pinned"
    enc.model.requires_grad_.assert_called_once_with(False)


@pytest.mark.parametrize("failure",["wrong_model","pooler","slow_tokenizer"])
def test_incompatible_backbone(failure):
    mlm=fake_mlm()
    if failure=="wrong_model":
        mlm.model.config.model_type="bert"
    elif failure=="pooler":
        mlm.model.base_model.pooler=object()
    else:
        mlm.tokenizer.is_fast=False
    with pytest.raises(ValueError):
        Encoder.from_mlm(mlm)


def test_lazy_shared_provider(monkeypatch):
    providers=LocalProviders(RuntimeConfig(shared_backbone=True))
    mlm=fake_mlm()
    monkeypatch.setattr(providers,"_load_mlm",lambda:mlm)
    assert providers.encoder is None
    assert providers._load_encoder().model is mlm.model.base_model


def test_unique_parameter_inventory():
    p=SimpleNamespace(numel=lambda:100,element_size=lambda:4)
    q=SimpleNamespace(numel=lambda:20,element_size=lambda:2)
    a=SimpleNamespace(parameters=lambda:[p])
    b=SimpleNamespace(parameters=lambda:[p,q])
    assert parameter_inventory(a,b)=={"parameters":120,"parameter_bytes":440}
