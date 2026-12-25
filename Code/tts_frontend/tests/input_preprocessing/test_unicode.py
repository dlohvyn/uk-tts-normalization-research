"""P0 NFC and significant-character preservation scenarios."""

import pytest


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("і\u0308", "ї"),
        ("e\u0301", "é"),
        ("25 м²; ½; ①", "25 м²; ½; ①"),
        ("−25; 25–30; 25-річний", "−25; 25–30; 25-річний"),
        ("Привіііііт!!!", "Привіііііт!!!"),
        ("життя, hello, letter", "життя, hello, letter"),
        ("Привіт свтіе! Helo world!", "Привіт свтіе! Helo world!"),
        ("https://example.org/a?x=1&y=2", "https://example.org/a?x=1&y=2"),
        ("user+test@example.org", "user+test@example.org"),
        ("👩\u200d💻", "👩\u200d💻"),
        ("a\u200bb", "a\u200bb"),
        ("Hello, світе! 日本語", "Hello, світе! 日本語"),
        ("<tag> [laugh]", "<tag> [laugh]"),
        ("−25; 5 − 3; 2×3; ½; …; п’ять", "−25; 5 − 3; 2×3; ½; …; п’ять"),
        ("a\ufe0f", "a\ufe0f"),
    ],
)
def test_nfc_and_plain_text_preservation(source: str, expected: str, preprocess_text) -> None:
    assert preprocess_text(source).text == expected


def test_nfc_is_applied_after_control_removal(preprocess_text) -> None:
    assert preprocess_text("і\x00\u0308").text == "ї"


def test_nfc_maps_reordered_combining_sequence_to_its_source_range(preprocess_text) -> None:
    source = "a\u0315\u0300"
    result = preprocess_text(source)
    state = result.metadata["input_preprocessing"]

    assert result.text == "à\u0315"
    assert state["offset_mapping"]["segments"] == [
        {"output_range": [0, 2], "source_range": [0, 3], "mode": "range"}
    ]
