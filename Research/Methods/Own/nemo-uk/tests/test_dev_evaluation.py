"""DEV reference policies, report formats and cumulative hybrid configuration."""
from dataclasses import asdict
from hashlib import sha256
import json
import sys
from types import SimpleNamespace

import pytest

from scripts import dev_evaluation as dev
from scripts.dev_metrics import reference, score


def test_first_target_and_accepted_readings():
    spans = [{"start": 0, "end": 3, "targets": [{"text": "одна друга"}, {"text": "половина"}]}]
    text = "1/2."
    gold = reference(text, spans)
    assert gold == "одна друга."
    result = score(text, spans, gold, "половина.")
    assert (result["exact"], result["accepted"], result["word_edits"]) == (0, 1, 2)
    assert not score(text, spans, gold, "половина")["accepted"]
    with pytest.raises(ValueError, match="Invalid reference span"):
        reference(text, spans * 2)


def test_split_limit_and_duplicate_ids():
    data = b'{"id":1}\n{"id":1}\n'
    assert list(dev.records(data, 1)) == [{"id": 1}]
    with pytest.raises(ValueError, match="Duplicate record ID"):
        list(dev.records(data, None))


@pytest.mark.parametrize("step,baseline,feature", [
    ("P13", "P12", "compound_quantities"),
    ("P21", "P13", "measure_realization"),
    ("P22", "P21", "math_realization"),
])
def test_hybrid_pair(monkeypatch, step, baseline, feature):
    import uk_tn_runtime

    class Runtime:
        def __init__(self, config):
            self.config = config

        def normalize(self, text, include_analysis):
            assert include_analysis
            return SimpleNamespace(text=str(getattr(self.config, feature)), trace=[])

    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(
        set_num_threads=lambda n: None, set_num_interop_threads=lambda n: None))
    monkeypatch.setattr(uk_tn_runtime, "HybridRuntime", Runtime)
    args = SimpleNamespace(threads=1, semantic_head="head.json", cache_dir=None)
    config, predict = dev.hybrid_pair(args, step)
    flags = asdict(config)
    assert flags["compound_quantities"] == (step != "P13")
    assert flags["measure_realization"] == (step == "P22")
    assert predict("тест") == {baseline: "False", step: "True"}


@pytest.mark.parametrize("identifiers", [False, True])
def test_native_report(tmp_path, monkeypatch, identifiers):
    from nemo_text_processing.text_normalization.uk import sentence_candidates

    def normalize(text, **kwargs):
        enabled = kwargs.get("identifier_extensions") if identifiers else kwargs["wfst_extensions"]
        return "один" if enabled else text

    monkeypatch.setattr(sentence_candidates, "normalize_sentence", normalize)
    monkeypatch.setattr(dev, "SPLITS", {"sample": "dev.jsonl"})
    row = dict(id="a", text="1", spans=[{"start": 0, "end": 1, "class": "CARDINAL",
                                          "targets": [{"text": "один"}]}])
    data = json.dumps(row).encode()
    (tmp_path / "dev.jsonl").write_bytes(data)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["test", "identifiers" if identifiers else "expressions",
                                      "--dataset", str(tmp_path), "--output-dir", str(out)])
    dev.main()
    summary = json.loads((out / "summary.json").read_text())
    assert summary["input_sha256"]["dev.jsonl"] == sha256(data).hexdigest()
    results = summary["splits"]["sample"]
    before, after = ("P22", "P23") if identifiers else ("native", "wfst")
    assert results["sentence_class_metrics"]["CARDINAL"][after]["EM"] == 100
    assert results["changes"]["exact_gain" if identifiers else "native_exact_gain"] == 1
    predictions = json.loads((out / "sample-predictions.jsonl").read_text())
    assert predictions == {"id": "a", before: "1", after: "один"}
    change = json.loads((out / "sample-changes.jsonl").read_text())
    flags = change["flags"] if identifiers else change["comparisons"][before]
    assert flags["changed"] == flags["exact_gain"] == 1
    with pytest.raises(FileExistsError):
        dev.main()


@pytest.mark.parametrize("mode", ["p13", "p21", "p22"])
def test_hybrid_command(monkeypatch, mode):
    calls = []
    monkeypatch.setattr(dev, "run_hybrid", lambda args, step: calls.append(step))
    monkeypatch.setattr(sys, "argv", ["test", mode, "--dataset", "data",
                                      "--output-dir", "out", "--semantic-head", "head"])
    dev.main()
    assert calls == [mode.upper()]
