"""No model downloads or torch dependency for unit regression."""
import sys
from pathlib import Path
from types import SimpleNamespace
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from mlm_resolver import aggregate_scores, score_packet, choose_scored, MLMResolver
sys.path.pop(0)


def test_aggregate():
    s = aggregate_scores([-1., -3., -2.], [1, 2])
    assert (s.pll, s.mean_pll, s.span_mean_pll, s.tokens, s.span_tokens) == (-6., -2., -2.5, 3, 2)


@pytest.mark.parametrize("values,positions", [([], []), ([-1.], []),
    ([-1.], [1]), ([-1.], [0, 0]), ([float("nan")], [0])])
def test_invalid_aggregation(values, positions):
    with pytest.raises(ValueError):
        aggregate_scores(values, positions)


def packet():
    options = tuple(SimpleNamespace(candidate_id=f"c{i}", semiotic_class=kind,
                  interpretation=mode, text=text) for i, (kind, mode, text) in enumerate((
        ("CARDINAL", None, "двадцять п’ять"),
        ("DIGIT", "DIGIT_BY_DIGIT", "два п’ять"),
        ("CARDINAL", None, "двадцять п’ять"))))
    return SimpleNamespace(request_id="r", options=options, left_context="Маю ", right_context=" книжок.")


class FakeScorer:
    def __init__(self):
        self.calls = []

    def score(self, text, start, end):
        self.calls.append((text, start, end))
        if text[start:end] == "двадцять п’ять":
            return aggregate_scores([-1, -1, -1, -1], [1, 2])
        return aggregate_scores([-1, -4, -1], [1])


def test_packet_dedup_and_ranking():
    scorer = FakeScorer()
    rows = score_packet(packet(), scorer)
    assert len(scorer.calls) == 2 and len(rows) == 3
    assert scorer.calls[0][0] == "Маю двадцять п’ять книжок."
    for mode in ("pll", "mean_pll", "span_mean_pll"):
        assert choose_scored(rows, mode)[0] == "c0"
    assert choose_scored(rows, "pll", min_margin=3)[0] is None


def test_semantic_tie():
    rows = score_packet(packet(), FakeScorer())
    rows[1] = {**rows[1], "scores": rows[0]["scores"]}
    assert choose_scored(rows, "mean_pll") == (None, 0)


def test_resolver_contract():
    resolver = MLMResolver(FakeScorer())
    response = resolver.resolve_batch((packet(),))[0]
    assert response.request_id == "r" and response.candidate_id == "c0"


def test_token_budget_failure_abstains():
    class Reject:
        def score(self, *args):
            raise ValueError("Token budget exceeded")
    resolver = MLMResolver(Reject())
    assert resolver.resolve_batch((packet(),))[0].candidate_id is None
