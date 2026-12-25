"""OPT-03A: bounded, surface-local immutable WFST probe reuse.

Only wraps the frozen hypothesis_analysis.probe_span call site. The
original probe depends on the surface slice, ordered requested kinds,
profile, locale, graph directory and candidate limit. No context or
selection results are cached. One cache per sequential experiment.
"""
from collections import OrderedDict
from dataclasses import replace
from time import perf_counter


class ProbeCache:
    def __init__(self, probe, capacity=128):
        if type(capacity) is not int or not 0 <= capacity <= 4096:
            raise ValueError("Probe capacity must be 0..4096")
        self.probe = probe
        self.capacity = capacity
        self.entries = OrderedDict()
        self.hits = self.misses = self.evictions = self.failures = 0
        self.probe_seconds = 0.

    def __call__(self, text, start, end, kinds, *, profile, cache_dir,
                 format_locale, max_candidates):
        # This is an internal call-site adapter, not a public API.
        # Delegate malformed offsets directly to the original contract.
        kwargs = dict(profile=profile, cache_dir=cache_dir,
                      format_locale=format_locale, max_candidates=max_candidates)
        if (not isinstance(text, str) or type(start) is not int or type(end) is not int
                or not 0 <= start < end <= len(text)):
            return self.probe(text, start, end, kinds, **kwargs)
        ordered = tuple(kinds)
        surface = text[start:end]
        key = (surface, ordered, profile, cache_dir, format_locale, max_candidates)
        if key in self.entries:
            self.hits += 1
            self.entries.move_to_end(key)
            return tuple(replace(h, span=replace(h.span, start=start, end=end))
                         for h in self.entries[key])
        self.misses += 1
        t = perf_counter()
        try:
            result = self.probe(text, start, end, ordered, **kwargs)
        except Exception:
            self.failures += 1
            raise
        finally:
            self.probe_seconds += perf_counter() - t
        if self.capacity:
            if not isinstance(result, tuple) or any(
                    (h.span.start, h.span.end, h.span.surface) != (start, end, surface)
                    for h in result):
                raise ValueError("Unexpected probe result contract")
            # Frozen hypothesis, span and candidate dataclasses. Store
            # relative intervals; do not retain the source sentence.
            self.entries[key] = tuple(replace(h, span=replace(h.span, start=0, end=len(surface)))
                                      for h in result)
            if len(self.entries) > self.capacity:
                self.entries.popitem(last=False)
                self.evictions += 1
        return result

    def clear_entries(self):
        self.entries.clear()

    def stats(self):
        return {"capacity":self.capacity,"entries":len(self.entries),"hits":self.hits,
                "misses":self.misses,"evictions":self.evictions,"failures":self.failures,
                "probe_seconds":self.probe_seconds,
                "cached_candidate_occurrences":sum(len(h.candidates) for r in self.entries.values() for h in r)}
