"""NEMO-05I-03A: scale and range structure, exact expansion, class boundaries."""
from functools import lru_cache

import pytest
from pynini.lib import rewrite
from nemo_text_processing.text_normalization.uk.taggers.scales import scaled_graph, exact_division
from nemo_text_processing.text_normalization.uk.taggers.ranges import range_graph
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    normalize_sentence, classify_sentence, generate_sentence_candidates,
)
from nemo_text_processing.text_normalization.uk.reading_policy import permits, SCALE_EXPANSION


@lru_cache(maxsize=None)
def graph(kind, family):
    return scaled_graph(kind) if family == "scale" else range_graph(kind)


CASES = [
    ("cardinal", "scale", "1 тис.", "одна тисяча"),
    ("cardinal", "scale", "2 тис.", "дві тисячі"),
    ("cardinal", "scale", "1250 тис.", "тисяча двісті п’ятдесят тисяч"),
    ("cardinal", "scale", "21 тис.", "двадцять одна тисяча"),
    ("cardinal", "scale", "11 млн", "одинадцять мільйонів"),
    ("cardinal", "scale", "5 трлн", "п’ять трильйонів"),
    ("cardinal", "scale", "−2 млрд", "мінус два мільярди"),
    ("decimal", "scale", "1,5 млн", "одна ціла п’ять десятих мільйона"),
    ("decimal", "scale", "1,50 млн", "одна ціла п’ятдесят сотих мільйона"),
    ("decimal", "scale", "0,25 млрд", "нуль цілих двадцять п’ять сотих мільярда"),
    ("decimal", "scale", "+1,005 тис.", "плюс одна ціла п’ять тисячних тисячі"),
    ("fraction", "scale", "½ тис.", "одна друга тисячі"),
    ("fraction", "scale", "3/4 млн", "три четвертих мільйона"),
    ("fraction", "scale", "2½ млн", "дві цілих одна друга мільйона"),
    ("fraction", "scale", "−1/3 млн", "мінус одна третя мільйона"),
    ("fraction", "scale", "¹⁄₄ млрд", "одна четверта мільярда"),
    ("cardinal", "range", "5–7", "п’ять — сім"),
    ("cardinal", "range", "1 000–2 000", "тисяча — дві тисячі"),
    ("cardinal", "range", "5–7 млн", "п’ять мільйонів — сім мільйонів"),
    ("cardinal", "range", "1–2 тис.", "одна тисяча — дві тисячі"),
    ("decimal", "range", "1,5–2,5", "одна ціла п’ять десятих — дві цілих п’ять десятих"),
    ("decimal", "range", "1–2,5 млн", "один мільйон — дві цілих п’ять десятих мільйона"),
    ("decimal", "range", "2,50–3", "дві цілих п’ятдесят сотих — три"),
    ("fraction", "range", "½–¾", "одна друга — три четвертих"),
    ("fraction", "range", "1/4–3/4", "одна четверта — три четвертих"),
    ("fraction", "range", "1–2½", "один — дві цілих одна друга"),
    ("fraction", "range", "½–¾ млн", "одна друга мільйона — три четвертих мільйона"),
]


@pytest.mark.parametrize(("kind", "family", "raw", "expected"), CASES)
def test_structure(kind, family, raw, expected, check_normalization):
    check_normalization(f"{kind}_{family}", raw, expected,
                        lambda: rewrite.one_top_rewrite(raw, graph(kind, family)))
    assert normalize_sentence(raw) == expected
    tagged = classify_sentence(raw, profile="strict")
    assert f"{kind} {{" in tagged
    assert tagged.count("tokens {") == 1


@pytest.mark.parametrize(("raw", "expanded"), [
    ("1250 тис.", "один мільйон двісті п’ятдесят тисяч"),
    ("1,5 млн", "один мільйон п’ятсот тисяч"),
    ("0,25 млрд", "двісті п’ятдесят мільйонів"),
    ("+1,005 тис.", "плюс тисяча п’ять"),
    ("½ тис.", "п’ятсот"),
    ("3/4 млн", "сімсот п’ятдесят тисяч"),
    ("1/4 млрд", "двісті п’ятдесят мільйонів"),
    ("3/3 тис.", "тисяча"),
    ("−½ млн", "мінус п’ятсот тисяч"),
    ("0/5 млн", "нуль"),
])
def test_exact_expansion(raw, expanded, record_candidates):
    primary = generate_sentence_candidates(raw, profile="strict")
    actual = generate_sentence_candidates(raw, profile="expand")
    record_candidates(raw, {primary[0].text, expanded}, actual, kind="scale_expansion")
    assert len(primary) == 1
    assert expanded not in {c.text for c in primary}
    assert {c.text for c in actual} == {primary[0].text, expanded}
    assert actual[0] == primary[0]
    assert actual[1].cost == 1.0
    assert generate_sentence_candidates(raw, profile="simplify") == primary


@pytest.mark.parametrize("raw", [
    "1,50 млн", "1,000 млн", "0,0001 тис.", "1/3 млн",
    "2½ млн", "5 трлн", "999999999999 млн", "1–2,5 млн", "½–¾ млн",
])
def test_expansion_excluded(raw):
    assert generate_sentence_candidates(raw, profile="strict") == generate_sentence_candidates(
        raw, profile="expand")


@pytest.mark.parametrize("raw", [
    "$100–150", "1,5–¾", "−5–7",
    "5 млн – 7 млрд", "2 5/4 млн", "5 – 7", "1,1234567 млн",
])
def test_protected(raw, check_normalization):
    check_normalization("protected_scale_range", raw, raw, lambda: normalize_sentence(raw))


@pytest.mark.parametrize(("divisor", "raw", "expected"), [
    (2, "1000", "0500"), (4, "3000000", "0750000"),
    (3, "3000", "1000"), (3, "1000", None),
    (8, "1000", "0125"), (100, "1000", "0010"),
])
def test_exact_division(divisor, raw, expected):
    relation = exact_division(divisor)
    if expected is None:
        with pytest.raises(rewrite.Error):
            rewrite.one_top_rewrite(raw, relation)
    else:
        assert rewrite.one_top_rewrite(raw, relation) == expected


def test_policy_isolation():
    assert not permits("strict", SCALE_EXPANSION)
    assert not permits("simplify", SCALE_EXPANSION)
    assert permits("expand", SCALE_EXPANSION)
    assert normalize_sentence("1,5 млн", profile="legacy") == "1,5 млн"
    assert normalize_sentence("1,5 млн", profile="strict") != "1,5 млн"
    assert normalize_sentence("1,5 млн", profile="legacy") == "1,5 млн"
    assert normalize_sentence("2026-12-13") == "тринадцяте грудня дві тисячі двадцять шостого року"
