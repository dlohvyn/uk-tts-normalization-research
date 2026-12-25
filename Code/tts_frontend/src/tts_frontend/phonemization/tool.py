"""Standalone phonemization with capability checks and explicit fallbacks."""

from dataclasses import asdict, replace

import regex

from ..core.annotations import ProcessingWarning, SourceReference
from .config import PhonemizationConfig, PhonemizationConfigError
from .contracts import (
    ACUTE,
    G2PEngineError,
    PhonemizationInput,
    PhonemizationResult,
    PhoneticUnit,
)
from .registry import G2PEngineRegistry, default_g2p_registry
from .routing import Chunk, language_route, plan, spoken_language
from .validation import LETTER, VOWELS, WORD, validate_input, validate_result


def _stress(text: str, annotations: list[dict], require: bool) -> bool:
    inline = {i - 1 for i, character in enumerate(text) if character == ACUTE}
    if any(point < 0 or not VOWELS.fullmatch(text[point]) for point in inline):
        raise G2PEngineError("INVALID_STRESS_MARK", "U+0301 must immediately follow a vowel.")
    structured = {item["vowel_offset"] for item in annotations}
    matched = set()
    for word in WORD.finditer(text):
        local_inline = {point for point in inline if word.start() <= point < word.end()}
        local_structured = {point for point in structured if word.start() <= point < word.end()}
        matched.update(local_structured)
        if len(local_inline | local_structured) > 1:
            raise G2PEngineError("STRESS_CONFLICT", "A word has conflicting stress positions.")
        if require and len(VOWELS.findall(word[0])) > 1 and not (local_inline | local_structured):
            raise G2PEngineError(
                "REQUIRED_STRESS_MISSING", "A stress candidate has no explicit mark."
            )
    if matched != structured:
        raise G2PEngineError("INVALID_STRESS_MARK", "A stress annotation is outside a word.")
    return bool(inline or structured)


def _raw(chunk: Chunk, text: str, engine_id: str | None = None) -> PhoneticUnit:
    return PhoneticUnit(
        chunk.start,
        chunk.end,
        text[chunk.start : chunk.end],
        "RAW_TEXT",
        chunk.language,
        engine_id=engine_id,
    )


class PhonemizationTool:
    def __init__(self, registry: G2PEngineRegistry | None = None) -> None:
        self.registry = registry if registry is not None else default_g2p_registry()

    def phonemize(
        self,
        text: str,
        *,
        language: str | None = None,
        engine: str | None = None,
        config: PhonemizationConfig | None = None,
    ) -> PhonemizationResult:
        config = config if config is not None else PhonemizationConfig()
        if engine is not None:
            config = replace(config, engine=engine)
        return self.process(PhonemizationInput(text, context_language=language), config)

    def process(
        self, input_data: PhonemizationInput, config: PhonemizationConfig | None = None
    ) -> PhonemizationResult:
        config = config if config is not None else PhonemizationConfig()
        if not isinstance(config, PhonemizationConfig):
            raise TypeError("Expected a PhonemizationConfig.")
        configured = {config.engine}
        configured.update(config.language_engines.values())
        configured.update(config.alternate_engines.values())
        unknown = configured - {"auto", *self.registry.list_engines()}
        if unknown:
            raise PhonemizationConfigError(f"Unknown G2P engine(s): {', '.join(sorted(unknown))}.")
        data, warnings, failed = validate_input(
            input_data, config.stale_annotations_policy == "strict"
        )
        text = data.text
        attempted = []
        metadata = {
            "source": asdict(data.source) if data.source else None,
            "config": asdict(config),
            "input_metadata": data.metadata,
            "coordinate_system": "phonemization_input",
        }

        def finish(status, units, engine_id):
            return PhonemizationResult(
                text,
                units,
                engine_id,
                status,
                warnings,
                diagnostics={"attempts": attempted},
                metadata=metadata,
                annotations=data.annotations,
            )

        if failed:
            return finish("failed", [], config.engine)
        if config.enabled and config.engine == "identity":
            identity = self.registry.resolve("identity")
            result = identity.phonemize(data, config)
            validate_result(data, identity, result)
            return finish("skipped", result.units, identity.engine_id)
        if not config.enabled:
            units = (
                [
                    _raw(
                        Chunk(0, len(text), spoken_language(data.context_language)),
                        text,
                        "identity",
                    )
                ]
                if text
                else []
            )
            return finish("skipped", units, "identity")
        chunks, events, route_warnings, route_failed = plan(data, config)
        warnings.extend(route_warnings)
        if route_failed:
            return finish("failed", [], config.engine)
        partial = any(w.code == "REQUIRED_ANNOTATION_UNAPPLIED" for w in route_warnings)
        units = []
        bypass_ranges = []
        for chunk in chunks:
            units.extend(events.get(chunk.start, []))
            value = text[chunk.start : chunk.end]
            if chunk.language is None:
                units.extend(
                    PhoneticUnit(
                        chunk.start + match.start(),
                        chunk.start + match.end(),
                        match[0],
                        "PUNCTUATION",
                    )
                    for match in regex.finditer(r"\X", value)
                    if regex.match(r"\p{P}", match[0])
                )
                continue

            chosen = (
                config.engine
                if config.engine != "auto"
                else language_route(config.language_engines, chunk.language)
            )
            if chosen == "identity" and (chunk.annotation or {}).get("kind") != "pronunciation":
                bounds = (chunk.start, chunk.end)
                bypass_ranges.append(bounds)
                units.append(_raw(chunk, text, "identity"))
                attempted.append(
                    {
                        "engine_id": "identity",
                        "language": chunk.language,
                        "range": bounds,
                        "outcome": "skipped",
                    }
                )
                continue
            alternatives = [chosen] if chosen is not None else []
            if chosen is None:
                warnings.append(
                    ProcessingWarning(
                        "NO_ENGINE_ROUTE",
                        f"No configured engine for {chunk.language!r}.",
                        (chunk.start, chunk.end),
                    )
                )
            if config.unsupported_language_policy == "alternate_engine":
                alternate = language_route(config.alternate_engines, chunk.language)
                if alternate and alternate != chosen:
                    alternatives.append(alternate)
            result = None
            for index, engine_id in enumerate(alternatives):
                try:
                    candidate = self._run(data, config, chunk, engine_id)
                except G2PEngineError as error:
                    code = error.code
                    warning = ProcessingWarning(code, str(error), (chunk.start, chunk.end))
                    warnings.append(warning)
                    attempted.append(
                        {
                            "engine_id": engine_id,
                            "language": chunk.language,
                            "range": warning.input_range,
                            "outcome": code,
                        }
                    )
                else:
                    attempted.append(
                        {
                            "engine_id": engine_id,
                            "language": chunk.language,
                            "range": (chunk.start, chunk.end),
                            "outcome": candidate.status,
                            "metadata": candidate.metadata,
                            "diagnostics": candidate.diagnostics,
                        }
                    )
                    if result is not None and candidate.status == "partial":
                        break
                    result = candidate
                    if candidate.status == "partial" and index + 1 < len(alternatives):
                        warnings.append(
                            ProcessingWarning(
                                "INCOMPLETE_ENGINE_OUTPUT",
                                f"{engine_id}: {candidate.warnings[-1].message}",
                                (chunk.start, chunk.end),
                            )
                        )
                        continue
                    if engine_id != chosen:
                        warnings.append(
                            ProcessingWarning(
                                "ALTERNATE_ENGINE_USED",
                                f"Used {engine_id} after an unsuccessful or incomplete {chosen} result.",
                                (chunk.start, chunk.end),
                            )
                        )
                    break
            if result is None:
                if config.unsupported_language_policy == "strict" and chunk.problem != "NO_PROCESS":
                    return finish("failed", [], chosen or config.engine)
                partial = True
                if config.unsupported_language_policy == "backend_native":
                    warnings.append(
                        ProcessingWarning(
                            "BACKEND_NATIVE_RECOMMENDED",
                            "A downstream backend may handle this text.",
                            (chunk.start, chunk.end),
                        )
                    )
                units.append(_raw(chunk, text))
            else:
                partial |= result.status == "partial"
                if config.unsupported_language_policy == "backend_native":
                    warnings.extend(
                        ProcessingWarning(
                            "BACKEND_NATIVE_RECOMMENDED",
                            "A downstream backend may handle this text.",
                            (unit.source_start + chunk.start, unit.source_end + chunk.start),
                        )
                        for unit in result.units
                        if unit.unit_type == "RAW_TEXT" and unit.value.strip()
                    )
                warnings.extend(
                    replace(
                        warning,
                        input_range=(
                            (
                                warning.input_range[0] + chunk.start,
                                warning.input_range[1] + chunk.start,
                            )
                            if warning.input_range
                            else (chunk.start, chunk.end)
                        ),
                    )
                    for warning in result.warnings
                )
                units.extend(
                    replace(
                        unit,
                        source_start=unit.source_start + chunk.start,
                        source_end=unit.source_end + chunk.start,
                    )
                    for unit in result.units
                )
        units.extend(events.get(len(text), []))
        actual = {unit.engine_id for unit in units if unit.engine_id}
        engine_id = "multi_engine" if len(actual) > 1 else next(iter(actual), config.engine)
        if bypass_ranges and not partial and actual == {"identity"}:
            return finish("skipped", units, "identity")
        if bypass_ranges:
            warnings.extend(
                ProcessingWarning(
                    "IDENTITY_ROUTE", "This language route deliberately retains text.", bounds
                )
                for bounds in bypass_ranges
            )
            partial = True
        return finish("partial" if partial else "success", units, engine_id)

    def _run(self, data, config, chunk, engine_id):
        if chunk.problem is not None:
            raise G2PEngineError(chunk.problem, "This source range requires text passthrough.")
        if engine_id not in self.registry.list_engines():
            raise G2PEngineError("NO_LANGUAGE_ROUTE", "No engine is configured for this language.")
        try:
            engine = self.registry.resolve(engine_id)
        except PhonemizationConfigError:
            raise
        except Exception as error:
            raise G2PEngineError("ENGINE_FAILURE", f"{engine_id}: {error}") from error
        cap = engine.capabilities
        text = data.text[chunk.start : chunk.end]
        language = chunk.language
        if cap.supported_languages is not None and (
            language not in cap.supported_languages
            and language.split("-")[0] not in cap.supported_languages
        ):
            raise G2PEngineError(
                "UNSUPPORTED_LANGUAGE", f"{engine_id} does not support {language}."
            )
        if cap.max_input_length is not None and len(text) > cap.max_input_length:
            raise G2PEngineError(
                "INPUT_TOO_LONG", f"Chunk exceeds the {engine_id} code-point limit."
            )
        if cap.output_alphabet is None:
            raise G2PEngineError("BYPASS_ROUTE", "This route explicitly bypasses phonemization.")

        stress = [
            {
                **item,
                "vowel_offset": item["vowel_offset"] - chunk.start,
                "start": item["start"] - chunk.start,
                "end": item["end"] - chunk.start,
                "coordinate_system": "phonemization_input",
                **(
                    {"mark_offset": item["mark_offset"] - chunk.start}
                    if item.get("mark_offset") is not None
                    else {}
                ),
                **({"snapshot_text": text} if "snapshot_text" in item else {}),
            }
            for item in data.stress_annotations or []
            if chunk.start <= item["vowel_offset"] < chunk.end
        ]
        if any(item["start"] < 0 or item["end"] > len(text) for item in stress):
            raise G2PEngineError(
                "STRESS_RANGE_UNSUPPORTED", "A stress annotation crosses a chunk boundary."
            )
        has_stress = _stress(text, stress, config.stress_policy == "require")
        if (
            has_stress
            and config.stress_policy != "engine_native"
            and not cap.supports_explicit_stress
        ):
            raise G2PEngineError(
                "EXPLICIT_STRESS_UNSUPPORTED", f"{engine_id} cannot honor input stress."
            )
        if chunk.annotation is not None:
            return self._override(chunk, engine, text, has_stress, config)
        request = PhonemizationInput(
            text,
            context_language=language,
            stress_annotations=stress if data.stress_annotations is not None else None,
            source=SourceReference(
                document_id=data.source.document_id if data.source else None,
                segment_id=data.source.segment_id if data.source else None,
                document_start=chunk.start + (data.source.document_start if data.source else 0),
                coordinate_system="phonemization_input",
                snapshot_text=text,
            ),
            left_context=data.left_context if cap.supports_context and chunk.start == 0 else None,
            right_context=data.right_context
            if cap.supports_context and chunk.end == len(data.text)
            else None,
            metadata=data.metadata,
        )
        try:
            if not engine.available(language, config):
                raise G2PEngineError(
                    "ENGINE_OR_VOICE_UNAVAILABLE",
                    f"{engine_id} has no available runtime for {language}.",
                )
            result = engine.phonemize(request, config)
        except G2PEngineError:
            raise
        except Exception as error:
            raise G2PEngineError("ENGINE_FAILURE", f"{engine_id}: {error}") from error
        try:
            validate_result(request, engine, result)
        except (TypeError, ValueError) as error:
            raise G2PEngineError("INVALID_ENGINE_OUTPUT", str(error)) from error
        if result.status in {"failed", "skipped"}:
            detail = result.warnings[-1].message if result.warnings else result.status
            raise G2PEngineError("ENGINE_FAILURE", f"{engine_id}: {detail}")
        if result.status == "partial" and config.unsupported_language_policy == "strict":
            raise G2PEngineError("INCOMPLETE_ENGINE_OUTPUT", result.warnings[-1].message)
        if has_stress and config.stress_policy == "engine_native":
            result = replace(
                result,
                warnings=[
                    *result.warnings,
                    ProcessingWarning(
                        "EXPLICIT_STRESS_IGNORED", "Native mode lets the engine determine stress."
                    ),
                ],
            )
        return result

    def _override(self, chunk, engine, text, has_stress, config):
        item = chunk.annotation
        cap = engine.capabilities
        alphabet, value = item.get("alphabet"), item.get("value")
        profile = item.get("profile", cap.transcription_profile)
        if (
            alphabet != cap.output_alphabet
            or profile != cap.transcription_profile
            or not isinstance(value, str)
            or not LETTER.search(value)
            or (
                cap.override_pattern is not None
                and not regex.fullmatch(cap.override_pattern, value)
            )
        ):
            raise G2PEngineError(
                "OVERRIDE_UNSUPPORTED", "Pronunciation annotation has an incompatible format."
            )
        if has_stress and config.stress_policy != "engine_native":
            raise G2PEngineError(
                "OVERRIDE_STRESS_UNVERIFIABLE",
                "Cannot verify the override against the input stress.",
            )
        metadata = {"profile": profile, "profile_engine": engine.engine_id, "engine_invoked": False}
        warnings = (
            [
                ProcessingWarning(
                    "EXPLICIT_STRESS_IGNORED", "The override supplies its own pronunciation."
                )
            ]
            if has_stress
            else []
        )
        unit = PhoneticUnit(
            0,
            len(text),
            value,
            "PHONEMES",
            chunk.language,
            alphabet,
            "pronunciation_override",
            metadata=metadata,
        )
        return PhonemizationResult(
            text, [unit], "pronunciation_override", "success", warnings, metadata=metadata
        )
