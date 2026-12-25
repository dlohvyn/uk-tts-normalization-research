"""Runtime-only duration evidence policy, unchanged from LM-12."""
import re

HOUR = r"годин(?:а|и|у|і|ою|ах|ами)?"
MINUTE = r"хвилин(?:а|и|у|і|ою|ах|ами)?"
SECOND = r"секунд(?:а|и|у|і|ою|ах|ами)?"
PAIR_GAP = r"(?:\s+(?:і|й|та|потім)\s+|\s*,\s*(?:потім\s+)?)"
DECLARATION = re.compile(r"\b(?:формат\w*|запис\w*|подано|наведен\w*|означа\w*|"
                         r"зафіксован\w*|вимірян\w*|чита\w*|перед двокрапкою|"
                         r"перше число|використано)\b", re.I)
DURATION_CUE = re.compile(r"\b(?:тривал\w*|трива(?:в|є|ють|ти|тиме|тимуть|ємо|єш|єте)|хронометраж\w*|таймер\w*|"
                          r"час\s+(?:відтворення|монтажу|очікування|роботи|в дорозі))\b", re.I)
MISSING = re.compile(r"\b(?:без\s+(?:одиниць|пояснення)|одиниц\w*\s+не\s+вказано)\b", re.I)
NEGATION = re.compile(r"\b(?:не|або|чи)\b", re.I)


def unit_pair(text, first, second):
    # Ordered direct pair or explicit two-field positional definition.
    direct = rf"\b{first}\b{PAIR_GAP}\b{second}\b"
    ordered = (rf"\b{first}\b\s+перед\s+двокрапкою\s*,?\s*(?:а\s+)?\b{second}\b"
               rf"\s+після(?:\s+неї)?")
    fields = (rf"\bперше число\s+(?:означає|є)\s+\b{first}\b\s*,\s*"
              rf"друге\s*(?:—|–|-)?\s*(?:означає|є)?\s*\b{second}\b")
    return any(re.search(p, text, re.I) for p in (direct, ordered, fields))


def evidence_decision(record, permitted, *, defer_duration=False):
    """Return (forced label or None, reason). None delegates to encoder.

    Restrict to single numeric expression and a single sentence clause
    around the span. Do not infer unit order from domain/topic alone.
    """
    if record["shape"] != "colon" or not re.fullmatch(r"[0-9]+:[0-9]{2}", record["surface"]):
        return None, "out_of_scope"
    a, b = record["start"], record["end"]
    text = record["text"]
    if text[a:b] != record["surface"]:
        raise ValueError("Source/span mismatch")
    left = re.split(r"[.!?;\n]", text[:a])[-1]
    right = re.split(r"[.!?;\n]", text[b:])[0]
    context = left + " " + right
    if re.search(r"[0-9]", context):
        return None, "multiple_expressions"
    if MISSING.search(context):
        return "KEEP", "explicit_missing_units"
    if DECLARATION.search(context) and not NEGATION.search(context):
        matches = []
        for mode, first, second in (("HM", HOUR, MINUTE), ("MS", MINUTE, SECOND)):
            if unit_pair(context, first, second):
                matches.append("DURATION/" + mode)
        if len(matches) > 1:
            return "KEEP", "conflicting_unit_pairs"
        if matches:
            if matches[0] not in permitted:
                return "KEEP", "explicit_mode_unavailable"
            return matches[0], "explicit_ordered_units"
    if defer_duration and DURATION_CUE.search(context):
        return "KEEP", "duration_without_verified_mode"
    return None, "no_verified_unit_pair"
