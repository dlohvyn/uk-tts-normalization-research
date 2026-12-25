"""Contextual number and calendar format hints."""
import pytest

from uk_tn_runtime.format_locale import infer_format_locale
from uk_tn_runtime.protection import ProtectedSpan


@pytest.mark.parametrize("text, locale", [
    ("За американським форматом дата — 03/04/2025.", "en-US"),
    ("За британським форматом дата — 03/04/2025.", "en-GB"),
    ("У форматі США: 1,250.75.", "en-US"),
    ("У британському звіті — 1,250.", "en-GB"),
    ("В українському записі — 1,250.", "uk-UA"),
    ("en-GB: 21st", "en-GB"),
    ("У британському календарі день — 03/04.", "en-GB"),
    ("Число 1,250.", None),
    ("Країна США, значення 1,250.", None),
    ("За британським форматом дріб 1/2.", None),
    ("Американський звіт. Значення 1,250.", None),
    ("Не британський формат: 1,250.", None),
    ("Британський формат чи американський формат: 03/04/2025.", None),
    ("Американський формат: 1,200 та 3,5.", None),
    ("Американський формат: 1,200 та 3.5.", None),
    ("У британському звіті версія 2.31.", None),
    ("У британському звіті 10:15:20.5.", None),
])
def test_format_hints(text, locale):
    assert infer_format_locale(text) == locale


def test_locked_value_cannot_trigger_locale():
    text = "Британський формат: 1,250"
    start = text.index("1")
    assert infer_format_locale(text, [ProtectedSpan(start, len(text), text[start:])]) is None
