"""Lazy reuse of the existing 21 CARDINAL feature relations.

Sequential per-provider lifetime; no changes to grammar/FAR fingerprints.
Keep graphs private and use read-only rewrite operations.
"""
from collections import defaultdict
import re
from time import perf_counter


class FeatureGraphs:
    def __init__(self, *, combinations=None, compile_graph=None, rewrite_one=None):
        self._combinations=combinations
        self._compile=compile_graph
        self._rewrite=rewrite_one
        self._graphs={}
        self.compile_seconds=0.
        self.rewrite_seconds=0.
        self.rewrites=0

    def _defaults(self):
        if self._combinations is None:
            from nemo_text_processing.text_normalization.uk.candidates import feature_combinations
            self._combinations=feature_combinations
        if self._compile is None:
            from nemo_text_processing.text_normalization.uk.taggers.cardinal import cardinal_graph
            self._compile=cardinal_graph
        if self._rewrite is None:
            import pynini
            from pynini.lib import rewrite
            def one(raw, graph):
                try:
                    return rewrite.one_top_rewrite(pynini.accep(pynini.escape(raw)), graph)
                except rewrite.Error as exc:
                    raise ValueError("Feature relation has no unique output") from exc
            self._rewrite=one

    def __call__(self, surfaces):
        values=sorted(set(surfaces))
        if any(not re.fullmatch(r"[1-9][0-9]{0,11}", s) for s in values):
            raise ValueError("Unsupported CARDINAL surface")
        if not values:
            return {}
        self._defaults()
        bundles=tuple(self._combinations())
        if len(bundles)!=21 or len(set(bundles))!=21:
            raise ValueError("Unexpected CARDINAL feature inventory")
        result={s:defaultdict(list) for s in values}
        for bundle in bundles:
            if bundle not in self._graphs:
                t=perf_counter()
                self._graphs[bundle]=self._compile(*bundle)
                self.compile_seconds+=perf_counter()-t
            graph=self._graphs[bundle]
            case,gender,animacy=bundle
            for raw in values:
                t=perf_counter()
                try:
                    text=self._rewrite(raw,graph)
                finally:
                    self.rewrite_seconds+=perf_counter()-t
                self.rewrites+=1
                result[raw][text].append({"case":case,"gender":gender,
                    "animacy":animacy if case=="acc" else None})
        return {s:dict(forms) for s,forms in result.items()}

    def stats(self):
        return {"compiled_graphs":len(self._graphs),"compile_seconds":self.compile_seconds,
                "rewrite_seconds":self.rewrite_seconds,"rewrites":self.rewrites,
                "states":sum(g.num_states() for g in self._graphs.values())}
