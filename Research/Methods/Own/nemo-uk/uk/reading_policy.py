"""Approved RP-01/04/05 profile subset; no context or full Core compliance."""
from dataclasses import dataclass
from enum import Enum


class ReadingProfile(str, Enum):
    LEGACY = "legacy"
    STRICT = "strict"
    SIMPLIFY = "simplify"
    EXPAND = "expand"


@dataclass(frozen=True)
class ReadingRule:
    mode: str
    requires_simplification: bool = False
    quarantined: bool = False
    requires_expansion: bool = False


MONEY_UNITS = ReadingRule("MONETARY_UNITS")
MONEY_FRACTIONAL = ReadingRule("FRACTIONAL")
MONEY_SIMPLIFIED = ReadingRule("MONETARY_UNITS", requires_simplification=True)
MEASURE_SEPARATOR = ReadingRule("SEPARATOR_BASED", quarantined=True)
SCALE_EXPANSION = ReadingRule("CARDINAL", requires_expansion=True)


def resolve_profile(profile):
    return ReadingProfile(profile)


def permits(profile, rule):
    profile = resolve_profile(profile)
    if profile is ReadingProfile.LEGACY:
        return True
    if rule.quarantined:
        return False
    if rule.requires_expansion and profile is not ReadingProfile.EXPAND:
        return False
    return not rule.requires_simplification or profile is ReadingProfile.SIMPLIFY


def describe_profile(profile):
    profile = resolve_profile(profile)
    return {
        "profile": profile.value,
        "preserve_precision": profile is not ReadingProfile.LEGACY,
        "preserve_structure": profile is not ReadingProfile.LEGACY,
        "allow_exact_simplification": profile is ReadingProfile.SIMPLIFY,
        "allow_exact_scale_expansion": profile is ReadingProfile.EXPAND,
        "allow_quarantined_compound_separator": profile is ReadingProfile.LEGACY,
        "scope": "Partial Core: MONEY/MEASURE policy, FRACTION structure, numeric and quantity scales/ranges",
    }
