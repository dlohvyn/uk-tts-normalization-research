"""Deterministic Ukrainian classification of caller-supplied candidate intervals."""

import re
from unicodedata import category

from ....contracts import EngineFailure, ProcessingWarning
from ....span_detection._immutable import canonical_json
from ....span_detection.catalog_rules.resources import register_language_resources
from ....span_detection.registry import ResourceRegistry
from ..class_registry import CLASS_REGISTRY
from ..contracts import PublishedHypothesis, StructuralRef
from ..semantics import HORIZONTAL_SPACE, Reading
from ..semantics.numeric import (
    digit_reading,
    integer_parts,
    measure_readings,
    measurement_parts,
    number_readings,
    unit_id,
)
from ..semantics.structured import STRUCTURED_FIELDS, structured_reading
from ..semantics.temporal import date_notation
from .contracts import (
    NUMERIC_RULE_SCORE_SCALE,
    CandidateInput,
    CandidateResult,
    CandidateStatus,
    ClassificationInput,
    ClassificationResult,
    Score,
    SemanticHypothesis,
    validate_classification,
)
from .evidence import ATOMIC_CONTAINERS, structural_refs

# Every pattern matches an existing candidate or an immediately adjacent cue.
_CODE_CUE = re.compile(
    rf"\b(?:код(?:{HORIZONTAL_SPACE}+(?:підтвердження|доступу|перевірки))?|pin(?:-код)?|"
    rf"натисніть(?:{HORIZONTAL_SPACE}+(?:клавішу|кнопку|цифру))?|цифру|продиктуйте(?:{HORIZONTAL_SPACE}+цифри)?)"
    rf"{HORIZONTAL_SPACE}*[:—–-]?{HORIZONTAL_SPACE}*$",
    re.IGNORECASE,
)
_DATE_CUE = re.compile(
    rf"\b(?:дата|зустріч|заплановано|відбудеться)(?:{HORIZONTAL_SPACE}+на)?{HORIZONTAL_SPACE}*[:—–-]?{HORIZONTAL_SPACE}*$",
    re.IGNORECASE,
)
_VALUE_CUE = re.compile(
    rf"\b(?:коефіцієнт|параметр|значення|кількість|число)(?:{HORIZONTAL_SPACE}+становить)?"
    rf"{HORIZONTAL_SPACE}*[:=—–-]?{HORIZONTAL_SPACE}*$",
    re.IGNORECASE,
)
_DATE_LIKE = re.compile(r"(\d{1,2})\.(\d{1,2})")
_OTHER_NUMERIC = re.compile(r"\d+(?:(?:[:/]\d+)+|(?:\.\d+){2,}|-(?:й|ий|го|му))")
_NONE = re.compile(r"[\s.,!?;:…]+")

_GUARD_REASONS = {"UNSUPPORTED_STRUCTURE", "AMBIGUOUS_DOT_PAIR", "UNSUPPORTED_DATE"}


class RuleBasedSpanClassifier:
    """Classify supported Ukrainian numeric, structured and literal candidates."""

    method_id = "uk_numeric_rules"
    version = "3"
    requires_graph = False
    supported_classes = CLASS_REGISTRY.supported_classes

    def __init__(self) -> None:
        resources = ResourceRegistry()
        register_language_resources("uk", resources)
        self._outside_units = frozenset(
            (
                *resources.get("uk.quantity_currencies"),
                *resources.get("uk.duration_units"),
                *resources.get("uk.quantity_units"),
            )
        )

    def classify(self, request: ClassificationInput) -> ClassificationResult:
        request.validate()
        results = []
        warnings = []
        for candidate in request.candidates:
            try:
                results.append(self._classify_candidate(request, candidate))
            except EngineFailure as error:
                results.append(self._result(candidate, "error", reason=error.code))
                warnings.append(
                    ProcessingWarning(error.code, str(error), (candidate.start, candidate.end))
                )

        results = self._preserve_unhandled_structures(request, results)
        completed = sum(item.status in ("classified", "abstained") for item in results)
        if completed == len(results):
            result = ClassificationResult(
                snapshot=request.context.snapshot, status="success", candidates=tuple(results)
            )
        else:
            result = ClassificationResult(
                snapshot=request.context.snapshot,
                status="partial" if completed else "failed",
                reason="INCOMPLETE_CLASSIFICATION" if completed else "NO_CONSUMABLE_CLASSIFICATION",
                warnings=tuple(warnings),
                candidates=tuple(results),
            )
        validate_classification(result, request)
        return result

    def _preserve_unhandled_structures(
        self, request: ClassificationInput, rows: list[CandidateResult]
    ) -> list[CandidateResult]:
        covered = [
            row
            for row in rows
            if any(item.hypothesis.class_id in STRUCTURED_FIELDS for item in row.hypotheses)
        ]
        guards = [
            row
            for row in rows
            if row.reason in _GUARD_REASONS
            and not any(parent.start <= row.start and row.end <= parent.end for parent in covered)
        ]
        if not guards:
            return rows
        # A recognized but unreadable container must not be rewritten as disconnected fragments.
        return [
            self._result(candidate, "abstained", reason="OVERLAPS_UNSUPPORTED_STRUCTURE")
            if any(item.hypothesis.class_id != "NONE" for item in row.hypotheses)
            and any(row.start < guard.end and guard.start < row.end for guard in guards)
            else row
            for candidate, row in zip(request.candidates, rows, strict=True)
        ]

    def _classify_candidate(
        self, request: ClassificationInput, candidate: CandidateInput
    ) -> CandidateResult:
        if not request.context.supports_ukrainian_span(candidate.start, candidate.end):
            return self._result(candidate, "unsupported", reason="UNSUPPORTED_LANGUAGE")
        surface = request.context.text[candidate.start : candidate.end]
        # Context cues use the current snapshot and cannot cross a line break in the pattern.
        prefix = request.context.text[max(0, candidate.start - 100) : candidate.start]
        suffix = request.context.text[candidate.end : candidate.end + 100]
        numeric_cue = bool(_VALUE_CUE.search(prefix))
        code_cue = bool(_CODE_CUE.search(prefix))
        structured = structured_reading(surface, prefix, suffix)
        if structured is not None:
            readings, reason = [structured], ""
        else:
            readings, reason = self._readings(
                surface, prefix, suffix, numeric_cue, code_cue, candidate
            )
        if not readings:
            return self._result(
                candidate,
                "unsupported"
                if reason.startswith("UNSUPPORTED") and reason != "UNSUPPORTED_STRUCTURE"
                else "abstained",
                reason=reason,
            )

        hypotheses = []
        for class_id, attrs in readings:
            refs = structural_refs(request, candidate, class_id, attrs, len(readings) == 1)
            votes = self._votes(class_id, attrs, numeric_cue, code_cue, refs)
            if (
                class_id == "MEASURE"
                and len(readings) > 1
                and attrs.get("number_type") == "DECIMAL"
            ):
                votes["uk.comma_is_decimal_separator"] = 1
            hypotheses.append(
                SemanticHypothesis(
                    class_id,
                    Score("heuristic", sum(votes.values()), NUMERIC_RULE_SCORE_SCALE),
                    attrs or None,
                    refs,
                    CLASS_REGISTRY.schema_version if attrs else None,
                    tuple(votes),
                )
            )
        hypotheses.sort(key=lambda h: (-h.score.value, h.class_id, canonical_json(h.attributes)))
        return self._result(
            candidate, "classified", request.publish_hypotheses(candidate.candidate_id, hypotheses)
        )

    def _readings(
        self,
        surface: str,
        prefix: str,
        suffix: str,
        numeric_cue: bool,
        code_cue: bool,
        candidate: CandidateInput,
    ) -> tuple[list[Reading], str]:
        if _NONE.fullmatch(surface):
            return [("NONE", {})], ""

        digits = digit_reading(surface) if code_cue or surface.isdecimal() else None
        if digits and (
            code_cue
            or (not numeric_cue and len(digits["digits"]) > 1 and digits["digits"][0] == "0")
        ):
            return [("DIGIT", digits)], ""

        date = _DATE_LIKE.fullmatch(surface)
        if date is not None and 1 <= int(date[1]) <= 31 and 1 <= int(date[2]) <= 12:
            if _DATE_CUE.search(prefix):
                return [], "UNSUPPORTED_DATE"
            if len(date[2]) == 2 and not numeric_cue:
                return [], "AMBIGUOUS_DOT_PAIR"

        readings = number_readings(surface)
        if readings:
            return readings, ""
        unsigned = surface[1:] if surface.startswith(("+", "-", "−")) else surface
        if integer_parts(unsigned) is not None:
            return [], "UNSUPPORTED_INTEGER_MAGNITUDE"

        measurement = measurement_parts(surface)
        if measurement is not None:
            number, unit = measurement
            canonical_unit = unit_id(unit)
            if canonical_unit is not None:
                readings = measure_readings(number, canonical_unit)
                if readings:
                    return readings, ""
                return [], "UNSUPPORTED_MEASURE_AMOUNT"
            if unit.casefold() in self._outside_units or (
                len(unit) == 1 and category(unit) == "Sc"
            ):
                return [], "UNSUPPORTED_UNIT_OR_CURRENCY"
        if surface and category(surface[0]) == "Sc" and number_readings(surface[1:].lstrip()):
            return [], "UNSUPPORTED_CURRENCY"

        if (
            surface.endswith(".")
            and (base := structured_reading(surface[:-1], prefix, "." + suffix))
            and base[0] == "DURATION"
        ):
            return [], "OUTER_PERIOD"
        if (
            date_notation(surface)
            or _OTHER_NUMERIC.fullmatch(surface)
            or (
                candidate.evidence is not None
                and any(
                    item.is_candidate and item.attributes.get("form") in ATOMIC_CONTAINERS
                    for item in candidate.evidence.hypotheses
                )
            )
        ):
            return [], "UNSUPPORTED_STRUCTURE"
        return [], "INSUFFICIENT_EVIDENCE"

    @staticmethod
    def _votes(
        class_id: str,
        attrs: dict,
        numeric_cue: bool,
        code_cue: bool,
        refs: tuple[StructuralRef, ...],
    ) -> dict[str, int]:
        votes = {f"common.{class_id.lower()}_surface": 2}
        if attrs.get("grouping_separator") == ",":
            votes["uk.comma_is_decimal_separator"] = -1
        if class_id == "DIGIT" and code_cue:
            votes["uk.spoken_digit_context"] = 3
        if class_id in ("CARDINAL", "DECIMAL") and numeric_cue:
            votes["uk.numeric_value_context"] = 2
        if refs:
            votes["common.structural_corroboration"] = 1
        return votes

    def _result(
        self,
        candidate: CandidateInput,
        status: CandidateStatus,
        hypotheses: tuple[PublishedHypothesis[SemanticHypothesis], ...] = (),
        *,
        reason: str | None = None,
    ) -> CandidateResult:
        returned = {item.hypothesis.class_id for item in hypotheses}
        coverage = {
            class_id: "returned"
            if class_id in returned
            else (
                "not_evaluated"
                if class_id in self.supported_classes or class_id == "NONE"
                else "unsupported"
            )
            for class_id in sorted(CLASS_REGISTRY.classes | {"NONE"})
        }
        return CandidateResult(
            candidate.candidate_id,
            candidate.start,
            candidate.end,
            status,
            hypotheses,
            coverage,
            reason,
        )
