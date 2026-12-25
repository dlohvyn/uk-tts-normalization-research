"""P0 line-ending regression scenarios."""

import pytest


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("a\r\nb\rc\nd", "a\nb\nc\nd"),
        ("Перший.\n\nДругий.", "Перший.\n\nДругий."),
        ("a\u2028b\u2029c", "a\nb\n\nc"),
        ("Розділ 1\n\n\nТекст", "Розділ 1\n\n\nТекст"),
        ("програмне забезпе-\nчення", "програмне забезпе-\nчення"),
        ("\n\n a \n", "\n\na\n"),
        ("a\u0085b", "a\nb"),
    ],
)
def test_line_endings_are_normalized_without_losing_structure(
    source: str, expected: str, preprocess_text
) -> None:
    assert preprocess_text(source).text == expected


def test_vertical_tab_and_form_feed_become_line_feeds(preprocess_text) -> None:
    assert preprocess_text("a\vb\fc").text == "a\nb\nc"
