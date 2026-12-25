"""Ukrainian normalization from source intervals to a verified spoken sentence."""
from dataclasses import dataclass
from time import perf_counter

from nemo_text_processing.text_normalization.uk import hypothesis_analysis
from nemo_text_processing.text_normalization.uk.class_routed import normalize_routed
from nemo_text_processing.text_normalization.uk.contextual_selection import (
    RuleSelector, SelectionResult, normalize_contextual, select_analysis,
)

from .config import MODES, OPTIMIZATION_PROFILES, RuntimeConfig
from .format_locale import infer_format_locale
from .protection import (
    ProtectedSelector, ProtectedSpan, detect_structural, validate_locks, verify_protected_selection,
)
from .providers import LocalProviders, ProvenanceCache
from .selector import HybridSelector, MORPHOLOGY_POLICIES
from .morphology import MORPHOLOGY_STRATEGIES
from .semantic_head import MODEL, MODEL_REV, load

# Analysis has a fixed search width. RuntimeConfig.max_candidates limits
# contextual scoring and realization independently of hypothesis generation.
ANALYSIS_LIMIT = 32


@dataclass(frozen=True)
class RuntimeResult:
    text: str
    mode: str
    decisions: tuple | None
    trace: tuple
    seconds: float
    protected_spans: tuple[ProtectedSpan, ...] = ()
    analysis: object | None = None
    initial_analysis: object | None = None
    temporal_realizations: tuple = ()
    compound_compositions: tuple = ()
    numeric_resolutions: tuple = ()
    quantity_realizations: tuple = ()
    lexical_resolutions: tuple = ()
    temporal_digit_resolutions: tuple = ()
    compound_quantity_realizations: tuple = ()
    measure_realizations: tuple = ()
    math_realizations: tuple = ()


@dataclass(frozen=True)
class _Selection:
    """One sentence's hypotheses and decisions before linguistic refinement."""
    analysis: hypothesis_analysis.AnalysisResult
    result: SelectionResult
    trace: tuple = ()
    numeric: tuple = ()
    temporal_digits: tuple = ()


class HybridRuntime:
    """Sequential runtime. Providers and caches persist across sentences."""

    def __init__(self, config=None, *, providers=None, provenance=None, score_observer=None):
        self.config = RuntimeConfig() if config is None else config
        optimized = self.config.optimization_profile != "h1"
        if providers is not None and optimized:
            raise ValueError("Optimized profiles require local providers")
        self.providers = LocalProviders(self.config, head_loader=load) if providers is None else providers
        self.score_observer = score_observer
        self.probe_cache = None
        if optimized:
            from .probe_cache import ProbeCache
            self.probe_cache = ProbeCache(hypothesis_analysis.probe_span, 128)
        if provenance is None:
            provenance = ProvenanceCache(self.config.provenance_cache_size)
        self.provenance = provenance

    def normalize(self, text, *, format_locale=None, protected_spans=(), include_analysis=False):
        """Prepare source constraints, choose a reading, then refine and verify it."""
        if not isinstance(text, str) or len(text) > 4096:
            raise ValueError("Expected presegmented text of at most 4096 characters")
        if type(include_analysis) is not bool:
            raise ValueError("include_analysis must be boolean")
        if include_analysis and self.config.mode == "deterministic_routed":
            raise ValueError("Analysis diagnostics require a contextual mode")

        started = perf_counter()
        protected, options = self._prepare(text, protected_spans, format_locale)
        if self.config.mode == "deterministic_routed":
            output = normalize_routed(text, **options)
            return RuntimeResult(text=output, mode=self.config.mode, decisions=None,
                                 trace=(), seconds=perf_counter() - started)

        initial, selected = self._analyze_and_select(text, protected, options)
        analysis, result, diagnostics = self._realize(selected, protected)
        if protected:
            verify_protected_selection(analysis, result, protected)

        return RuntimeResult(
            text=result.text, mode=self.config.mode, decisions=result.decisions,
            trace=selected.trace, seconds=perf_counter() - started, protected_spans=protected,
            analysis=analysis if include_analysis else None,
            initial_analysis=initial if include_analysis and self.config.capture_initial_analysis else None,
            numeric_resolutions=selected.numeric, temporal_digit_resolutions=selected.temporal_digits,
            **diagnostics,
        )

    def _prepare(self, text, locks, locale):
        """Resolve protection before inferring the locale from the remaining text."""
        protected = validate_locks(text, locks)
        if self.config.structural_protection:
            protected += detect_structural(text)
        if protected and self.config.mode == "deterministic_routed":
            raise ValueError("Explicit protection requires a contextual mode with edit provenance")
        if locale is None and self.config.numeric_context:
            locale = infer_format_locale(text, protected)
        options = dict(profile="strict", cache_dir=self.config.cache_dir, format_locale=locale)
        if self.probe_cache is not None:
            options.update(probe=self.probe_cache, reuse_classifier=True)
        return protected, options

    def _analyze_and_select(self, text, protected, options):
        """Keep original hypotheses for diagnostics and select only once."""
        if self.config.mode == "rules" and not protected:
            initial, result = normalize_contextual(text, max_candidates=ANALYSIS_LIMIT, **options)
            return initial, _Selection(initial, result)

        # Locked input must never pass through an unprotected selector.
        initial = hypothesis_analysis.analyze_sentence(text, max_candidates=ANALYSIS_LIMIT, **options)
        if self.config.mode == "rules":
            result = select_analysis(initial, ProtectedSelector(RuleSelector(), protected))
            return initial, _Selection(initial, result)
        return initial, self._select_hybrid(text, initial, protected)

    def _hybrid_selector(self):
        """Create a fresh scoring budget, parse cache and trace for this sentence."""
        config = self.config
        return HybridSelector(
            semantic=self.providers.semantic, score=self.providers.score,
            parser=self.providers, provenance=self.provenance,
            morphology_policy=config.effective_morphology_policy,
            morphology_penalty=config.morphology_penalty,
            semantic_margin=config.semantic_margin, pll_margin=config.pll_margin,
            max_candidates=config.max_candidates, max_scored_spans=config.max_scored_spans,
            cache={}, integer_evidence=config.integer_evidence,
            morphology_strategy=config.morphology_strategy,
            prefill=self.providers.prefill_scores if config.optimization_profile == "h2e" else None,
            score_observer=self.score_observer,
        )

    def _select_hybrid(self, text, analysis, protected):
        """Add contextual proposals, then apply source protection as the outer gate."""
        base = selector = self._hybrid_selector()
        numeric = temporal_digits = ()
        limit = self.config.max_candidates
        if self.config.numeric_context:
            from .numeric_context import NumericSelector, proposals

            def parse_once():
                key = ("parse", text)
                if key not in base.cache:
                    base.cache[key] = self.providers.parse(text)
                return base.cache[key]

            analysis, choices, numeric = proposals(analysis, parse_once, protected, limit)
            selector = NumericSelector(base, choices, numeric)
        if self.config.temporal_digit_context:
            from .temporal_digit_context import TemporalDigitSelector, proposals as temporal_proposals

            analysis, choices, temporal_digits = temporal_proposals(analysis, protected, limit)
            selector = TemporalDigitSelector(selector, base, choices, temporal_digits)
        if protected:
            selector = ProtectedSelector(selector, protected)
        result = select_analysis(analysis, selector)
        return _Selection(analysis, result, trace=tuple(base.trace),
                          numeric=numeric, temporal_digits=temporal_digits)

    def _realize(self, selected, protected):
        """Each enabled pass receives the preceding pass's analysis and reconstructed text."""
        config = self.config
        limit = config.max_candidates
        analysis, result = selected.analysis, selected.result
        diagnostics = {}
        if config.temporal_realization or config.quantity_realization:
            from .temporal_realization import realize_selection

        if config.temporal_realization:
            analysis, result, diagnostics["temporal_realizations"] = realize_selection(
                analysis, result, protected, limit)
        if config.quantity_realization:
            from .quantity_realization import realize_standard

            analysis, result, diagnostics["quantity_realizations"] = realize_selection(
                analysis, result, protected, limit, realizer=realize_standard,
                decision_reason="quantity_context_realization")
        if config.compound_composition:
            from .compound_composition import compose_selection

            analysis, result, diagnostics["compound_compositions"] = compose_selection(
                analysis, result, protected)
        if config.compound_quantities:
            from .compound_quantities import realize as realize_compound

            analysis, result, diagnostics["compound_quantity_realizations"] = realize_compound(
                analysis, result, protected, limit)
        if config.measure_realization:
            from .measure_realization import realize as realize_measure

            analysis, result, diagnostics["measure_realizations"] = realize_measure(
                analysis, result, protected, limit)
        if config.math_realization:
            from .math_realization import realize as realize_math

            analysis, result, diagnostics["math_realizations"] = realize_math(
                analysis, result, protected, limit)
        if config.lexical_context:
            from .lexical_context import refine

            analysis, result, diagnostics["lexical_resolutions"] = refine(
                analysis, result, self.providers.parse, protected, limit)
        return analysis, result, diagnostics
