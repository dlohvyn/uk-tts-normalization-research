"""Adapter to the independent Ukrainian Standard Core rule-based method."""

from collections.abc import Mapping
from dataclasses import asdict
from threading import Lock

from ..normalization.annotation_projection import EXACT_ANNOTATION_PROJECTION
from ..normalization.config import NormalizationConfig
from ..normalization.contracts import (
    EngineCapabilities,
    EngineFailure,
    NormalizationConfigError,
    NormalizationInput,
    NormalizationResult,
    ProcessingWarning,
)
from ..normalization.protection import EXPLICIT_TN_PROTECTION, explicit_protection
from ..normalization.validation import exact_output_layers, identity_mapping


class RuleBasedAdapter:
    engine_id = "rule_based"
    capabilities = EngineCapabilities(
        version="0.6.0",
        languages=frozenset({"uk"}),
        granularity=frozenset({"sentence", "segment"}),
        profiles=frozenset({"natural_tts"}),
        input_features=frozenset({"annotations", "language_spans", "protected_ranges"}),
        output_features=frozenset({"offset_mapping", "remapped_annotations", "spans"}),
        operations=frozenset({EXPLICIT_TN_PROTECTION, EXACT_ANNOTATION_PROJECTION}),
        deterministic=True,
    )

    def __init__(self, *, source_revision: str | None = None):
        self._core = None
        self._settings = None
        self._lock = Lock()
        self._source_revision = source_revision

    @staticmethod
    def validate_options(options: Mapping[str, object]) -> None:
        if set(options) - {"locale", "punctuation_policy", "latin_names"}:
            raise NormalizationConfigError("Unsupported Rule-Based TN Core option.")
        if options.get("locale", "uk-UA") not in ("uk-UA", "en-GB", "en-US"):
            raise NormalizationConfigError("Invalid Rule-Based TN input locale.")
        if options.get("punctuation_policy", "preserve_terminal") not in (
            "preserve_terminal",
            "legacy",
        ):
            raise NormalizationConfigError("Invalid Rule-Based TN punctuation policy.")
        if options.get("latin_names", "en-GB") not in ("en-GB", "en-US"):
            raise NormalizationConfigError("Invalid Rule-Based TN Latin letter policy.")

    def _execute(self, text: str, settings: dict):
        with self._lock:
            if self._core is None or settings != self._settings:
                try:
                    from rule_based import core_normalizer
                except ImportError as exc:
                    raise EngineFailure(
                        "RULE_BASED_UNAVAILABLE",
                        "Install or expose the independent UK-Rule-Based-TN package.",
                    ) from exc
                self._core = core_normalizer(**settings)
                self._settings = settings
            return self._core.normalize(text)

    def normalize(
        self, input_data: NormalizationInput, config: NormalizationConfig
    ) -> NormalizationResult:
        self.validate_options(config.engine_options)
        source = input_data.text
        protected = explicit_protection(source, input_data.annotations, input_data.protected_ranges)
        # Run once on intact context. Never normalize fragments of protected entities.
        settings = {
            "locale": "uk-UA",
            "punctuation_policy": "preserve_terminal",
            "latin_names": "en-GB",
            **config.engine_options,
        }
        result = self._execute(source, settings)
        mapping = identity_mapping(source)
        segments = mapping["segments"] = []
        pieces, native, spans, warnings = [], [], [], []
        cursor = out = 0

        def append(start: int, end: int, text: str) -> None:
            nonlocal out
            if start == end:
                return
            if not text:
                raise EngineFailure(
                    "INVALID_CORE_TRACE",
                    "Core emitted an unsupported deletion in the exact-mapping profile.",
                )
            pieces.append(text)
            segments.append(
                {
                    "mode": "linear" if text == source[start:end] else "range",
                    "source_range": [start, end],
                    "output_range": [out, out + len(text)],
                }
            )
            out += len(text)

        for trace in result.trace:
            a, b = trace.start, trace.end
            if not (cursor <= a < b <= len(source) and source[a:b] == trace.original):
                raise EngineFailure("INVALID_CORE_TRACE", "Invalid Core source coordinates.")
            if not isinstance(trace.replacement, str):
                raise EngineFailure("INVALID_CORE_TRACE", "Core replacement is not text.")
            native.extend((source[cursor:a], trace.replacement))
            append(cursor, a, source[cursor:a])
            span = asdict(trace)
            if any(left < b and a < right for left, right in protected):
                span.update(
                    status="protected", replacement=trace.original, reason="explicit_tn_protection"
                )
            elif trace.status == "unresolved":
                warnings.append(
                    ProcessingWarning("TN_UNRESOLVED", trace.reason or "Unresolved", (a, b))
                )
            span["output_start"] = out
            append(a, b, span["replacement"])
            span["output_end"] = out
            spans.append(span)
            cursor = b
        append(cursor, len(source), source[cursor:])
        output = "".join(pieces)
        native.append(source[cursor:])
        if "".join(native) != result.text:
            raise EngineFailure("INVALID_CORE_TRACE", "Core edits do not reconstruct the output.")
        annotations, languages, projection_warnings = exact_output_layers(
            input_data, output, mapping, config.require_output_annotations
        )
        return NormalizationResult(
            source,
            output,
            self.engine_id,
            "partial" if warnings else "success",
            spans=spans,
            offset_mapping=mapping,
            annotations=annotations,
            language_spans=languages,
            warnings=warnings + projection_warnings,
            metadata={
                "version": self.capabilities.version,
                "source_revision": self._source_revision,
                **settings,
            },
        )
