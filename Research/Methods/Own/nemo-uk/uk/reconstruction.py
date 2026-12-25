"""Explicit reconstruction preserving the original text outside selected spans."""
from dataclasses import dataclass

from .hypothesis_analysis import AnalysisResult


@dataclass(frozen=True)
class Choice:
    alternative_id: int
    candidate_index: int = 0


def reconstruct(analysis: AnalysisResult, choices, *, preserve_dual_dot=True):
    """Apply selected hypotheses only; never silently resolve overlap.

    Source indices are Python Unicode code-point offsets. Nonselected
    portions, including original whitespace, remain byte-for-byte equal
    when encoded identically. A dual-use final abbreviation dot is retained
    by default; caller may opt out.
    """
    if not isinstance(analysis, AnalysisResult):
        raise TypeError("Expected AnalysisResult")
    if type(preserve_dual_dot) is not bool:
        raise TypeError("preserve_dual_dot must be boolean")
    by_id = {a.alternative_id: a for a in analysis.alternatives}
    edits = []
    for choice in choices:
        if not isinstance(choice, Choice) or type(choice.alternative_id) is not int or type(choice.candidate_index) is not int:
            raise TypeError("Expected integer Choice indices")
        if choice.alternative_id not in by_id:
            raise ValueError("Unknown alternative")
        alt = by_id[choice.alternative_id]
        if not 0 <= choice.candidate_index < len(alt.candidates):
            raise ValueError("Invalid candidate index")
        s = alt.span
        if not 0 <= s.start < s.end <= len(analysis.text) or analysis.text[s.start:s.end] != s.surface:
            raise ValueError("Source/span mismatch")
        spoken = alt.candidates[choice.candidate_index].text
        # The final dot of a unit or month abbreviation can also end
        # the sentence. A separate suffix remains in the original text.
        if (preserve_dual_dot
                and s.semiotic_class in {"ABBREVIATION", "MONEY", "DATE", "DURATION", "MEASURE"}
                and s.surface.endswith(".")
                and not analysis.text[s.end:].strip()
                and not spoken.endswith(".")):
            spoken += "."
        edits.append((s.start, s.end, spoken))
    parts, cursor = [], 0
    for start, end, spoken in sorted(edits):
        if start < cursor:
            raise ValueError("Selected spans overlap or are duplicated")
        parts.extend((analysis.text[cursor:start], spoken))
        cursor = end
    parts.append(analysis.text[cursor:])
    return "".join(parts)
