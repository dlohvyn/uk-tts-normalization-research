"""Offline diagnostics: no neural or grammar dependencies."""
import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location(
    "analyze_lm_scores", Path(__file__).resolve().parents[1] / "scripts/analyze_lm_scores.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def row(cid, kind, mode, text, score):
    return {"candidate_id": cid, "class": kind, "interpretation": mode,
            "text": text, "scores": {name: score for name in m.MODES}}


def test_ranking_and_duplicates():
    rows = [row("c0", "CARDINAL", None, "сім", -1),
            row("c1", "CARDINAL", None, "сім", -1),
            row("c2", "CARDINAL", None, "семи", -2)]
    assert m.rank(rows, "pll") == ("c0", 1)


def test_semantic_tie():
    rows = [row("c0", "CARDINAL", None, "сім", -1),
            row("c1", "DIGIT", "DIGIT_BY_DIGIT", "сім", -1)]
    assert m.rank(rows, "mean_pll") == (None, 0)


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_invalid_score(bad):
    with pytest.raises(ValueError):
        m.rank([row("c0", "CARDINAL", None, "сім", bad)], "pll")


def test_threshold_and_policy():
    key = ("record", 0, 4)
    rows = [row("c0", "DURATION", "HM", "дві години тридцять хвилин", -1),
            row("c1", "DURATION", "MS", "дві хвилини тридцять секунд", -3)]
    target = {key: {"accepted": set(), "surface": "2:30", "preserve": True}}
    base = {key: {"selected": None, "preserved": True}}
    trace = {key: {"rows": rows, "request": {"reason": "context_does_not_resolve_interpretation"}}}
    assert m.evaluate(target, base, trace, "pll", 0)["preservation"]["value"] == 0
    assert m.evaluate(target, base, trace, "pll", 2)["preservation"]["value"] == 1
    assert m.evaluate(target, base, trace, "pll", 0, defer_unresolved_mode=True)["preservation"]["value"] == 1


def test_same_text_tie_is_not_semantic_success():
    key = ("record", 0, 1)
    rows = [row("c0", "CARDINAL", None, "сім", -1),
            row("c1", "DIGIT", "DIGIT_BY_DIGIT", "сім", -1)]
    target = {key: {"accepted": {("CARDINAL", None, "сім")}, "surface": "7", "preserve": False}}
    base = {key: {"selected": None, "preserved": True}}
    trace = {key: {"rows": rows, "request": {"reason": "ambiguous_interpretation"}}}
    r = m.evaluate(target, base, trace, "pll", 0)
    assert r["counts"]["acceptable_same_text_ties"] == 1
    assert r["span_success"]["value"] == 0
    assert r["spoken_success"]["value"] == 0
