"""Contract and integration checks for the optional language detectors."""

from types import SimpleNamespace

import pytest

from tts_frontend import Pipeline
from tts_frontend.adapters.fasttext_lid import LID176_FTZ_SHA256, FastTextLanguageDetector
from tts_frontend.adapters.lingua import LinguaLanguageDetector
from tts_frontend.analysis import RuleSentenceSegmenter, TextAnalyzer


def test_lingua_preserves_batch_order_and_scores(monkeypatch):
    detector = LinguaLanguageDetector(["uk", "en"])
    values = [
        SimpleNamespace(
            language=SimpleNamespace(iso_code_639_1=SimpleNamespace(name="UK")), value=0.8
        ),
        SimpleNamespace(
            language=SimpleNamespace(iso_code_639_1=SimpleNamespace(name="EN")), value=0.2
        ),
    ]
    backend = SimpleNamespace(compute_language_confidence_values=lambda text: values)
    monkeypatch.setattr(detector, "_load", lambda: backend)
    assert detector.rank(["Мова", "", "123"]) == [[("uk", 0.8), ("en", 0.2)], [], []]


def test_fasttext_batch_and_checksum(tmp_path, monkeypatch):
    model = tmp_path / "lid.bin"
    model.write_bytes(b"test")
    with pytest.raises(ValueError, match="checksum"):
        FastTextLanguageDetector(model, sha256="bad").rank(["слово"])
    detector = FastTextLanguageDetector(model)
    calls = []

    def predict(lines, k):
        calls.append((lines, k))
        return [["__label__uk", "__label__ru"]], [[0.9, 0.1]]

    monkeypatch.setattr(detector, "_load", lambda: SimpleNamespace(predict=predict))
    assert detector.rank(["Мова\nслова", "123"]) == [[("uk", 0.9), ("ru", 0.1)], []]
    assert calls == [(["Мова слова"], 3)]


@pytest.mark.parametrize(
    "detector",
    [
        lambda: LinguaLanguageDetector(["uk", "uk"]),
        lambda: LinguaLanguageDetector(["uk"]),
        lambda: LinguaLanguageDetector([]),
        lambda: LinguaLanguageDetector(["uk", "en-US"]),
        lambda: LinguaLanguageDetector(top_k=1),
        lambda: FastTextLanguageDetector("unused", top_k=1),
    ],
)
def test_invalid_configuration(detector):
    with pytest.raises(ValueError):
        detector()


def assert_mixed_script_pipeline(detector):
    text = "Український текст і English language example."
    pipeline = Pipeline.from_stages(
        analysis=TextAnalyzer(segmenter=RuleSentenceSegmenter(), detector=detector)
    )
    analysis = pipeline.process(text).metadata["text_analysis"]
    spans = {
        (text[span["start"] : span["end"]], span["detected_language"])
        for span in analysis["language_spans"]
    }
    assert ("Український текст і", "uk") in spans
    assert ("English language example", "en") in spans


def test_real_lingua_pipeline():
    pytest.importorskip("lingua")
    detector = LinguaLanguageDetector(["uk", "en", "ru", "pl", "de"])
    texts = ["Українська мова має багату історію.", "The quick brown fox jumps over the lazy dog."]
    ranks = detector.rank(texts)
    assert [row[0][0] for row in ranks] == ["uk", "en"]
    pipeline = Pipeline.from_stages(
        analysis=TextAnalyzer(segmenter=RuleSentenceSegmenter(), detector=detector)
    )
    result = pipeline.process(texts[0] + " " + texts[1])
    assert {"uk", "en"} <= set(result.metadata["text_analysis"]["languages"])
    assert_mixed_script_pipeline(detector)


def test_real_fasttext_pipeline():
    import os
    from pathlib import Path

    path = os.environ.get("TTS_FRONTEND_FASTTEXT_MODEL")
    if not path:
        pytest.skip("Set TTS_FRONTEND_FASTTEXT_MODEL to the pinned lid.176.ftz file.")
    import fasttext  # noqa: F401

    detector = FastTextLanguageDetector(Path(path), sha256=LID176_FTZ_SHA256)
    texts = ["Українська мова має багату історію.", "The quick brown fox jumps over the lazy dog."]
    ranks = detector.rank(texts)
    assert [row[0][0] for row in ranks] == ["uk", "en"]
    pipeline = Pipeline.from_stages(
        analysis=TextAnalyzer(segmenter=RuleSentenceSegmenter(), detector=detector)
    )
    result = pipeline.process(texts[0] + " " + texts[1])
    assert {"uk", "en"} <= set(result.metadata["text_analysis"]["languages"])
    assert_mixed_script_pipeline(detector)


def test_unsupported_lingua_language_is_reported():
    pytest.importorskip("lingua")
    with pytest.raises(ValueError, match="does not support"):
        LinguaLanguageDetector(["uk", "zz"]).rank(["Український текст."])


@pytest.mark.parametrize("kind", ["lingua", "fasttext"])
def test_empty_and_invalid_batches(kind, tmp_path):
    detector = (
        LinguaLanguageDetector(["uk", "en"])
        if kind == "lingua"
        else FastTextLanguageDetector(tmp_path / "missing.ftz")
    )
    assert detector.rank([]) == []
    assert detector.rank(["", "123", "?!"]) == [[], [], []]
    with pytest.raises(TypeError):
        detector.rank(["text", 42])
    with pytest.raises(TypeError):
        detector.rank("text")


def test_lingua_rejects_string_as_language_sequence():
    with pytest.raises(TypeError):
        LinguaLanguageDetector("uk")
