"""Source-local selection of clock times, positional durations and digit readings.

Only complete primary spans and existing grammar hypotheses are considered.
An explicit grouping request may add a reading from the digit-sequence grammar.
"""
from dataclasses import replace
import re
from pynini.lib import rewrite

from nemo_text_processing.text_normalization.uk.candidates import Candidate
from nemo_text_processing.text_normalization.uk.contextual_selection import (
    Decision, RuleSelector, SelectionContext, _interpretation,
)
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import Alternative
from nemo_text_processing.text_normalization.uk.reconstruction import Choice
from nemo_text_processing.text_normalization.uk.taggers.digit_sequence import (
    GroupingDirection, GroupingStrategy, read_digit_sequence,
)
from .evidence import HOUR, MINUTE, SECOND
from .protection import intersects

_NUMBER = re.compile(r"[0-9]+(?::[0-9]{2}){0,2}(?:[ \u00a0\u202f][0-9]+)*")
_COLON = re.compile(r"[0-9]{1,12}:[0-9]{2}(?::[0-9]{2})?")
_DIGITS = re.compile(r"[0-9]{1,32}(?:[ \u00a0\u202f][0-9]{1,32})*")
_SENTENCE = re.compile(r"[.!?;\n]")
_SEPARATOR = re.compile(r",\s+|\s+(?:і|й|та|а|але|проте)\s+", re.I)
_COPY = re.compile(
    r"\b(?:дослівно|без\s+змін|залиш\w*\s+(?:як\s+є|без\s+змін)|"
    r"не\s+(?:чита\w*|прочита\w*|розшифров\w*))\b", re.I
)
_NEGATION = re.compile(r"\b(?:не|або|чи)\b", re.I)
_DURATION = re.compile(
    r"\b(?:триваліст\w*|трива(?:в|є|ють|ти|тиме|тимуть|ємо|єш|єте)|"
    r"хронометраж\w*|таймер\w*|"
    r"час\s+(?:відтворення|монтажу|очікування|роботи|в\s+дорозі|на\s+відповідь))\b", re.I
)
_CLOCK = re.compile(
    r"\b(?:годинник(?:а|у|ом|и|ах)?|час(?:у|ом)?\s+доби|точн(?:ий|ого|им)\s+час|"
    r"(?:за|київським|всесвітнім|місцевим)\s+(?:\w+\s+)?часом|"
    r"час\s+(?:початку|виходу|посадки|відправлення|прибуття|"
    r"на\s+(?:табло|дисплеї|екрані))|мітка\s+часу|зараз)\b", re.I
)
_CLOCK_LABEL = re.compile(r"(?<![\w-])(?:час|час\s+доби)\s*[:=—–]\s*[«“\"]?\s*$", re.I)
_AT_TIME = re.compile(r"(?<![\w-])(?:о|об)\s+[«“\"]?\s*$", re.I)
_DIGIT_CUE = re.compile(
    r"\b(?:по\s+цифрах|по\s+одній\s+цифрі|поцифров\w*|"
    r"(?:ряд|послідовніст\w*)\s+цифр|цифр(?:а|у|и)\s+(?:в\s+послідовності|послідовності)|"
    r"кожн\w*\s+цифр\w*|окрем\w*\s+цифр\w*|"
    r"(?:назв\w*|повтор\w*|прочита\w*|промов\w*|зображено|стоїть|написав)\s+"
    r"(?:усі\s+|останню\s+)?цифр\w*)\b", re.I
)
_DIGIT_LABEL = re.compile(r"(?<![\w-])(?:цифр(?:а|у|и)|(?:ряд|послідовність)\s+цифр)"
                          r"(?:\s+для\s+повторення)?\s*[:=—–]?\s*[«“\"]?\s*$", re.I)
_SEQUENCE_LABEL = re.compile(r"(?<![\w-])(?:рядок|ряд|запис|послідовність)\s*[:=—–]?\s*[«“\"]?\s*$", re.I)
_COUNT_LABEL = re.compile(r"(?<![\w-])(?:ціле\s+)?число\s*[:=—–]?\s*[«“\"]?\s*$", re.I)
_FIXED = re.compile(r"\b(?:групами|групи|груп)\s+по\s+(одній|одну|дві|два|двох|три|трьох)\s+цифр\w*", re.I)
_CUSTOM = re.compile(r"\bгруп(?:и|ами)\s+з\s+однієї\s*,\s*двох\s+і\s+трьох\s+цифр\b", re.I)
_RIGHT = re.compile(r"\b(?:від\s+правого\s+краю|з\s+правого\s+краю|справа)\b", re.I)
_LEFT = re.compile(r"\b(?:від\s+лівого\s+краю|з\s+лівого\s+краю|зліва)\b", re.I)
_PRESERVE = re.compile(r"\bза\s+(?:поданими|вказаними)\s+групами\b", re.I)


def local_context(text, start, end):
    """Bound evidence by sentence and neighboring numeric expressions."""
    left = _SENTENCE.split(text[max(0, start - 160):start])[-1]
    right = _SENTENCE.split(text[end:end + 160])[0]
    previous = list(_NUMBER.finditer(left))
    if previous:
        gap = left[previous[-1].end():]
        separator = _SEPARATOR.search(gap)
        left = gap[separator.end():] if separator else ""
    following = _NUMBER.search(right)
    if following:
        gap = right[:following.start()]
        separator = _SEPARATOR.search(gap)
        right = gap[:separator.start()] if separator else ""
    return left, right


def _units_present(context, units):
    # Full words and explicit compact format labels are both supported.
    words = r"\s*(?:,\s*(?:і\s+)?|\s+(?:і|й|та)\s+|:\s*)"
    long = words.join(r"\b" + unit + r"\b" for unit in units)
    abbreviations = {HOUR: "год", MINUTE: "хв", SECOND: "с"}
    short = r"\s*:\s*".join(r"\b" + abbreviations[u] + r"\b" for u in units)
    return bool(re.search(long, context, re.I) or re.search(short, context, re.I))


def temporal_label(raw, left, right):
    """Return a supported interpretation only when the source specifies it."""
    if not _COLON.fullmatch(raw):
        return None
    context = left + " " + right
    if _COPY.search(context) or _NEGATION.search(context):
        return None
    duration = bool(_DURATION.search(context))
    clock = bool(_CLOCK.search(context) or _CLOCK_LABEL.search(left) or _AT_TIME.search(left))
    fields = raw.split(":")
    if duration:
        modes = (("HMS", (HOUR, MINUTE, SECOND)),) if len(fields) == 3 else (
            ("HM", (HOUR, MINUTE)), ("MS", (MINUTE, SECOND)),
        )
        matches = [mode for mode, units in modes if _units_present(context, units)]
        if len(matches) == 1 and not clock:
            return "DURATION/" + matches[0]
        if len(fields) == 3 and not matches and not clock:
            return "DURATION/HMS"
        return None
    if clock and int(fields[0]) <= 23 and all(int(f) <= 59 for f in fields[1:]):
        return "TIME"
    return None


def digit_label(raw, left, right):
    if not _DIGITS.fullmatch(raw):
        return None
    context = left + " " + right
    if _COPY.search(context) or _NEGATION.search(context):
        return None
    digit = bool(_DIGIT_CUE.search(context) or _DIGIT_LABEL.search(left)
                 or (_SEQUENCE_LABEL.search(left) and (_FIXED.search(context) or _PRESERVE.search(context))))
    count = bool(_COUNT_LABEL.search(left))
    if digit and count:
        return None
    if digit:
        return "DIGIT"
    if count and re.fullmatch(r"[1-9][0-9]{0,11}|0", raw):
        return "CARDINAL"
    return None


def _grouped_reading(raw, context):
    """Return a grammar reading for an explicit grouping instruction."""
    digits = re.sub(r"[ \u00a0\u202f]", "", raw)
    if len(digits) > 32:
        return None
    if _CUSTOM.search(context) and len(digits) == 6:
        return read_digit_sequence(raw, strategy=GroupingStrategy.CUSTOM, custom_groups=[1, 2, 3])
    fixed = _FIXED.search(context)
    if fixed:
        size = {"одній": 1, "одну": 1, "дві": 2, "два": 2, "двох": 2,
                "три": 3, "трьох": 3}[fixed[1].casefold()]
        if _RIGHT.search(context) and not _LEFT.search(context):
            direction = GroupingDirection.RIGHT_TO_LEFT
        elif _LEFT.search(context) and not _RIGHT.search(context):
            direction = GroupingDirection.LEFT_TO_RIGHT
        elif _RIGHT.search(context) or _LEFT.search(context):
            return None
        else:
            groups = re.split(r"[   ]", raw)
            if (len(groups) > 1 and all(len(g) == size for g in groups[1:-1])
                    and all(len(g) <= size for g in groups)
                    and (len(groups[0]) == size or len(groups[-1]) == size)):
                return read_digit_sequence(raw, strategy=GroupingStrategy.PRESERVE_INPUT)
            if len(digits) % size:
                return None
            direction = GroupingDirection.LEFT_TO_RIGHT
        return read_digit_sequence(raw, strategy=GroupingStrategy.FIXED_SIZE,
                                   group_size=size, direction=direction)
    if _PRESERVE.search(context) and re.search(r"[ \u00a0\u202f]", raw):
        if all(len(group) <= 3 for group in re.split(r"[ \u00a0\u202f]", raw)):
            return read_digit_sequence(raw, strategy=GroupingStrategy.PRESERVE_INPUT)
    return None


def _choice(alts, label, primary_id):
    """Use the unique lowest-cost reading within the requested class."""
    eligible = [a for a in alts if
                (lambda k, m: (f"{k}/{m}" if k == "DURATION" else k) == label)(*_interpretation(a))]
    if not eligible or any(a.candidate_limit_reached for a in eligible):
        return None
    primary = [a for a in eligible if primary_id in a.path_ids]
    eligible = primary or eligible
    winners = {}
    for alt in eligible:
        if not alt.candidates:
            continue
        lowest = min(c.cost for c in alt.candidates)
        for i, c in enumerate(alt.candidates):
            if c.cost == lowest:
                winners.setdefault(c.text, Choice(alt.alternative_id, i))
    return next(iter(winners.values())) if len(winners) == 1 else None


def proposals(analysis, protected=(), max_candidates=32):
    primary = next(p for p in analysis.paths if p.primary)
    alts = list(analysis.alternatives)
    next_id = max((a.alternative_id for a in alts), default=-1) + 1
    choices, trace = {}, []
    rule = RuleSelector()
    for span in primary.spans:
        key = (span.start, span.end)
        raw = span.surface
        if (span.semiotic_class not in (None, "CARDINAL", "DIGIT", "TIME", "DURATION")
                or intersects(*key, protected) or analysis.text[span.start:span.end] != raw):
            continue
        # Some unclassified digit sequences include a sentence-final mark in
        # the primary span. Preserve that mark in the new full-span reading.
        terminal = ""
        value = raw
        if span.semiotic_class is None and raw[-1:] in (".", "!", "?"):
            value, terminal = raw[:-1], raw[-1:]
        if not (_COLON.fullmatch(value) or _DIGITS.fullmatch(value)):
            continue
        left, right = local_context(analysis.text, span.start, span.end - len(terminal))
        label = temporal_label(value, left, right) if ":" in value else digit_label(value, left, right)
        if not label:
            continue
        matching = [a for a in alts if (a.span.start, a.span.end, a.span.surface) ==
                    (*key, raw)]
        if not matching and not (terminal and label == "DIGIT"):
            continue
        base = rule.choose(SelectionContext(analysis.text, span, tuple(matching), primary.path_id))
        # A field label may name DURATION without resolving its positional mode.
        target_kind, _, target_mode = label.partition("/")
        if any(e.target_class != target_kind or
               (e.interpretation is not None and e.interpretation != target_mode)
               for e in base.evidence):
            continue
        choice = _choice(matching, label, primary.path_id)
        generated = False
        if label == "DIGIT":
            try:
                reading = _grouped_reading(value, left + " " + right)
                if terminal and choice is None:
                    reading = (reading or read_digit_sequence(value)) + terminal
                    alt = Alternative(next_id, replace(span, semiotic_class="DIGIT", status="hypothesis",
                        field="contextual_digit"), "DIGIT_BY_DIGIT", (Candidate(reading, 0.0),),
                        (), "temporal_digit_context", False)
                    alts.append(alt)
                    choice = Choice(next_id)
                    next_id += 1
                    generated = True
                    reading = None
            except (ValueError, RuntimeError, rewrite.Error):
                continue
            if reading and choice is not None:
                old = next(a for a in matching if a.alternative_id == choice.alternative_id)
                if old.candidates[choice.candidate_index].text != reading:
                    if max_candidates < 1:
                        continue
                    alt = Alternative(next_id, replace(span, semiotic_class="DIGIT", status="hypothesis",
                        field="contextual_digit"), "DIGIT_BY_DIGIT", (Candidate(reading, 0.0),),
                        (), "temporal_digit_context", False)
                    alts.append(alt)
                    choice = Choice(next_id)
                    next_id += 1
                    generated = True
        if choice is None:
            continue
        choices[key] = choice
        trace.append({"start": span.start, "end": span.end, "surface": raw,
                      "class": label, "reason": "local_temporal_digit_context",
                      "generated": generated, "alternative_id": choice.alternative_id})
    return replace(analysis, alternatives=tuple(alts)) if trace else analysis, choices, tuple(trace)


class TemporalDigitSelector:
    def __init__(self, delegate, trace_sink, choices, evidence):
        self.delegate = delegate
        self.trace_sink = trace_sink
        self.choices = choices
        self.evidence = {(t["start"], t["end"]): t for t in evidence}

    def choose(self, context):
        key = (context.span.start, context.span.end)
        if key not in self.choices:
            return self.delegate.choose(context)
        evidence = self.evidence[key]
        self.trace_sink.trace.append({"start": key[0], "end": key[1], "surface": context.span.surface,
            "masked_rows": 0, "reason": evidence["reason"], "semantic_source": "temporal_digit_context",
            "semantic_label": evidence["class"]})
        return Decision(context.span, "selected", evidence["reason"], self.choices[key])
