"""P0 horizontal whitespace regression scenarios."""

import pytest


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("Привіт,   світе!", "Привіт, світе!"),
        ("  Hello\t\tworld!  ", "Hello world!"),
        ("1\u00a0000\u202f000 грн", "1 000 000 грн"),
        ("a  \n  b", "a\nb"),
        ("25\tкг", "25 кг"),
        ("+380  50 123 45 67", "+380 50 123 45 67"),
        ("10 , 5", "10 , 5"),
        (" \t  ", ""),
        ("", ""),
    ],
)
def test_horizontal_whitespace_policy(source: str, expected: str, preprocess_text) -> None:
    assert preprocess_text(source).text == expected


def test_single_ascii_space_between_text_is_preserved(preprocess_text) -> None:
    assert preprocess_text("one two").text == "one two"
