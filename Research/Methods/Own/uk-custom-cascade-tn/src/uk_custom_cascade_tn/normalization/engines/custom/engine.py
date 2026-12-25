"""Internal Custom TN engine for Ukrainian natural_tts."""

from collections.abc import Mapping
from dataclasses import asdict, replace
from hashlib import sha256

from ....core.languages import language_tag
from ...annotation_projection import EXACT_ANNOTATION_PROJECTION
from ...config import NormalizationConfig
from ...contracts import (
    EngineCapabilities,
    NormalizationCompatibilityError,
    NormalizationConfigError,
    NormalizationInput,
    NormalizationResult,
)
from ...protection import EXPLICIT_TN_PROTECTION
from ...span_detection._immutable import _thaw, canonical_json
from . import CUSTOM_ENGINE_ID
from .classification import ClassificationResult
from .config import STAGES, CustomTNConfig, TNComponents
from .context import TNExecutionContext
from .detection import DetectionAdapter, DetectionHandoff
from .pipeline import StageOutcome, TNPipeline, TNRunResult
from .reconstruction import ReconstructionResult, SequentialTextReconstructor
from .selection import SelectionResult
from .selection.interval import IntervalSpanSelector
from .verbalization import VerbalizationResult


class CustomTNEngine:
    """TNEngine-compatible cascade with replaceable internal components."""

    engine_id = CUSTOM_ENGINE_ID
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

    def __init__(self, components: TNComponents | None = None):
        self._pipeline = TNPipeline(TNComponents() if components is None else components)

    def validate_options(self, options: Mapping[str, object]) -> None:
        CustomTNConfig.resolve(options, self._pipeline.components)

    def normalize(
        self, input_data: NormalizationInput, config: NormalizationConfig
    ) -> NormalizationResult:
        if not isinstance(config, NormalizationConfig):
            raise TypeError("config must be a NormalizationConfig.")
        if config.profile not in self.capabilities.profiles:
            raise NormalizationConfigError("Custom TN supports only the natural_tts profile.")
        if config.granularity not in self.capabilities.granularity:
            raise NormalizationConfigError("Custom TN requires sentence or segment granularity.")
        components = self._pipeline.components
        effective = CustomTNConfig.resolve(config.engine_options, components)

        context = TNExecutionContext.from_input(input_data)
        language = language_tag(context.context_language) if context.context_language else None
        if language is None or language in {"und", "mul", "zxx"}:
            language = language_tag(config.default_language)
        if language.split("-")[0] not in self.capabilities.languages:
            raise NormalizationCompatibilityError(
                "UNSUPPORTED_LANGUAGE", "Custom TN requires Ukrainian."
            )
        context = replace(context, context_language=language)
        run = self._pipeline.run(
            context,
            effective,
            engine_id=self.engine_id,
            require_output=config.require_output_annotations,
        )

        methods = {}
        resolved = {"selection": effective.selection, "reconstruction": effective.reconstruction}
        for stage in STAGES:
            component = resolved.get(stage) or getattr(components, stage)
            methods[stage] = {"method": component.method_id, "version": component.version}
            if hasattr(component, "requires_graph"):
                methods[stage]["requires_graph"] = component.requires_graph
        if isinstance(components.detection, DetectionAdapter):
            fingerprint = components.detection.catalog_resources_sha256
            if fingerprint is not None:
                methods["detection"]["catalog_resources_sha256"] = fingerprint
        if isinstance(effective.selection, IntervalSpanSelector):
            methods["selection"]["settings"] = effective.selection.manifest()
        if isinstance(effective.reconstruction, SequentialTextReconstructor):
            methods["reconstruction"]["invalid_replacement_policy"] = (
                effective.reconstruction.invalid_replacement_policy
            )
        manifest = {
            "engine_version": self.capabilities.version,
            "profile": config.profile,
            "default_language": language_tag(config.default_language),
            "granularity": config.granularity,
            "require_output_annotations": config.require_output_annotations,
            "failure_policy": effective.failure_policy,
            "detection_config": asdict(effective.detection),
            "components": methods,
        }
        manifest_id = sha256(canonical_json(manifest).encode("ascii")).hexdigest()
        return _assemble(run, self.engine_id, effective, manifest, manifest_id)


def _assemble(
    run: TNRunResult,
    engine_id: str,
    config: CustomTNConfig,
    manifest: dict,
    manifest_id: str,
) -> NormalizationResult:
    metadata = {
        **asdict(run.context.snapshot),
        "manifest_id": manifest_id,
    }
    if run.context.source is not None:
        metadata["source"] = {
            name: _thaw(run.context.source[name])
            for name in ("document_id", "segment_id", "document_start", "coordinate_system")
        }
    warnings = [warning for stage in run.stages for warning in stage.warnings]
    diagnostics = {"stages": [], "early_exit": run.early_exit}
    verbalization = next(
        (stage.result for stage in run.stages if isinstance(stage.result, VerbalizationResult)),
        None,
    )
    for stage in run.stages:
        method = None
        if stage.status != "not_executed":
            method = manifest["components"][stage.stage]["method"]
        if stage.stage == "reconstruction" and run.early_exit:
            method = "identity"
        record = {
            "stage": stage.stage,
            "method": method,
            "status": stage.status,
            "reason": stage.reason,
            "elapsed_ms": stage.elapsed_ms,
        }
        if isinstance(stage.result, (DetectionHandoff, ClassificationResult)):
            record["count"] = len(stage.result.candidates)
        elif isinstance(stage.result, SelectionResult):
            record["count"] = len(stage.result.selected)
            if stage.result.objective_value is not None:
                record["objective_value"] = str(stage.result.objective_value)
                record["optimality_guaranteed"] = stage.result.optimality_guaranteed
            if config.diagnostics_level != "basic" and stage.result.rejections:
                record["rejections"] = [asdict(item) for item in stage.result.rejections]
            if stage.result.unresolved_ranges:
                record["unresolved_ranges"] = _thaw(stage.result.unresolved_ranges)
        elif isinstance(stage.result, VerbalizationResult):
            record["count"] = len(stage.result.spans)
        elif isinstance(stage.result, ReconstructionResult):
            record["applied_count"] = len(stage.result.applied_replacements)
            record["skipped_count"] = len(stage.result.skipped_replacements)
        trace = _trace(stage, verbalization) if config.diagnostics_level == "trace" else None
        if trace is not None:
            record["result"] = trace
        if config.diagnostics_level != "basic" and stage.warnings:
            record["warnings"] = [asdict(warning) for warning in stage.warnings]
        diagnostics["stages"].append(record)
    if config.diagnostics_level != "basic":
        diagnostics["manifest"] = _thaw(manifest)
    if run.output is None:
        failed = next(stage for stage in reversed(run.stages) if stage.elapsed_ms is not None)
        metadata.update(failed_stage=failed.stage, termination_reason=failed.reason)
        output = NormalizationResult(run.context.text, None, engine_id, "failed")
    else:
        output = run.output
    return replace(
        output,
        status=run.status,
        diagnostics=diagnostics,
        metadata=metadata,
        warnings=list(dict.fromkeys([*warnings, *output.warnings])),
    )


def _trace(
    outcome: StageOutcome, verbalization: VerbalizationResult | None
) -> list[dict] | dict | None:
    result = outcome.result
    if isinstance(result, DetectionHandoff):
        return [
            {"candidate_id": c.candidate_id, "start": c.start, "end": c.end}
            for c in result.candidates
        ]
    if isinstance(result, ClassificationResult):
        return [
            {
                "candidate_id": candidate.candidate_id,
                "start": candidate.start,
                "end": candidate.end,
                "status": candidate.status,
                "reason": candidate.reason,
                "class_coverage": _thaw(candidate.class_coverage),
                "hypotheses": [
                    {
                        "ref": asdict(item.ref),
                        "class_id": item.hypothesis.class_id,
                        "score": asdict(item.hypothesis.score),
                        "attributes": _thaw(item.hypothesis.attributes),
                        "schema_version": item.hypothesis.schema_version,
                        "rule_ids": list(item.hypothesis.rule_ids),
                        "structural_refs": [asdict(ref) for ref in item.hypothesis.structural_refs],
                    }
                    for item in candidate.hypotheses
                ],
            }
            for candidate in result.candidates
        ]
    if isinstance(result, SelectionResult):
        return [
            {
                "ref": asdict(span.ref),
                "start": span.start,
                "end": span.end,
                "class_id": span.hypothesis.class_id,
                "weight": str(span.weight.value) if span.weight is not None else None,
                "weight_terms": (
                    {key: str(value) for key, value in asdict(span.weight).items()}
                    if span.weight is not None
                    else None
                ),
                "adapted_score": str(span.adapted_score)
                if span.adapted_score is not None
                else None,
            }
            for span in result.selected
        ]
    if isinstance(result, VerbalizationResult):
        return [asdict(span) for span in result.spans]
    if isinstance(result, ReconstructionResult):
        mapping = _thaw(result.offset_mapping)
        ranges = {
            tuple(segment["source_range"]): segment["output_range"]
            for segment in mapping["segments"]
            if segment["mode"] == "range"
        }
        ranges.update(
            {item.source_range: list(item.output_range) for item in result.applied_replacements}
        )
        return {
            "offset_mapping": mapping,
            "applied_replacements": [_thaw(asdict(item)) for item in result.applied_replacements],
            "skipped_replacements": [_thaw(asdict(item)) for item in result.skipped_replacements],
            "replacements": [
                {
                    "ref": asdict(span.ref),
                    "source_range": [span.start, span.end],
                    "output_range": ranges.get((span.start, span.end)),
                    "recovery": span.recovery,
                }
                for span in (verbalization.spans if verbalization is not None else ())
            ],
        }
    return None
