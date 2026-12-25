"""Associate semantic readings with the detector evidence that supports them."""

from ....span_detection.structural_forms import StructuralFormId as Form
from ..contracts import AnchorRef, DerivationRef, StructuralRef
from .contracts import CandidateInput, ClassificationInput

_MEASURE_FORMS = frozenset(
    {
        Form.MEASUREMENT,
        Form.QUANTITY,
        Form.QUANTITY_RANGE,
        Form.TEMPERATURE,
        Form.UNIT_RATE,
    }
)
_STRUCTURES = {
    "ABBREVIATION": (Form.ABBREVIATION,),
    "ADDRESS": (Form.ADDRESS, Form.ADDRESS_BUILDING, Form.ADDRESS_STREET),
    "DATE": (Form.NUMERIC_DATE, Form.LEXICAL_DATE, Form.DATE_RANGE),
    "DURATION": (Form.DURATION, Form.DURATION_PART, Form.DURATION_RANGE),
    "ELECTRONIC": (
        Form.DOMAIN_NAME,
        Form.EMAIL,
        Form.IPV4,
        Form.IPV6,
        Form.IP_ENDPOINT,
        Form.FILE_PATH,
        Form.URL_AUTHORITY,
        Form.URL_PATH,
        Form.URL_QUERY,
        Form.URL_FRAGMENT,
        Form.HASHTAG,
        Form.SOCIAL_HANDLE,
    ),
    "FRACTION": (Form.SLASH_FRACTION, Form.MIXED_FRACTION),
    "IDENTIFIER": (
        Form.IDENTIFIER,
        Form.NUMBERED_IDENTIFIER,
        Form.DOTTED_VERSION,
        Form.VERSION_PREFIX,
    ),
    "LETTERS": (Form.INITIALS,),
    "MATH": (Form.MATH_EXPRESSION, Form.MATH_POWER, Form.SUBSCRIPT_NUMBER, Form.SUPERSCRIPT_NUMBER),
    "MONEY": (Form.MONEY,),
    "ORDINAL": (Form.ORDINAL_SUFFIX,),
    "TELEPHONE": (Form.TELEPHONE_GROUPS, Form.TELEPHONE_EXTENSION, Form.TELEPHONE_URI),
    "TIME": (
        Form.COLON_FIELDS,
        Form.COLON_RANGE,
        Form.ISO_TIME,
        Form.ISO_DATETIME,
        Form.ZONED_TIME,
    ),
    "VERBATIM": (Form.QUOTED_LITERAL,),
}
ATOMIC_CONTAINERS = frozenset(
    form
    for label, forms in _STRUCTURES.items()
    if label not in {"ABBREVIATION", "LETTERS", "VERBATIM"}
    for form in forms
) | {Form.DIMENSION, Form.MAGNITUDE, Form.UNIT_COMPOUND, Form.YEAR_EXPRESSION}
_LITERAL_ANCHORS = {
    "LETTERS": ("uk.known_abbreviation", "uk.explicit_letter_label"),
    "VERBATIM": ("common.quoted_literal_single", "uk.explicit_symbol"),
}


def structural_refs(
    request: ClassificationInput,
    candidate: CandidateInput,
    class_id: str,
    attrs: dict,
    unambiguous: bool,
) -> tuple[StructuralRef, ...]:
    evidence = candidate.evidence
    if evidence is None or class_id == "NONE":
        return ()
    if class_id in _STRUCTURES:
        forms = _STRUCTURES[class_id]
    elif class_id == "MEASURE":
        forms = _MEASURE_FORMS if unambiguous else ()
    elif attrs.get("kind") == "range":
        forms = (Form.NUMERIC_RANGE,) if unambiguous else ()
    else:
        forms = {
            "CARDINAL": (Form.GROUPED,),
            "DECIMAL": (Form.DECIMAL,),
            "DIGIT": (Form.LEADING_ZERO_SEQUENCE,),
        }[class_id]
        if unambiguous and class_id != "DIGIT":
            forms += (Form.SIGNED_NUMBER,)
    snapshot = request.context.snapshot
    refs: tuple[StructuralRef, ...] = tuple(
        DerivationRef(snapshot, evidence.id, item.derivation_id)
        for item in evidence.hypotheses
        if item.is_candidate and item.attributes.get("form") in forms
    )
    return refs + tuple(
        AnchorRef(snapshot, evidence.id, anchor.rule_id)
        for anchor in evidence.anchor_matches
        if anchor.is_candidate
        and anchor.rule_id in _LITERAL_ANCHORS.get(class_id, ("common.digit_anchor",))
    )
