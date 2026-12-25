"""Standalone stress tool with validated engine execution."""

from dataclasses import replace

from ..core.annotations import ProcessingWarning
from .config import StressConfigError, StressMarkingConfig
from .contracts import (
    ACUTE,
    StressEngineFailure,
    StressMarkingInput,
    StressMarkingResult,
    StressStatus,
)
from .policy import eligible_words, primary_language
from .registry import StressEngineRegistry, default_stress_registry
from .validation import validate_input, validate_result


class StressMarkingTool:
    def __init__(self, registry: StressEngineRegistry | None = None):
        self.registry = registry if registry is not None else default_stress_registry()

    def mark(
        self,
        input_data: StressMarkingInput | str,
        config: StressMarkingConfig | None = None,
    ) -> StressMarkingResult:
        data = StressMarkingInput(input_data) if isinstance(input_data, str) else input_data
        validate_input(data)
        config = StressMarkingConfig() if config is None else config
        if not isinstance(config, StressMarkingConfig):
            raise TypeError("config must be a StressMarkingConfig.")
        engine = self.registry.resolve(config.engine)
        caps = engine.capabilities
        if caps.stress_symbol != ACUTE:
            raise StressConfigError("The stress adapter must produce U+0301 output.")

        context = primary_language(data.context_language or config.default_language)
        text = data.text
        warnings = []
        fields = {
            "engine_version": caps.version,
            "context_language": context,
            "context_source": "default" if data.context_language is None else "input",
            "engine_invoked": False,
        }

        def unchanged(status: StressStatus, code: str, message: str) -> StressMarkingResult:
            return validate_result(
                data,
                config,
                engine.engine_id,
                StressMarkingResult(
                    text,
                    text,
                    engine.engine_id,
                    status,
                    warnings=[*warnings, ProcessingWarning(code, message)],
                    metadata=fields,
                ),
            )

        if not text:
            return validate_result(
                data,
                config,
                engine.engine_id,
                StressMarkingResult(
                    text,
                    text,
                    engine.engine_id,
                    "skipped",
                    metadata=fields,
                ),
            )
        if caps.max_input_length is not None and len(text) > caps.max_input_length:
            return unchanged(
                "failed", "INPUT_TOO_LONG", "Input exceeds the engine's code point limit."
            )
        if "*" not in caps.languages:
            has_uk = "uk" in caps.languages and any(eligible_words(data, config))
            if context not in caps.languages and not has_uk:
                status = "failed" if config.unsupported_language_policy == "strict" else "skipped"
                return unchanged(
                    status, "UNSUPPORTED_LANGUAGE", f"No stress route for {context!r}."
                )
            if data.language_spans is None:
                if config.missing_language_annotations_policy == "strict" and not has_uk:
                    return unchanged(
                        "skipped",
                        "CURRENT_LANGUAGE_HINT_REQUIRED",
                        "Strict mode requires current Ukrainian word or span hints.",
                    )
                if config.missing_language_annotations_policy == "conservative":
                    warnings.append(
                        ProcessingWarning(
                            "LANGUAGE_UNVERIFIED",
                            "No current language spans. Stress marking uses Ukrainian context and protected-word rules.",
                        )
                    )
        if (data.left_context or data.right_context) and not caps.uses_context:
            warnings.append(
                ProcessingWarning(
                    "CONTEXT_IGNORED", "The selected engine does not use adjacent context."
                )
            )

        fields["engine_invoked"] = True
        try:
            candidate = engine.mark(data, config)
        except StressEngineFailure as error:
            return unchanged("failed", error.code, str(error))
        except Exception as error:  # noqa: BLE001 - isolate runtime failures at the plugin boundary
            return unchanged(
                "failed", "ENGINE_FAILED", f"Stress engine raised {type(error).__name__}."
            )
        try:
            result = validate_result(data, config, engine.engine_id, candidate)
        except (ValueError, TypeError) as error:
            return unchanged("failed", "INVALID_ENGINE_OUTPUT", str(error))
        return replace(
            result,
            warnings=[*warnings, *result.warnings],
            metadata={**(result.metadata or {}), **fields},
        )
