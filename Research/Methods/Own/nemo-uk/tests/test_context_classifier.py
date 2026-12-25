"""Synthetic fixture and classifier logic; no sklearn/WFST import required."""
import sys
from pathlib import Path
from collections import Counter
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from generate_context_dev import generate, validate
from context_classifier import features, choose, summarize
sys.path.pop(0)


def test_deterministic_fixture():
    rows = generate()
    assert rows == generate()
    assert Counter(r["split"] for r in rows) == {"train": 192, "calibration": 40, "validation": 102}
    assert all(r["review_status"] == "provisional" for r in rows)


def test_cross_split_leakage():
    rows = generate()
    item = dict(rows[0], split="validation", id="different", text=rows[0]["text"]+"!")
    with pytest.raises(ValueError, match="leakage"):
        validate(rows+[item])


def test_complete_contrasts():
    rows = generate()
    group = rows[0]["contrast_group"]
    with pytest.raises(ValueError, match="Incomplete"):
        validate([r for r in rows if r["contrast_group"] != group or r["decision"] != "DIGIT"])


def test_features_mask_surface():
    r = generate()[0]
    assert r["surface"] in features(r, "original")
    assert r["surface"] not in features(r, "masked")
    assert features(r, "shape") == r["shape"]


def test_candidate_mask_and_abstention():
    scores = {"CARDINAL": -1, "DIGIT": -2, "KEEP": -3}
    assert choose(scores, ("DIGIT", "KEEP")) == ("DIGIT", 1)
    assert choose(scores, ("DIGIT", "KEEP"), 1) == ("KEEP", 1)
    assert choose(scores, ("KEEP",)) == ("KEEP", None)


def test_metrics():
    rows = [{"gold":"DIGIT", "prediction":"CARDINAL", "permitted":["DIGIT","CARDINAL","KEEP"]},
            {"gold":"KEEP", "prediction":"KEEP", "permitted":["KEEP"]}]
    m = summarize(rows)
    assert m["decision_accuracy"]["value"] == .5
    assert m["selective_accuracy"]["value"] == 0
    assert m["preservation"]["value"] == 1
    assert m["candidate_availability"]["value"] == 1
