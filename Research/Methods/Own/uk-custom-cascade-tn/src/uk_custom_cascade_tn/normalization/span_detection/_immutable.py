"""Defensive copies and canonical JSON identity for structural attributes."""

import json
from collections.abc import Mapping
from math import isfinite
from types import MappingProxyType


def empty_mapping():
    return MappingProxyType({})


def freeze(value, *, _active=None):
    if value is None or type(value) in (bool, int, str):
        return value
    if type(value) is float:
        if not isfinite(value):
            raise ValueError("JSON numbers must be finite.")
        return value
    if not isinstance(value, (Mapping, list, tuple)):
        raise TypeError("Attributes and resources require JSON values.")
    active = set() if _active is None else _active
    key = id(value)
    if key in active:
        raise ValueError("Cyclic JSON values are invalid.")
    active.add(key)
    try:
        if isinstance(value, Mapping):
            if any(type(name) is not str for name in value):
                raise ValueError("JSON object keys must be strings.")
            return MappingProxyType(
                {name: freeze(item, _active=active) for name, item in value.items()}
            )
        return tuple(freeze(item, _active=active) for item in value)
    finally:
        active.remove(key)


def freeze_attributes(value):
    if not isinstance(value, Mapping):
        raise TypeError("Attributes must be a JSON object.")
    return freeze(value)


def _thaw(value):
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def canonical_json(value):
    return json.dumps(
        _thaw(value), sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False
    )
