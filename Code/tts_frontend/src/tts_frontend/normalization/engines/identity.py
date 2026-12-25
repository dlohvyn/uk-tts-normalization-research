"""Explicit identity baseline."""

from collections.abc import Mapping

from ..config import NormalizationConfig
from ..contracts import (
    EngineCapabilities,
    NormalizationConfigError,
    NormalizationInput,
    NormalizationResult,
)
from ..validation import identity_mapping


class IdentityEngine:
    engine_id = "identity"
    capabilities = EngineCapabilities(
        version="1",
        languages=frozenset({"*"}),
        granularity=frozenset({"sentence", "segment", "document"}),
        mixed_language="validated",
        profiles=frozenset({"*"}),
        input_features=frozenset(
            {
                "language_spans",
                "protected_ranges",
                "annotations",
                "tokens",
                "extra_context",
            }
        ),
        output_features=frozenset({"offset_mapping", "remapped_annotations"}),
        deterministic=True,
    )

    @staticmethod
    def validate_options(options: Mapping[str, object]) -> None:
        if options:
            raise NormalizationConfigError("The identity engine takes no engine options.")

    def normalize(
        self, input_data: NormalizationInput, config: NormalizationConfig
    ) -> NormalizationResult:
        self.validate_options(config.engine_options)
        return NormalizationResult(
            input_data.text,
            input_data.text,
            self.engine_id,
            "success",
            language_spans=input_data.language_spans,
            annotations=input_data.annotations,
            offset_mapping=identity_mapping(input_data.text),
        )
