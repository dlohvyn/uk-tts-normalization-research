"""ARCH-01 runtime contracts and class-routed equivalence gate."""
import pytest
from nemo_text_processing.text_normalization.uk.contracts import parse_tokens, align_tokens
from nemo_text_processing.text_normalization.uk.class_routed import (
    routed_candidates, normalize_routed, effective_profile, probe_span,
)
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    generate_sentence_candidates,
)
from nemo_text_processing.text_normalization.uk.reading_policy import ReadingProfile


def test_exact_offsets():
    raw = "😀  (25)\tі  5 кг."
    tagged = ('tokens { name: "😀" } tokens { prefix: "(" cardinal { integer: "25" } suffix: ")" } '
              'tokens { name: "і" } tokens { measure { value: "5 кг" } suffix: "." }')
    spans = align_tokens(raw, parse_tokens(tagged))
    assert [(s.start, s.end, s.surface, s.semiotic_class) for s in spans] == [
        (0, 1, "😀", None), (4, 6, "25", "CARDINAL"), (8, 9, "і", None),
        (11, 15, "5 кг", "MEASURE")]
    assert spans[0].status == "unclassified"
    assert spans[-1].suffix == "."


def test_dual_use_dot():
    spans = align_tokens("і т. д.", parse_tokens(
        'tokens { name: "і" } tokens { abbreviation { value: "т. д." } suffix: "." }'))
    assert (spans[-1].start, spans[-1].end, spans[-1].surface) == (2, 7, "т. д.")


@pytest.mark.parametrize("tagged", ["invalid", 'tokens { name: "x" } ', 'tokens { name: "x" }bad'])
def test_invalid_tags(tagged):
    with pytest.raises(ValueError):
        parse_tokens(tagged)


def test_alignment_rejects_mismatch():
    with pytest.raises(ValueError):
        align_tokens("abc xyz", parse_tokens('tokens { name: "xyz" }'))


def test_profile_reuse():
    assert effective_profile("date", "expand") is ReadingProfile.STRICT
    assert effective_profile("money", "expand") is ReadingProfile.STRICT
    assert effective_profile("money", "simplify") is ReadingProfile.SIMPLIFY
    assert effective_profile("cardinal", "expand") is ReadingProfile.EXPAND
    assert effective_profile("cardinal", "legacy") is ReadingProfile.LEGACY


@pytest.mark.parametrize(("raw", "profile", "locale"), [
    ("", "strict", None), ("Привіт, світе!", "strict", None),
    ("Маю 25 книжок.", "strict", None), ("Це (25).", "strict", None),
    ("007", "strict", None), ("1,50", "strict", None),
    ("5-й", "strict", None), ("2½", "strict", None),
    ("150 грн 25 коп.", "strict", None), ("2 кг 500 г", "strict", None),
    ("2026-03-04", "strict", None), ("2:30 PM", "strict", None),
    ("2 роки 3 місяці", "strict", None), ("і т. д.", "strict", None),
    ("H&M", "strict", None), ("№", "strict", None),
    ("150 грн 125 коп.", "strict", None), ("1,5 млн", "expand", None),
    ("1,50 грн", "simplify", None), ("1000000000000", "legacy", None),
    ("03/04/2026", "strict", "en-US"), ("1,250", "strict", "en-GB"),
    ("12.050", "strict", "en-US"), ("1,250th", "strict", "en-US"),
    ("1,250 кг", "strict", "en-US"), ("25 і 5-й", "strict", None),
])
def test_routed_equivalence(raw, profile, locale):
    options = dict(profile=profile, format_locale=locale)
    # Exhaustive for these short examples; ties at a truncated cutoff are
    # not a mismatch if costs match and the result sets are not exhausted.
    limit = 128
    base = generate_sentence_candidates(raw, limit, **options)
    routed = routed_candidates(raw, limit, **options)
    assert len(base) == len(routed.candidates)
    assert sorted(c.cost for c in base) == sorted(c.cost for c in routed.candidates)
    if len(base) < limit:
        assert set(base) == set(routed.candidates)
    assert normalize_routed(raw, **options) in {c.text for c in base if c.cost == base[0].cost}
    for span in routed.spans:
        assert raw[span.start:span.end] == span.surface


def test_explicit_time_duration_hypotheses():
    result = probe_span("Час 2:30.", 4, 8, ["time", "duration"])
    outputs = {(h.span.semiotic_class, h.interpretation): h.candidates[0].text for h in result}
    assert outputs == {("TIME", None): "друга година тридцять хвилин",
                       ("DURATION", "HM"): "дві години тридцять хвилин",
                       ("DURATION", "MS"): "дві хвилини тридцять секунд"}


def test_explicit_digit_hypotheses():
    result = probe_span("Код 25.", 4, 6, ["cardinal", "digit"])
    assert {h.span.semiotic_class for h in result} == {"CARDINAL", "DIGIT"}
    assert next(h for h in result if h.span.semiotic_class == "DIGIT").candidates[0].text == "два п’ять"


def test_probe_invalid():
    assert probe_span("1/0", 0, 3, ["fraction"]) == ()
    with pytest.raises(ValueError):
        probe_span("25", 0, 3, ["cardinal"])
