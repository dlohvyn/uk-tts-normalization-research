"""Shared TN class IDs and the versioned scalar and range schemas for TN-I04."""

import re
from collections.abc import Mapping

from ...span_detection.contracts import ReadOnlyAttributes
from .contracts import invalid_handoff
from .semantics.structured import STRUCTURED_FIELDS

_DIGITS = re.compile(r"[0-9]+")
_VALUE = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?")


def _ascii_digits(value: object) -> bool:
    return isinstance(value, str) and _DIGITS.fullmatch(value) is not None


def _cardinal(attrs: Mapping) -> bool:
    return (
        {"value", "notation"} <= attrs.keys() <= {"value", "notation", "grouping_separator"}
        and type(attrs["value"]) is int
        and attrs["notation"] == "arabic"
        and (
            "grouping_separator" not in attrs
            or attrs["grouping_separator"] in (" ", ",", "_", "\xa0", "\u202f")
        )
    )


def _digit(attrs: Mapping) -> bool:
    if not {"digits"} <= attrs.keys() <= {"digits", "groups"} or not _ascii_digits(attrs["digits"]):
        return False
    if "groups" not in attrs:
        return True
    groups = attrs["groups"]
    return (
        isinstance(groups, tuple)
        and len(groups) >= 2
        and all(_ascii_digits(group) for group in groups)
        and "".join(groups) == attrs["digits"]
    )


def _decimal(attrs: Mapping) -> bool:
    required = {"integer_digits", "fraction_digits", "decimal_separator", "scale"}
    return (
        required <= attrs.keys() <= required | {"sign"}
        and _ascii_digits(attrs["integer_digits"])
        and _ascii_digits(attrs["fraction_digits"])
        and attrs["decimal_separator"] in (",", ".")
        and type(attrs["scale"]) is int
        and attrs["scale"] == len(attrs["fraction_digits"])
        and ("sign" not in attrs or attrs["sign"] in ("+", "-"))
    )


def _amount(attrs: Mapping) -> bool:
    number_type = attrs.get("number_type")
    value = attrs.get("value")
    if not isinstance(value, str) or _VALUE.fullmatch(value) is None:
        return False
    if number_type == "CARDINAL":
        return set(attrs) == {"number_type", "value"} and "." not in value
    return (
        number_type == "DECIMAL"
        and set(attrs) == {"number_type", "value", "scale"}
        and "." in value
        and type(attrs["scale"]) is int
        and attrs["scale"] == len(value.partition(".")[2])
    )


def _measure(attrs: Mapping) -> bool:
    unit = attrs.get("unit")
    if not isinstance(unit, str) or not unit.strip():
        return False
    return _amount({key: value for key, value in attrs.items() if key != "unit"})


def _range(class_id: str, attrs: Mapping) -> bool:
    bounds = attrs.get("bounds")
    if (
        attrs.get("kind") != "range"
        or not isinstance(bounds, tuple)
        or len(bounds) != 2
        or not all(isinstance(bound, Mapping) for bound in bounds)
    ):
        return False
    if class_id == "MEASURE":
        return (
            set(attrs) == {"kind", "bounds", "unit"}
            and isinstance(attrs["unit"], str)
            and bool(attrs["unit"].strip())
            and all(_amount(bound) for bound in bounds)
        )
    if set(attrs) != {"kind", "bounds"}:
        return False
    if class_id == "CARDINAL":
        return all(_cardinal(bound) for bound in bounds)
    return all(_cardinal(bound) or _decimal(bound) for bound in bounds) and any(
        _decimal(bound) for bound in bounds
    )


_VALIDATORS = {
    "CARDINAL": _cardinal,
    "DIGIT": _digit,
    "DECIMAL": _decimal,
    "MEASURE": _measure,
}


class ClassRegistry:
    """The TN label space and the attribute schemas implemented in this slice."""

    schema_version = "tn-class-v1"
    supported_classes = frozenset(_VALIDATORS.keys() | STRUCTURED_FIELDS.keys())
    classes = supported_classes

    def validate(
        self, class_id: str, attrs: ReadOnlyAttributes | None, version: str | None
    ) -> None:
        if not isinstance(class_id, str) or (class_id != "NONE" and class_id not in self.classes):
            raise invalid_handoff("Classification published an unknown semantic class.")
        if version is None:
            return
        if version != self.schema_version or attrs is None or class_id not in self.classes:
            raise invalid_handoff("Classification published an unknown attribute schema.")
        if fields := STRUCTURED_FIELDS.get(class_id):
            required = {"digits"} if class_id == "TELEPHONE" else fields.keys()
            valid = required <= attrs.keys() <= fields.keys() and all(
                type(value) is fields[key] for key, value in attrs.items()
            )
        elif class_id != "DIGIT" and "kind" in attrs:
            valid = _range(class_id, attrs)
        else:
            valid = _VALIDATORS[class_id](attrs)
        if not valid:
            raise invalid_handoff(f"Invalid {class_id} attributes for {version}.")


CLASS_REGISTRY = ClassRegistry()
