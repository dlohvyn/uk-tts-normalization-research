"""Deterministic greedy and weighted interval scheduling solvers."""

from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from .contracts import SelectedSpan


def _key(span: SelectedSpan) -> tuple[int, int, str, str]:
    return span.start, span.end, span.ref.candidate_id, span.ref.hypothesis_id


def greedy(spans: Sequence[SelectedSpan]) -> tuple[SelectedSpan, ...]:
    selected = []
    starts = []
    for span in sorted(spans, key=lambda x: (-x.weight.value, x.start - x.end, _key(x))):
        index = bisect_left(starts, span.start)
        if index and selected[index - 1].end > span.start:
            continue
        if index < len(starts) and starts[index] < span.end:
            continue
        starts.insert(index, span.start)
        selected.insert(index, span)
    return tuple(selected)


@dataclass(frozen=True, slots=True)
class _Schedule:
    score: tuple[Fraction, int, int] = (Fraction(), 0, 0)
    last: SelectedSpan | None = None
    previous: "_Schedule | None" = None

    def append(self, span: SelectedSpan) -> "_Schedule":
        total, covered, inverse_count = self.score
        score = (total + span.weight.value, covered + span.end - span.start, inverse_count - 1)
        return _Schedule(score, span, self)

    def spans(self) -> tuple[SelectedSpan, ...]:
        reverse = []
        current = self
        while current.last is not None:
            reverse.append(current.last)
            current = current.previous
        return tuple(reversed(reverse))


def wis(spans: Sequence[SelectedSpan]) -> tuple[SelectedSpan, ...]:
    ordered = sorted(spans, key=lambda x: (x.end, _key(x)))
    ends = [span.end for span in ordered]
    dp = [_Schedule()]
    for index, span in enumerate(ordered):
        predecessor = bisect_right(ends, span.start, hi=index)
        take = dp[predecessor].append(span)
        skip = dp[-1]
        if take.score == skip.score:
            # Equal-length prefix paths keep this order when the same interval is appended.
            better = tuple(map(_key, take.spans())) < tuple(map(_key, skip.spans()))
        else:
            better = take.score > skip.score
        dp.append(take if better else skip)
    return dp[-1].spans()
