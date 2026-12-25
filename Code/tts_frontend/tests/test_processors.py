"""Tests for the shared document and pass-through components."""

from dataclasses import FrozenInstanceError

import pytest

from tts_frontend import TextDocument
from tts_frontend.adapters import TextOutputAdapter
from tts_frontend.phonemization import Phonemizer
from tts_frontend.postprocessing import OutputPostprocessor


def test_document_is_created_from_text_with_optional_language() -> None:
    document = TextDocument.from_text("Вітаю!", language="uk")

    assert document.original_text == "Вітаю!"
    assert document.text == "Вітаю!"
    assert document.language == "uk"
    assert document.metadata == {}


def test_document_metadata_is_independent() -> None:
    first = TextDocument.from_text("one")
    second = TextDocument.from_text("two")

    first.metadata["source"] = "example"

    assert second.metadata == {}


def test_original_text_cannot_be_reassigned() -> None:
    document = TextDocument.from_text("original")

    with pytest.raises(FrozenInstanceError):
        document.original_text = "changed"  # type: ignore[misc]


@pytest.mark.parametrize("processor", [Phonemizer(enabled=False), OutputPostprocessor()])
def test_bypassed_processors_return_the_document(processor) -> None:
    document = TextDocument.from_text("— Вітаю!\n\n<mark>42</mark>", language="uk")

    result = processor.process(document)

    assert result is document
    assert result.original_text == document.original_text
    assert result.text == document.text


def test_text_output_adapter_returns_current_text() -> None:
    document = TextDocument(original_text="input", text="current output")

    assert TextOutputAdapter().adapt(document) == "current output"
