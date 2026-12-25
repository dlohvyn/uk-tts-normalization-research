"""Pure deterministic interval selectors; scores are experimental, not probabilities."""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from collections.abc import Mapping


class SelectionStrategy(str, Enum):
    GREEDY_PRIORITY = 'greedy_priority'
    LONGEST_MATCH = 'longest_match'
    SPECIFICITY = 'specificity'
    WEIGHTED_INTERVAL = 'weighted_interval'


DEFAULT_SPECIFICITY = {
    'MEASURE.simple_quantity': 3,
    'DECIMAL.explicit_precision': 2,
    'CARDINAL.basic': 1,
}


@dataclass(frozen=True)
class SelectionConfig:
    strategy: SelectionStrategy | str = SelectionStrategy.GREEDY_PRIORITY
    specificity: Mapping[str, int] = field(default_factory=lambda: DEFAULT_SPECIFICITY.copy())
    weights: Mapping[str, int] = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, 'strategy', SelectionStrategy(self.strategy))
        for name in ('specificity', 'weights'):
            source = getattr(self, name)
            if not isinstance(source, Mapping):
                raise TypeError(f'{name} must be a mapping')
            values = dict(source)
            if any(not isinstance(k, str) or not k or type(v) is not int for k,v in values.items()):
                raise ValueError(f'{name} requires rule IDs and integer scores')
            object.__setattr__(self, name, MappingProxyType(values))

    def specificity_of(self, c):
        return self.specificity.get(c.rule.spec.id, 0)

    def weight_of(self, c):
        return self.weights.get(c.rule.spec.id, c.rule.spec.priority)


def priority_key(c):
    return (-c.rule.spec.priority, c.rule_order, c.start, c.end, c.index)


def greedy(candidates, key):
    accepted, starts = [], []
    for c in sorted(candidates, key=key):
        k = bisect_left(starts, c.start)
        if (k and accepted[k-1].end > c.start) or (k < len(accepted) and accepted[k].start < c.end):
            continue
        starts.insert(k,c.start)
        accepted.insert(k,c)
    return tuple(accepted)


def weighted_interval(candidates, weight):
    """Maximize additive integer weight over disjoint half-open intervals.

    Deterministic tie: exclude the current end-sorted interval on equality.
    Empty selection allowed; zero/negative weights need not be selected.
    Sorting and predecessor lookup O(n log n), DP/reconstruction O(n).
    """
    ordered = sorted(candidates, key=lambda c: (c.end, c.start, *priority_key(c)))
    ends = [c.end for c in ordered]
    prev = [bisect_right(ends, c.start, 0, i) for i,c in enumerate(ordered)]
    scores = [0] * (len(ordered)+1)
    take = [False] * len(ordered)
    for i,c in enumerate(ordered):
        include = weight(c) + scores[prev[i]]
        if include > scores[i]:
            scores[i+1], take[i] = include, True
        else:
            scores[i+1] = scores[i]
    result = []
    i = len(ordered)
    while i:
        if take[i-1]:
            result.append(ordered[i-1])
            i = prev[i-1]
        else:
            i -= 1
    return tuple(reversed(result))


def choose(candidates, config):
    if config.strategy is SelectionStrategy.GREEDY_PRIORITY:
        return greedy(candidates, priority_key)
    if config.strategy is SelectionStrategy.LONGEST_MATCH:
        return greedy(candidates, lambda c: (-(c.end-c.start), *priority_key(c)))
    if config.strategy is SelectionStrategy.SPECIFICITY:
        return greedy(candidates, lambda c: (-config.specificity_of(c), -(c.end-c.start), *priority_key(c)))
    if config.strategy is SelectionStrategy.WEIGHTED_INTERVAL:
        return weighted_interval(candidates, config.weight_of)
    raise ValueError(config.strategy)
