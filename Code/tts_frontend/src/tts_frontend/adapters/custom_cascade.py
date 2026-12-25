"""Bridge the experimental UK-Custom-Cascade-TN package to the frontend."""

from collections.abc import Mapping
from dataclasses import fields
from threading import Lock

from ..core.annotations import ProcessingWarning
from ..normalization.annotation_projection import EXACT_ANNOTATION_PROJECTION
from ..normalization.config import NormalizationConfig
from ..normalization.contracts import (
    EngineCapabilities,
    EngineFailure,
    NormalizationConfigError,
    NormalizationInput,
    NormalizationResult,
)
from ..normalization.protection import EXPLICIT_TN_PROTECTION

CODE_REVISION = "ba5997361a7df3d1cd811cd37aad2ca9e62da978"


def _fields(value):
    return {field.name: getattr(value, field.name) for field in fields(value)}


class CustomCascadeAdapter:
    """Expose the prototype's native stages, warnings, and coordinate mapping."""

    engine_id = "custom_cascade"
    capabilities = EngineCapabilities(
        version="dev-rules-v1",
        languages=frozenset({"uk"}),
        granularity=frozenset({"sentence", "segment"}),
        profiles=frozenset({"natural_tts"}),
        input_features=frozenset(
            {"annotations", "language_spans", "protected_ranges", "tokens", "extra_context"}
        ),
        output_features=frozenset({"offset_mapping", "remapped_annotations"}),
        operations=frozenset({EXPLICIT_TN_PROTECTION, EXACT_ANNOTATION_PROJECTION}),
        deterministic=True,
    )

    def __init__(self, *, source_revision: str | None = None):
        self._engine = None
        self._lock = Lock()
        self._source_revision = source_revision

    def _load(self):
        if self._engine is None:
            try:
                from uk_custom_cascade_tn import CustomTNEngine
            except ImportError as error:
                raise EngineFailure(
                    "CASCADE_UNAVAILABLE", "Install the independent UK-Custom-Cascade-TN package."
                ) from error
            self._engine = CustomTNEngine()
        return self._engine

    def validate_options(self, options: Mapping[str, object]) -> None:
        # Loading errors are reported by normalize at the frontend engine boundary.
        with self._lock:
            try:
                engine = self._load()
            except EngineFailure:
                return
            from uk_custom_cascade_tn.normalization.contracts import (
                NormalizationConfigError as NativeConfigError,
            )

            try:
                engine.validate_options(options)
            except NativeConfigError as error:
                raise NormalizationConfigError(str(error)) from error

    def normalize(
        self, input_data: NormalizationInput, config: NormalizationConfig
    ) -> NormalizationResult:
        with self._lock:
            engine = self._load()
            from uk_custom_cascade_tn import NormalizationConfig as NativeConfig
            from uk_custom_cascade_tn import NormalizationInput as NativeInput
            from uk_custom_cascade_tn.core.annotations import SourceReference
            from uk_custom_cascade_tn.normalization.contracts import (
                EngineFailure as NativeEngineFailure,
            )
            from uk_custom_cascade_tn.normalization.contracts import (
                NormalizationConfigError as NativeConfigError,
            )

            values = _fields(input_data)
            if input_data.source is not None:
                values["source"] = SourceReference(**_fields(input_data.source))
            try:
                result = engine.normalize(NativeInput(**values), NativeConfig(**_fields(config)))
            except NativeConfigError as error:
                raise NormalizationConfigError(str(error)) from error
            except NativeEngineFailure as error:
                raise EngineFailure(error.code, str(error), error.metadata) from error

        values = _fields(result)
        values["warnings"] = [ProcessingWarning(**_fields(warning)) for warning in result.warnings]
        values["metadata"] = {
            **(result.metadata or {}),
            "experimental": True,
            "source_revision": self._source_revision,
        }
        return NormalizationResult(**values)
