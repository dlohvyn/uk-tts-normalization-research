"""Unit tests do not load encoder, sklearn, or WFST."""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from context_encoder import marked_input, token_indices, group_metrics, replay, read_baseline
from generate_context_dev import generate
sys.path.pop(0)


@pytest.mark.parametrize("mode",["original","masked"])
def test_marked_offsets(mode):
    r=generate()[0]
    text,a,b=marked_input(r,mode)
    assert text[a:b]==(r["surface"] if mode=="original" else r["shape"])


def test_token_selection():
    assert token_indices([(0,0),(0,3),(4,6),(6,8),(0,0),(0,0)],
        [1,1,1,1,1,0],[1,0,0,0,1,1],4,8)==([1,2,3],[2,3])


def test_empty_target():
    with pytest.raises(ValueError):
        token_indices([(0,0),(0,3)],[1,1],[1,0],4,5)


def test_group_metric():
    rs={k:{"family":"a" if k!="3" else "b","contrast_group":"c","decision":"DIGIT"} for k in ("1","2","3")}
    rows=[{"id":"1","prediction":"DIGIT"},{"id":"2","prediction":"KEEP"},{"id":"3","prediction":"DIGIT"}]
    m=group_metrics(rows,rs)
    assert m["families"]["macro_accuracy"]==.75
    assert m["families"]["all_correct"]==1
    assert m["contrast_groups"]["exact_group_accuracy"]==0


def test_replay_mask():
    r=generate()[0]
    rows=replay([r],[{"CARDINAL":-1,"DIGIT":-2,"KEEP":-3}],{r["id"]:("DIGIT","KEEP")},0)
    assert rows[0]["prediction"]=="DIGIT"


def test_wrong_fixture():
    with pytest.raises(ValueError,match="fixture differ"):
        read_baseline({"scope":"SYNTHETIC_DEV_NOT_INDEPENDENT_TEST","dataset_sha256":"x"},[],"y")


def test_encoder_disables_unused_pooler(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from context_encoder import Encoder

    model = Mock()
    model.to.return_value = model
    model.eval.return_value = model
    model.config = SimpleNamespace(_commit_hash="pinned")
    model.parameters.return_value = []
    loader = Mock(return_value=model)
    tokenizer_loader = Mock(return_value=SimpleNamespace(is_fast=True))
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(
        AutoModel=SimpleNamespace(from_pretrained=loader),
        AutoTokenizer=SimpleNamespace(from_pretrained=tokenizer_loader)))

    encoder = Encoder("ukr-models/xlm-roberta-base-uk", "pinned",
                      "cpu", 16, 128, True)
    loader.assert_called_once_with("ukr-models/xlm-roberta-base-uk",
        add_pooling_layer=False, revision="pinned",
        local_files_only=True, trust_remote_code=False)
    assert "add_pooling_layer" not in tokenizer_loader.call_args.kwargs
    model.requires_grad_.assert_called_once_with(False)
    assert encoder.revision == "pinned"
