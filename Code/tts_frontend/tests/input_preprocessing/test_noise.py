"""P0 technical-noise and diagnostic regression scenarios."""

import pytest


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("\ufeffПривіт", "Привіт"),
        ("а\x00б", "аб"),
        ("a\u00adb", "ab"),
        ("\ufeff\ufeffa", "a"),
        ("\x00\ufeffa", "a"),
        (" \ufeff  a", "a"),
        ("a\ufeffb", "a\ufeffb"),
        ("a\x01\x08\x1bb\x7f", "ab"),
    ],
)
def test_explicit_noise_rules(source: str, expected: str, preprocess_text) -> None:
    assert preprocess_text(source).text == expected


def test_removed_control_is_recorded_with_source_range(preprocess_text) -> None:
    result = preprocess_text("а\x00б")
    state = result.metadata["input_preprocessing"]

    assert state["transformations"] == [
        {
            "rule_id": "remove_c0_control",
            "source_range": [1, 2],
            "source_fragment": "\x00",
            "input_fragment": "\x00",
            "output_fragment": "",
        }
    ]


@pytest.mark.parametrize("source", ["a\ufffdb", "a\x80b", "a\x9fb"])
def test_replacement_and_c1_characters_are_preserved_with_warnings(
    source: str, preprocess_text
) -> None:
    result = preprocess_text(source)

    assert result.text == source
    assert result.metadata["input_preprocessing"]["warnings"]


def test_c1_warning_identifies_the_preserved_codepoint(preprocess_text) -> None:
    result = preprocess_text("a\x80b")

    assert result.metadata["input_preprocessing"]["warnings"] == [
        {
            "code": "C1_CONTROL_PRESERVED",
            "rule_id": "preserve_c1_control",
            "source_range": [1, 2],
            "codepoint": "U+0080",
            "message": "C1 control preserved; it may mark a boundary or encoding problem.",
        }
    ]


def test_replacement_character_warning_does_not_change_text(preprocess_text) -> None:
    result = preprocess_text("a\ufffdb")

    assert result.text == "a\ufffdb"
    assert result.metadata["input_preprocessing"]["warnings"][0]["code"] == (
        "REPLACEMENT_CHARACTER"
    )
