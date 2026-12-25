"""Execute the fixed cascade over one immutable TN snapshot."""

from collections.abc import Callable
from dataclasses import dataclass, field
from time import perf_counter
from typing import Literal, Never

from ...contracts import (
    EngineFailure,
    NormalizationCompatibilityError,
    NormalizationConfigError,
    NormalizationResult,
    ProcessingWarning,
)
from ...span_detection.atomic import BoundaryBuilder
from .classification import ClassificationResult, validate_classification
from .config import STAGES, CustomTNConfig, Stage, TNComponents
from .context import TNExecutionContext
from .contracts import ComponentResult, RunStatus, invalid_handoff
from .detection import DetectionHandoff, detection_input, validate_handoff
from .reconstruction import (
    InvalidReplacementPolicy,
    ReconstructionInput,
    ReconstructionResult,
    SequentialTextReconstructor,
    identity_reconstruction,
    project_result,
)
from .selection import SelectionInput, SelectionResult, validate_selection
from .verbalization import VerbalizationInput, VerbalizationResult, validate_verbalization


@dataclass(frozen=True, slots=True)
class StageOutcome:
    stage: Stage
    status: RunStatus | Literal["not_executed"]
    reason: str | None = None
    elapsed_ms: float | None = None
    result: ComponentResult | DetectionHandoff | None = None
    warnings: tuple[ProcessingWarning, ...] = ()


@dataclass(frozen=True, slots=True)
class TNRunResult:
    context: TNExecutionContext
    status: RunStatus
    stages: tuple[StageOutcome, ...]
    output: NormalizationResult | None
    early_exit: str | None = None


class _StopPipeline(Exception):
    pass


@dataclass(slots=True)
class _Run:
    context: TNExecutionContext
    allow_partial: bool
    outcomes: list[StageOutcome] = field(default_factory=list)
    partial: bool = False
    early_exit: str | None = None

    def execute[R: ComponentResult | DetectionHandoff, P](
        self,
        stage: Stage,
        call: Callable[[], R],
        validate: Callable[[R], P],
    ) -> tuple[R, P]:
        started = perf_counter()
        warnings = ()
        try:
            result = call()
            status, reason = self._header(result)
            warnings = self._warnings(result)
            projection = validate(result)
        except NormalizationConfigError:
            raise
        except (EngineFailure, NormalizationCompatibilityError) as error:
            self._failed(stage, started, error.code, str(error), warnings)
        except Exception as error:  # noqa: BLE001 - injected component boundary
            self._failed(
                stage,
                started,
                "TN_STAGE_ERROR",
                f"{stage} raised {type(error).__name__}.",
                warnings,
            )

        if status == "failed" or (status == "partial" and not self.allow_partial):
            code = "TN_STAGE_FAILED" if status == "failed" else "TN_PARTIAL_REJECTED"
            self.outcomes.append(
                StageOutcome(
                    stage,
                    status,
                    reason,
                    (perf_counter() - started) * 1000,
                    warnings=(*warnings, ProcessingWarning(code, f"{stage}: {reason}")),
                )
            )
            raise _StopPipeline
        self.partial |= status == "partial"
        self.outcomes.append(
            StageOutcome(stage, status, reason, (perf_counter() - started) * 1000, result, warnings)
        )
        return result, projection

    def _header(self, result: ComponentResult | DetectionHandoff) -> tuple[RunStatus, str | None]:
        if isinstance(result, DetectionHandoff):
            if not isinstance(result.termination_reasons, tuple):
                raise invalid_handoff("Invalid Detection termination reasons.")
            return result.status.value.lower(), ", ".join(
                r.value for r in result.termination_reasons
            )
        if not isinstance(result, ComponentResult):
            raise invalid_handoff("Expected a typed component result.")
        self.context.snapshot.require(result.snapshot)
        if (
            result.status not in ("success", "partial", "failed")
            or (
                result.reason is not None
                and (not isinstance(result.reason, str) or not result.reason.strip())
            )
            or (result.status != "success" and result.reason is None)
        ):
            raise invalid_handoff("Component reported an invalid status or termination reason.")
        return result.status, result.reason

    def _warnings(
        self, result: ComponentResult | DetectionHandoff
    ) -> tuple[ProcessingWarning, ...]:
        if isinstance(result, DetectionHandoff):
            return ()
        if isinstance(result.warnings, tuple) and all(
            _valid_warning(warning, len(self.context.text)) for warning in result.warnings
        ):
            return result.warnings
        return (ProcessingWarning("INVALID_TN_DIAGNOSTIC", "Dropped invalid component warnings."),)

    def _failed(
        self,
        stage: Stage,
        started: float,
        code: str,
        message: str,
        warnings: tuple[ProcessingWarning, ...],
    ) -> Never:
        self.outcomes.append(
            StageOutcome(
                stage,
                "failed",
                code,
                (perf_counter() - started) * 1000,
                warnings=(*warnings, ProcessingWarning(code, message)),
            )
        )
        raise _StopPipeline from None

    def finish(self, output: NormalizationResult | None) -> TNRunResult:
        completed = {item.stage: item for item in self.outcomes}
        reason = self.early_exit or "upstream_failure"
        stages = tuple(
            completed.get(stage) or StageOutcome(stage, "not_executed", reason) for stage in STAGES
        )
        status = "failed" if output is None else "partial" if self.partial else "success"
        return TNRunResult(self.context, status, stages, output, self.early_exit)


class TNPipeline:
    def __init__(self, components: TNComponents):
        self.components = components

    def run(
        self,
        context: TNExecutionContext,
        config: CustomTNConfig,
        *,
        engine_id: str,
        require_output: bool = False,
    ) -> TNRunResult:
        run = _Run(context, config.failure_policy == "best_effort")
        try:
            output = self._cascade(run, config, engine_id, require_output)
        except _StopPipeline:
            output = None
        return run.finish(output)

    def _cascade(
        self, run: _Run, config: CustomTNConfig, engine_id: str, require_output: bool
    ) -> NormalizationResult:
        context = run.context
        if not context.text:
            return self._identity(run, "empty_input", engine_id, require_output)

        request = detection_input(context)
        boundaries = BoundaryBuilder().build(request, config.detection)
        detected, _ = run.execute(
            "detection",
            lambda: self.components.detection.detect_bound(context, request, config.detection),
            lambda result: validate_handoff(result, context, boundaries),
        )
        if not detected.candidates:
            return self._identity(run, "no_candidates", engine_id, require_output)

        classifier = self.components.classification
        classification_input = detected.classification_input(
            context.snapshot,
            requires_graph=classifier.requires_graph,
            allow_partial=run.allow_partial,
        )
        classified, _ = run.execute(
            "classification",
            lambda: classifier.classify(classification_input),
            lambda result: _validate(
                result, ClassificationResult, validate_classification, classification_input
            ),
        )
        selector = config.selection
        selection_input = SelectionInput(
            context,
            classified,
            detected.boundaries,
            run.partial,
            detected.graph if selector.requires_graph else None,
        )
        selected, _ = run.execute(
            "selection",
            lambda: selector.select(selection_input),
            lambda result: _validate(result, SelectionResult, validate_selection, selection_input),
        )
        if not selected.selected:
            return self._identity(run, "no_selection", engine_id, require_output)

        verbalizer = self.components.verbalization
        verbalization_input = VerbalizationInput(
            context,
            selected,
            detected.boundaries,
            run.partial,
            detected.graph if verbalizer.requires_graph else None,
        )
        verbalization, _ = run.execute(
            "verbalization",
            lambda: verbalizer.verbalize(verbalization_input),
            lambda result: _validate(
                result, VerbalizationResult, validate_verbalization, verbalization_input
            ),
        )
        reconstruction_input = ReconstructionInput(
            context, selected, verbalization, detected.boundaries, run.partial, require_output
        )
        reconstructor = config.reconstruction
        return self._reconstruct(
            run,
            lambda: reconstructor.reconstruct(reconstruction_input),
            engine_id,
            require_output,
            request=reconstruction_input,
            invalid_policy=(
                reconstructor.invalid_replacement_policy
                if isinstance(reconstructor, SequentialTextReconstructor)
                else "fail_fast"
            ),
        )

    def _identity(
        self,
        run: _Run,
        reason: str,
        engine_id: str,
        require_output: bool,
    ) -> NormalizationResult:
        run.early_exit = reason
        return self._reconstruct(
            run, lambda: identity_reconstruction(run.context), engine_id, require_output
        )

    def _reconstruct(
        self,
        run: _Run,
        call: Callable[[], ReconstructionResult],
        engine_id: str,
        require_output: bool,
        *,
        request: ReconstructionInput | None = None,
        invalid_policy: InvalidReplacementPolicy = "fail_fast",
    ) -> NormalizationResult:
        def validate(result: ReconstructionResult) -> NormalizationResult | None:
            _expect(result, ReconstructionResult)
            if result.status == "failed":
                return None
            return project_result(
                result,
                run.context,
                engine_id=engine_id,
                require_output=require_output,
                request=request,
                invalid_policy=invalid_policy,
            )

        _, output = run.execute("reconstruction", call, validate)
        assert output is not None
        return output


def _expect(result, kind) -> None:
    if not isinstance(result, kind):
        raise invalid_handoff(f"Expected {kind.__name__} from the component.")


def _validate(result, kind, validate, request) -> None:
    _expect(result, kind)
    if result.status != "failed":
        validate(result, request)


def _valid_warning(warning: object, size: int) -> bool:
    if (
        not isinstance(warning, ProcessingWarning)
        or not isinstance(warning.code, str)
        or not isinstance(warning.message, str)
    ):
        return False
    interval = warning.input_range
    if interval is None:
        return True
    if not isinstance(interval, tuple) or len(interval) != 2:
        return False
    start, end = interval
    return type(start) is int and type(end) is int and 0 <= start <= end <= size
