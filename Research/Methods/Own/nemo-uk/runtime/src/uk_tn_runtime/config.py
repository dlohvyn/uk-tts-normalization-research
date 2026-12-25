"""Runtime modes, selection budgets and optional linguistic passes."""
from dataclasses import dataclass
import math

from .morphology import MORPHOLOGY_STRATEGIES
from .selector import validate_policy

MODES = ("deterministic_routed", "rules", "hybrid_pll", "hybrid_spacy_pll")
OPTIMIZATION_PROFILES = ("h1", "h2d", "h2e")

# Keep validation order stable when several options are invalid.
_CONTEXTUAL = MODES[1:]
_SPACY = ("hybrid_spacy_pll",)
_PASS_REQUIREMENTS = (
    ("math_realization", _SPACY, "Math realization requires hybrid_spacy_pll"),
    ("measure_realization", _SPACY, "Measure realization requires hybrid_spacy_pll"),
    ("compound_quantities", _SPACY, "Compound quantities require hybrid_spacy_pll"),
    ("temporal_digit_context", _SPACY, "Temporal digit context requires hybrid_spacy_pll"),
    ("lexical_context", _SPACY, "Lexical context requires hybrid_spacy_pll"),
    ("quantity_realization", _CONTEXTUAL, "Quantity realization requires contextual selection"),
    ("numeric_context", _SPACY, "Numeric context requires hybrid_spacy_pll"),
    ("compound_composition", _CONTEXTUAL, "Compound composition requires contextual selection"),
    ("temporal_realization", _CONTEXTUAL, "Temporal realization requires contextual selection"),
)


@dataclass(frozen=True)
class RuntimeConfig:
    """Settings shared by the CLI, Python API and experiment runners."""

    mode: str = "rules"
    cache_dir: str | None = None
    device: str = "auto"
    local_files_only: bool = True
    semantic_margin: float = 0.0
    pll_margin: float = 0.0
    provenance_cache_size: int = 128
    semantic_head_path: str | None = None
    shared_backbone: bool = True
    morphology_policy: str | None = None
    morphology_penalty: float = 0.0
    max_candidates: int = 32
    max_scored_spans: int = 16
    structural_protection: bool = False
    integer_evidence: bool = False
    morphology_strategy: str = "dependency"
    temporal_realization: bool = False
    compound_composition: bool = False
    numeric_context: bool = False
    quantity_realization: bool = False
    lexical_context: bool = False
    optimization_profile: str = "h1"
    temporal_digit_context: bool = False
    compound_quantities: bool = False
    measure_realization: bool = False
    math_realization: bool = False

    @property
    def effective_morphology_policy(self):
        if self.morphology_policy is not None:
            return self.morphology_policy
        return "hard" if self.mode == "hybrid_spacy_pll" else "none"

    def __post_init__(self):
        if self.optimization_profile not in OPTIMIZATION_PROFILES:
            raise ValueError("Unsupported optimization profile")
        if self.optimization_profile != "h1" and not self.is_hybrid:
            raise ValueError("Optimized profiles require a hybrid mode")
        if self.mode not in MODES or self.device not in ("auto", "cpu", "mps", "cuda"):
            raise ValueError("Unsupported runtime mode or device")
        self._validate_passes()
        if self.morphology_strategy not in MORPHOLOGY_STRATEGIES:
            raise ValueError("Unknown morphology strategy")
        if self.morphology_strategy != "dependency" and self.effective_morphology_policy == "none":
            raise ValueError("Morphology strategy override requires morphology filtering")
        if type(self.integer_evidence) is not bool:
            raise ValueError("integer_evidence must be boolean")
        if self.integer_evidence and not self.is_hybrid:
            raise ValueError("Integer evidence requires a hybrid mode")
        if type(self.structural_protection) is not bool:
            raise ValueError("structural_protection must be boolean")
        if self.mode == "deterministic_routed" and self.structural_protection:
            raise ValueError("Protection requires a contextual mode with edit provenance")
        if self.is_hybrid and not self.semantic_head_path:
            raise ValueError("Hybrid modes require a saved semantic head artifact")
        if any(not math.isfinite(v) or v < 0 for v in (self.semantic_margin, self.pll_margin)):
            raise ValueError("Margins must be finite and nonnegative")
        if not self.is_hybrid and self.morphology_policy is not None:
            raise ValueError("Morphology overrides require a hybrid mode")
        validate_policy(self.effective_morphology_policy, self.morphology_penalty,
                        self.max_candidates, self.max_scored_spans)
        if type(self.provenance_cache_size) is not int or not 1 <= self.provenance_cache_size <= 4096:
            raise ValueError("provenance_cache_size must be 1..4096")

    @property
    def is_hybrid(self):
        return self.mode.startswith("hybrid_")

    @property
    def capture_initial_analysis(self):
        """Keep the original hypotheses only when a pass may modify them."""
        return any(getattr(self, name) for name, _, _ in _PASS_REQUIREMENTS)

    def _validate_passes(self):
        for name, modes, message in _PASS_REQUIREMENTS:
            enabled = getattr(self, name)
            if type(enabled) is not bool:
                raise ValueError(f"{name} must be boolean")
            if enabled and self.mode not in modes:
                raise ValueError(message)
