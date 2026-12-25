"""P0 validation, determinism, idempotence, and pipeline integration tests."""

import pytest

from tts_frontend import Pipeline, TextDocument
from tts_frontend.preprocessing import InputPreprocessor, PreprocessingConfig


def test_input_preprocessor_runs_through_the_public_pipeline() -> None:
    source = "Перший рядок.\r\n\r\nДругий рядок."

    result = Pipeline([InputPreprocessor()]).process(source, language="uk")

    assert result.original_text == source
    assert result.text == "Перший рядок.\n\nДругий рядок."
    assert result.language == "uk"


def test_preprocessor_preserves_existing_metadata_and_input_document() -> None:
    document = TextDocument.from_text("a   b")
    document.metadata["custom"] = {"keep": True}

    result = InputPreprocessor().process(document)

    assert result is not document
    assert document.text == "a   b"
    assert "input_preprocessing" not in document.metadata
    assert result.metadata["custom"] == {"keep": True}
    assert result.text == "a b"


def test_reprocessing_is_idempotent_and_preserves_existing_mapping() -> None:
    processor = InputPreprocessor()
    first = processor.process(TextDocument.from_text("\ufeffa   b\r\n"))
    second = processor.process(first)

    assert second is first
    assert second.text == "a b\n"


def test_clean_text_is_idempotent_from_a_fresh_document() -> None:
    source = "\ufeffі\x00\u0308\u00a0hello\r\n\n"
    first_text = InputPreprocessor().process(TextDocument.from_text(source)).text
    second_text = InputPreprocessor().process(TextDocument.from_text(first_text)).text

    assert second_text == first_text


def test_diagnostics_are_deterministic() -> None:
    source = "\x80\ufeffa\x00   b\ufffd"
    processor = InputPreprocessor()
    first = processor.process(TextDocument.from_text(source))
    second = processor.process(TextDocument.from_text(source))

    assert first.text == second.text
    assert first.metadata["input_preprocessing"] == second.metadata["input_preprocessing"]


def test_non_string_input_is_rejected_without_string_coercion() -> None:
    processor = InputPreprocessor()

    with pytest.raises(TypeError, match="expects a TextDocument"):
        processor.process("not a document")  # type: ignore[arg-type]

    invalid_document = TextDocument(original_text="raw", text=42)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="must be strings"):
        processor.process(invalid_document)


def test_unsupported_format_is_rejected_explicitly() -> None:
    with pytest.raises(ValueError, match="only source_format='plain_text'"):
        PreprocessingConfig(source_format="html")


def test_unmapped_pretransformed_document_is_rejected() -> None:
    document = TextDocument(original_text="raw text", text="changed text")

    with pytest.raises(ValueError, match="must run before text-changing processors"):
        InputPreprocessor().process(document)


def test_long_whitespace_run_is_processed_and_mapped() -> None:
    source = "start" + " \t" * 10_000 + "end"

    result = InputPreprocessor().process(TextDocument.from_text(source))

    assert result.text == "start end"
    assert len(result.metadata["input_preprocessing"]["offset_mapping"]["segments"]) == 3
