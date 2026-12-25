"""Standalone entry point for text normalization."""

from collections.abc import Iterable
from dataclasses import replace
from time import perf_counter

from ..core.languages import language_tag
from .annotation_projection import EXACT_ANNOTATION_PROJECTION
from .config import NormalizationConfig
from .contracts import (
    EngineCapabilities,
    EngineFailure,
    NormalizationCompatibilityError,
    NormalizationConfigError,
    NormalizationInput,
    NormalizationResult,
    ProcessingWarning,
)
from .registry import EngineRegistry, default_registry
from .validation import identity_mapping, required_annotations, validate_input, validate_result

_NEUTRAL = {"und", "zxx", "mul"}


class TextNormalizationTool:
    """Select and validate an engine without running any other frontend stage."""

    def __init__(self, registry: EngineRegistry | None = None):
        self.registry = registry if registry is not None else default_registry()

    def normalize(
        self,
        input_data: NormalizationInput | str,
        config: NormalizationConfig | None = None,
    ) -> NormalizationResult:
        data = NormalizationInput(input_data) if isinstance(input_data, str) else input_data
        validate_input(data)
        config = NormalizationConfig() if config is None else config
        if not isinstance(config, NormalizationConfig):
            raise TypeError("config must be a NormalizationConfig.")
        engine = self.registry.resolve(config.engine)
        capabilities = engine.capabilities
        validate_options = getattr(engine, "validate_options", None)
        if validate_options is not None:
            validate_options(config.engine_options)
        context = language_tag(data.context_language) if data.context_language else None
        from_default = context is None or context in _NEUTRAL
        context = language_tag(config.default_language) if from_default else context
        metadata = {
            "engine_version": capabilities.version,
            "profile": config.profile,
            "context_language": context,
            "context_source": "default" if from_default else "input",
            "engine_invoked": False,
        }
        if not data.text:
            return self._passthrough(data, engine.engine_id, metadata, status="success")

        warnings = []
        skip = _compatibility(data, context, from_default, config, capabilities, warnings)
        if skip:
            return self._passthrough(data, engine.engine_id, metadata, warnings)

        started = perf_counter()
        metadata["engine_invoked"] = True
        try:
            result = engine.normalize(replace(data, context_language=context), config)
            result = validate_result(
                result,
                data,
                engine.engine_id,
                config.require_output_annotations,
                exact_annotations=EXACT_ANNOTATION_PROJECTION in capabilities.operations,
            )
        except NormalizationConfigError:
            raise
        except EngineFailure as error:
            result = NormalizationResult(
                data.text,
                None,
                engine.engine_id,
                "failed",
                warnings=[ProcessingWarning(error.code, str(error))],
                metadata=error.metadata,
            )
        except Exception as error:  # noqa: BLE001 - plugin boundary must report runtime failures
            result = NormalizationResult(
                data.text,
                None,
                engine.engine_id,
                "failed",
                warnings=[
                    ProcessingWarning("ENGINE_FAILED", f"Engine raised {type(error).__name__}.")
                ],
            )
        details = {
            **(result.metadata or {}),
            **metadata,
            "elapsed_seconds": perf_counter() - started,
        }
        warnings.extend(result.warnings)
        if (
            result.status == "failed"
            and config.unsupported_required_annotation_policy == "passthrough"
            and any(warning.code == "OUTPUT_ANNOTATIONS_LOST" for warning in result.warnings)
        ):
            warnings.append(
                ProcessingWarning(
                    "ANNOTATIONS_PASSTHROUGH",
                    "Input preserved because output annotations were lost.",
                )
            )
            return self._passthrough(data, engine.engine_id, details, warnings)
        if result.status == "failed" and config.on_engine_error == "passthrough":
            warnings.append(
                ProcessingWarning(
                    "ENGINE_ERROR_PASSTHROUGH", "Input preserved after engine failure."
                )
            )
            return self._passthrough(data, engine.engine_id, details, warnings)
        return replace(result, warnings=warnings, metadata=details)

    def normalize_batch(
        self,
        inputs: Iterable[NormalizationInput | str],
        config: NormalizationConfig | None = None,
    ) -> list[NormalizationResult]:
        """Normalize inputs in order, reusing this tool's engine registry."""
        return [self.normalize(data, config) for data in inputs]

    @staticmethod
    def _passthrough(
        data: NormalizationInput,
        engine_id: str,
        metadata: dict,
        warnings: list[ProcessingWarning] | None = None,
        *,
        status: str = "skipped",
    ) -> NormalizationResult:
        return NormalizationResult(
            data.text,
            data.text,
            engine_id,
            status,
            warnings=warnings or [],
            annotations=data.annotations,
            language_spans=data.language_spans,
            offset_mapping=identity_mapping(data.text),
            metadata=metadata,
        )


def _compatibility(
    data: NormalizationInput,
    context: str,
    from_default: bool,
    config: NormalizationConfig,
    capabilities: EngineCapabilities,
    warnings: list[ProcessingWarning],
) -> bool:
    def decide(code: str, reason: str, policy: str) -> bool:
        if policy == "strict":
            raise NormalizationCompatibilityError(code, reason)
        warnings.append(ProcessingWarning(code, reason))
        return policy == "passthrough"

    if config.granularity not in capabilities.granularity:
        return decide(
            "UNSUPPORTED_GRANULARITY",
            "Engine does not support the requested input unit.",
            config.on_engine_error,
        )

    languages = {language_tag(span["detected_language"]) for span in data.language_spans or []}
    languages.update(
        language_tag(item["language"])
        for item in data.annotations or []
        if item.get("kind") == "language" and item.get("language") is not None
    )
    languages -= _NEUTRAL
    supported = capabilities.languages

    def supports(code: str) -> bool:
        return "*" in supported or code in supported or code.split("-")[0] in supported

    foreign = {code for code in languages if not supports(code)}
    mixed = (
        len({code.split("-")[0] for code in languages | ({context} if not from_default else set())})
        > 1
    )
    if not supports(context) or foreign or (mixed and capabilities.mixed_language != "validated"):
        message = (
            f"Engine does not validate the language combination {sorted(languages | {context})}."
        )
        if (
            supports(context)
            and mixed
            and config.allow_unvalidated_mixed
            and capabilities.mixed_language == "limited"
        ):
            warnings.append(ProcessingWarning("UNVALIDATED_MIXED_LANGUAGE", message))
        else:
            return decide("UNSUPPORTED_LANGUAGE", message, config.unsupported_language_policy)

    required = data.annotations if config.require_output_annotations else required_annotations(data)
    requires_annotations = bool(required) or (
        config.require_output_annotations and bool(data.language_spans)
    )
    if requires_annotations and (
        "annotations" not in capabilities.input_features
        or "remapped_annotations" not in capabilities.output_features
    ):
        message = "Engine cannot honor and return required annotations."
        ids = ", ".join(str(item["id"]) for item in required or [] if "id" in item)
        if ids:
            message += f" Annotations: {ids}."
        return decide(
            "REQUIRED_ANNOTATIONS_UNSUPPORTED",
            message,
            config.unsupported_required_annotation_policy,
        )

    for name, value in (
        ("language_spans", data.language_spans),
        ("protected_ranges", data.protected_ranges),
        ("annotations", data.annotations),
        ("tokens", data.tokens),
        ("extra_context", data.left_context or data.right_context),
    ):
        if value and name not in capabilities.input_features:
            decide(
                "ADVISORY_INPUT_IGNORED",
                f"Engine does not consume {name}.",
                config.unsupported_advisory_annotation_policy,
            )

    if "*" not in capabilities.profiles and config.profile not in capabilities.profiles:
        decide(
            "UNVALIDATED_PROFILE",
            f"Profile {config.profile!r} is unvalidated for this engine.",
            "warn" if config.allow_unvalidated_profile else "strict",
        )

    if (
        capabilities.length_unit == "code_points"
        and capabilities.max_input_length is not None
        and len(data.text) > capabilities.max_input_length
    ):
        return decide(
            "INPUT_TOO_LONG",
            "Input exceeds the engine's code point limit.",
            config.on_engine_error,
        )
    return False
