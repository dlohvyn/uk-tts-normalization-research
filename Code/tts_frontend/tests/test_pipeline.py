"""Tests for sequential pipeline behavior."""

from dataclasses import replace

import pytest

from tts_frontend import Pipeline, TextDocument
from tts_frontend.analysis import RuleSentenceSegmenter, TextAnalyzer
from tts_frontend.normalization import TextNormalizer
from tts_frontend.phonemization import Phonemizer
from tts_frontend.postprocessing import OutputPostprocessor
from tts_frontend.preprocessing import InputPreprocessor
from tts_frontend.stress import StressMarker


def make_analyzer():
    class Detector:
        method = "fixture"

        def rank(self, texts):
            return [[] for _ in texts]

    return TextAnalyzer(segmenter=RuleSentenceSegmenter(), detector=Detector())


class AppendText:
    """Test-only processor that exposes pipeline order."""

    def __init__(self, suffix: str, seen: list[str] | None = None) -> None:
        self.suffix = suffix
        self.seen = seen

    def process(self, document: TextDocument) -> TextDocument:
        if self.seen is not None:
            self.seen.append(document.text)
        return replace(document, text=document.text + self.suffix)


class RaisingProcessor:
    """Test-only processor that fails to verify exception propagation."""

    def process(self, document: TextDocument) -> TextDocument:
        raise RuntimeError("processor failed")


def test_empty_pipeline_returns_initial_document() -> None:
    document = Pipeline().process("Вхід", language="uk")

    assert document.original_text == "Вхід"
    assert document.text == "Вхід"
    assert document.language == "uk"


def test_pipeline_with_one_processor() -> None:
    document = Pipeline([AppendText("!")]).process("Привіт")

    assert document.text == "Привіт!"
    assert document.original_text == "Привіт"


def test_processors_run_in_order_and_receive_intermediate_results() -> None:
    seen: list[str] = []
    pipeline = Pipeline([AppendText("A", seen), AppendText("B", seen)])

    document = pipeline.process("start")

    assert seen == ["start", "startA"]
    assert document.text == "startAB"


def test_pipeline_accepts_external_structural_processor() -> None:
    class ExternalProcessor:
        def process(self, document: TextDocument) -> TextDocument:
            return replace(document, text=f"external:{document.text}")

    document = Pipeline([ExternalProcessor()]).process("text")

    assert document.text == "external:text"


def test_pipeline_can_be_reused_without_mixing_documents() -> None:
    pipeline = Pipeline([AppendText("!")])

    first = pipeline.process("first")
    second = pipeline.process("second")

    assert first.text == "first!"
    assert second.text == "second!"
    assert first.metadata is not second.metadata


def test_empty_text_is_supported() -> None:
    document = Pipeline([TextNormalizer()]).process("")

    assert document.original_text == ""
    assert document.text == ""


def test_placeholder_pipeline_preserves_text_and_markup() -> None:
    text = '— Вітаю, пане!\n\nВартість — 42 грн. [[pause]] <break time="250ms"/>'
    processors = [
        InputPreprocessor(),
        make_analyzer(),
        TextNormalizer(),
        StressMarker(),
        Phonemizer(),
        OutputPostprocessor(),
    ]

    document = Pipeline(processors).process(text, language="uk")

    assert document.original_text == text
    assert document.text == text
    assert document.language == "uk"


def test_processor_exceptions_propagate() -> None:
    with pytest.raises(RuntimeError, match="processor failed"):
        Pipeline([RaisingProcessor()]).process("text")
