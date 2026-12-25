"""Verify that real stage orchestration accepts externally provided engines."""

from dataclasses import replace

import pytest

from tts_frontend import Pipeline
from tts_frontend.adapters import DocumentAdapter
from tts_frontend.analysis import RuleSentenceSegmenter, TextAnalyzer
from tts_frontend.normalization import (
    EngineCapabilities,
    EngineRegistry,
    NormalizationConfig,
    NormalizationConfigError,
    NormalizationResult,
    TextNormalizationTool,
    TextNormalizer,
    default_registry,
)
from tts_frontend.phonemization import (
    G2PEngineCapabilities,
    G2PEngineRegistry,
    PhonemizationConfig,
    PhonemizationResult,
    PhonemizationTool,
    Phonemizer,
    PhoneticUnit,
    default_g2p_registry,
)
from tts_frontend.preprocessing import InputPreprocessor
from tts_frontend.stress import (
    StressEngineCapabilities,
    StressEngineRegistry,
    StressMarker,
    StressMarkingConfig,
    StressMarkingResult,
    StressMarkingTool,
    default_stress_registry,
)


class ExternalNormalizer:
    capabilities = EngineCapabilities(
        version="fixture",
        languages=frozenset({"uk"}),
        granularity=frozenset({"segment", "sentence"}),
        profiles=frozenset({"natural_tts"}),
    )

    def __init__(self, engine_id, answer):
        self.engine_id = engine_id
        self.answer = answer

    def normalize(self, data, config):
        return NormalizationResult(data.text, self.answer, self.engine_id, "success")


class ExternalStressor:
    engine_id = "external-stress"
    capabilities = StressEngineCapabilities("fixture", frozenset({"uk"}), preserves_existing=True)

    def mark(self, data, config):
        return StressMarkingResult(
            data.text, data.text.replace("двадцять", "два́дцять"), self.engine_id, "success"
        )


class ExternalG2P:
    engine_id = "external-g2p"
    capabilities = G2PEngineCapabilities(
        frozenset({"uk"}), "ipa", "fixture", supports_explicit_stress=True
    )

    def available(self, language, config):
        return language == "uk"

    def phonemize(self, data, config):
        unit = PhoneticUnit(
            0,
            len(data.text),
            "ˈdʋɑd͡tsʲɑtʲ",
            "PHONEMES",
            data.context_language,
            "ipa",
            self.engine_id,
            metadata={"profile": "fixture"},
        )
        return PhonemizationResult(data.text, [unit], self.engine_id, "success")


def test_default_registries_have_only_a_neutral_adapter():
    assert default_registry().list_engines() == ("identity",)
    assert default_stress_registry().list_engines() == ("identity",)
    assert default_g2p_registry().list_engines() == ("identity",)
    assert Pipeline.from_stages().process("25").text == "25"


def test_engine_registration_is_lazy_and_methods_are_interchangeable():
    created = []
    registry = EngineRegistry()

    def factory(name, output):
        created.append(name)
        return ExternalNormalizer(name, output)

    registry.register("method-a", lambda: factory("method-a", "двадцять"))
    registry.register("method-b", lambda: factory("method-b", "двадцять п’ять"))
    tool = TextNormalizationTool(registry)
    assert created == []
    assert (
        tool.normalize("25", NormalizationConfig(engine="method-a")).normalized_text == "двадцять"
    )
    assert created == ["method-a"]
    assert (
        tool.normalize("25", NormalizationConfig(engine="method-a")).normalized_text == "двадцять"
    )
    assert (
        tool.normalize("25", NormalizationConfig(engine="method-b")).normalized_text
        == "двадцять п’ять"
    )
    assert created == ["method-a", "method-b"]
    with pytest.raises(NormalizationConfigError, match="Unknown"):
        tool.normalize("25", NormalizationConfig(engine="nemo-uk"))


def test_complete_pipeline_with_three_caller_supplied_engines():
    normalizers = EngineRegistry()
    normalizers.register("external-tn", lambda: ExternalNormalizer("external-tn", "двадцять"))
    stressors = StressEngineRegistry()
    stressors.register(ExternalStressor.engine_id, ExternalStressor)
    g2p = G2PEngineRegistry()
    g2p.register(ExternalG2P.engine_id, ExternalG2P)

    pipeline = Pipeline.from_stages(
        preprocessing=InputPreprocessor(),
        normalization=TextNormalizer(
            NormalizationConfig(engine="external-tn"), tool=TextNormalizationTool(normalizers)
        ),
        stress_marking=StressMarker(
            StressMarkingConfig(engine=ExternalStressor.engine_id),
            tool=StressMarkingTool(stressors),
        ),
        phonemization=Phonemizer(
            PhonemizationConfig(engine=ExternalG2P.engine_id), tool=PhonemizationTool(g2p)
        ),
    )
    document = pipeline.process("20", language="uk")
    assert document.original_text == "20"
    assert document.text == "два́дцять"
    assert document.metadata["text_normalization"]["normalized_text"] == "двадцять"
    assert document.metadata["stress_marking"]["status"] == "success"
    state = document.metadata["phonemization"]
    assert state["status"] == "success"
    assert state["units"][0]["value"] == "ˈdʋɑd͡tsʲɑtʲ"
    assert state["units"][0]["source_end"] == len(document.text)


def test_automatic_g2p_routing_never_assumes_a_backend():
    tool = PhonemizationTool(G2PEngineRegistry())
    result = tool.phonemize("Привіт", config=PhonemizationConfig(engine="auto"))
    assert result.status == "partial"
    assert result.units[0].unit_type == "RAW_TEXT"
    assert "NO_ENGINE_ROUTE" in {warning.code for warning in result.warnings}
    strict = tool.phonemize(
        "Привіт", config=PhonemizationConfig(engine="auto", unsupported_language_policy="strict")
    )
    assert strict.status == "failed"


def test_analyzer_requires_selected_language_component():
    with pytest.raises(ValueError, match="exactly one"):
        TextAnalyzer(segmenter=RuleSentenceSegmenter())
    with pytest.raises(TypeError):
        TextAnalyzer()


def test_stage_order_and_document_adapter():
    calls = []

    def stage(name):
        return DocumentAdapter(lambda document: (calls.append(name), document)[1])

    pipeline = Pipeline.from_stages(
        postprocessing=stage("post"), normalization=stage("tn"), analysis=stage("analysis")
    )
    assert pipeline.process("input").text == "input"
    assert calls == ["analysis", "tn", "post"]


def test_invalid_processor_return_is_rejected():
    with pytest.raises(TypeError, match="TextDocument"):
        Pipeline([DocumentAdapter(lambda document: document.text)]).process("input")
    with pytest.raises(ValueError, match="original text"):
        Pipeline(
            [DocumentAdapter(lambda document: replace(document, original_text="wrong"))]
        ).process("input")


def test_auto_route_uses_only_the_registered_requested_engine():
    registry = G2PEngineRegistry()
    registry.register(ExternalG2P.engine_id, ExternalG2P)
    tool = PhonemizationTool(registry)
    config = PhonemizationConfig(engine="auto", language_engines={"uk": ExternalG2P.engine_id})
    result = tool.phonemize("два́дцять", language="uk", config=config)
    assert result.status == "success"
    assert result.engine_id == ExternalG2P.engine_id
    assert result.units[0].value == "ˈdʋɑd͡tsʲɑtʲ"
    unsupported = tool.phonemize("English", language="en", config=config)
    assert unsupported.status == "partial"
    assert "NO_ENGINE_ROUTE" in {warning.code for warning in unsupported.warnings}


def test_analyzer_runs_the_supplied_segmenter_without_an_implicit_method():
    calls = []

    class Segmenter:
        method = "external-segmenter"

        def segment(self, text, block, protected):
            calls.append(block)
            return [block]

    class Detector:
        method = "external-detector"

        def rank(self, texts):
            return [[("uk", 0.99)] for _ in texts]

    analyzer = TextAnalyzer(segmenter=Segmenter(), detector=Detector())
    result = Pipeline.from_stages(analysis=analyzer).process("Перше. Друге.", language="uk")
    assert calls == [(0, len(result.text))]
    analysis = result.metadata["text_analysis"]
    assert analysis["segmenter"] == "external-segmenter"
    assert analysis["language_detector"] == "external-detector"
    assert len(analysis["sentences"]) == 1
