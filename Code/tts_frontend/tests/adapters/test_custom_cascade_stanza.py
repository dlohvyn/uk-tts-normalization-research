"""Integration checks for the experimental cascade and Stanza segmentation."""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from tts_frontend import Pipeline
from tts_frontend.adapters.custom_cascade import CustomCascadeAdapter
from tts_frontend.adapters.stanza import StanzaSentenceSegmenter
from tts_frontend.analysis import RuleSentenceSegmenter, TextAnalyzer
from tts_frontend.analysis.contracts import ProtectedRange
from tts_frontend.core.annotations import SourceReference
from tts_frontend.normalization import (
    EngineRegistry,
    NormalizationConfig,
    NormalizationInput,
    TextNormalizationTool,
    TextNormalizer,
)
from tts_frontend.normalization.contracts import NormalizationConfigError


class ContextDetector:
    method = "context"

    def rank(self, texts):
        return [[] for _ in texts]


def cascade_tool():
    pytest.importorskip("uk_custom_cascade_tn")
    registry = EngineRegistry()
    registry.register(CustomCascadeAdapter.engine_id, CustomCascadeAdapter)
    return TextNormalizationTool(registry)


def test_real_cascade_direct():
    tool = cascade_tool()
    config = NormalizationConfig(
        engine="custom_cascade", engine_options={"diagnostics_level": "trace"}
    )
    result = tool.normalize(
        NormalizationInput("Маса 5 кг.", source=SourceReference(document_id="example")), config
    )
    assert result.status == "success"
    assert result.normalized_text == "Маса п’ять кілограмів."
    assert result.metadata["experimental"] is True
    assert result.offset_mapping["segments"]
    assert [stage["stage"] for stage in result.diagnostics["stages"]] == [
        "detection",
        "classification",
        "selection",
        "verbalization",
        "reconstruction",
    ]
    protected = tool.normalize(
        NormalizationInput("Код 42, кількість: 5.", protected_ranges=[{"start": 4, "end": 6}]),
        config,
    )
    assert protected.normalized_text == "Код 42, кількість: п’ять."
    with pytest.raises(NormalizationConfigError):
        tool.normalize(
            "Маса 5 кг.",
            NormalizationConfig(engine="custom_cascade", engine_options={"unknown": True}),
        )


def test_stanza_merges_hard_protected_sentences(monkeypatch, tmp_path):
    segmenter = StanzaSentenceSegmenter(tmp_path)

    def sentence(left, right):
        return SimpleNamespace(tokens=[SimpleNamespace(start_char=left, end_char=right)])

    doc = SimpleNamespace(sentences=[sentence(0, 3), sentence(4, 7)])
    monkeypatch.setattr(segmenter, "_load", lambda: lambda text: doc)
    text = "XX аб. вг. ZZ"
    assert segmenter.segment(text, (3, 10), []) == [(3, 6), (7, 10)]
    assert segmenter.segment(text, (3, 10), [ProtectedRange(3, 10, "identifier")]) == [(3, 10)]


def test_stanza_invalid_offsets_rejected(monkeypatch, tmp_path):
    segmenter = StanzaSentenceSegmenter(tmp_path)
    token = SimpleNamespace(start_char=2, end_char=4)
    doc = SimpleNamespace(sentences=[SimpleNamespace(tokens=[token])])
    monkeypatch.setattr(segmenter, "_load", lambda: lambda text: doc)
    with pytest.raises(ValueError, match="invalid ranges"):
        segmenter.segment("abcdef", (0, 6), [])


@pytest.fixture
def real_stanza():
    path = os.environ.get("TTS_FRONTEND_STANZA_MODEL_DIR")
    if not path:
        pytest.skip("Set TTS_FRONTEND_STANZA_MODEL_DIR to the prepared Ukrainian model directory.")
    assert Path(path).is_dir()
    return StanzaSentenceSegmenter(path)


def test_real_stanza_segmentation(real_stanza):
    text = "Маса 5 кг. Це друге речення."
    spans = real_stanza.segment(text, (0, len(text)), [])
    assert [text[start:end] for start, end in spans] == ["Маса 5 кг.", "Це друге речення."]
    date_text = "Реліз 07.10.2026. Далі тест."
    date_spans = real_stanza.segment(
        date_text, (0, len(date_text)), [ProtectedRange(6, 16, "date")]
    )
    assert [date_text[left:right] for left, right in date_spans] == [
        "Реліз 07.10.2026.",
        "Далі тест.",
    ]

    assert real_stanza.segment(text, (0, len(text)), [ProtectedRange(0, len(text), "test")]) == [
        (0, len(text))
    ]


@pytest.mark.parametrize("segmenter_name", ["rules", "stanza"])
def test_real_pipeline(segmenter_name, request):
    tool = cascade_tool()
    segmenter = (
        request.getfixturevalue("real_stanza")
        if segmenter_name == "stanza"
        else RuleSentenceSegmenter()
    )
    pipeline = Pipeline.from_stages(
        analysis=TextAnalyzer(segmenter=segmenter, detector=ContextDetector()),
        normalization=TextNormalizer(NormalizationConfig(engine="custom_cascade"), tool=tool),
    )
    document = pipeline.process("Маса 5 кг. Це друге речення.", language="uk")
    assert document.text == "Маса п’ять кілограмів. Це друге речення."
    assert document.metadata["text_normalization"]["status"] == "success"
    assert len(document.metadata["text_analysis"]["sentences"]) == 2
