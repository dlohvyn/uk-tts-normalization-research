"""OPT-03B: reuse one classification lattice, preserving primary extraction."""
from time import perf_counter


class PathReuse:
    """Frozen internal call-site replacement; no cross-request lattice cache."""
    def __init__(self, original, *, reuse):
        self.original = original
        self.reuse = reuse
        self.calls = self.nonempty_calls = 0
        self.seconds = 0.

    def __call__(self, text, profile, directory, locale, maximum, delta):
        self.calls += 1
        self.nonempty_calls += bool(text.strip())
        start = perf_counter()
        try:
            if not self.reuse:
                return self.original(text, profile, directory, locale, maximum, delta)
            return shared_paths(text, profile, directory, locale, maximum, delta)
        finally:
            self.seconds += perf_counter() - start

    def stats(self):
        return {"calls": self.calls, "nonempty_calls": self.nonempty_calls,
                "logical_classifier_compositions": self.nonempty_calls * (1 if self.reuse else 2),
                "seconds": self.seconds}


def shared_paths(text, profile, directory, locale, maximum, delta):
    from nemo_text_processing.text_normalization.uk import hypothesis_analysis as ha
    if not text.strip():
        return [("", 0.0, True)], False
    classifier = ha._classifier_for(profile, directory, locale)
    lattice = ha.rewrite.rewrite_lattice(ha._literal(text), classifier)
    results = ha.extract_candidates(lattice, maximum + 1)
    # Same single-best operation as top_rewrite, not results[0].text:
    # sorting the N-best list changes tie resolution.
    primary = ha.rewrite.lattice_to_top_string(lattice)
    minimum = results[0].cost
    others = [c for c in results if c.text != primary and c.cost <= minimum + delta]
    paths = [(primary, minimum, True)]
    paths.extend((c.text, c.cost, False) for c in others[:maximum - 1])
    return paths, len(others) >= maximum or len(results) == maximum + 1
