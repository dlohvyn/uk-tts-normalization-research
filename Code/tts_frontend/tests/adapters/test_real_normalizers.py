"""Integration checks against the pinned independent normalizers and real weights."""

import os
from pathlib import Path

import pytest

from tts_frontend import Pipeline
from tts_frontend.analysis import RuleSentenceSegmenter, TextAnalyzer
from tts_frontend.normalization import (
    NormalizationConfig,
    NormalizationInput,
    TextNormalizationTool,
    TextNormalizer,
)
from tts_frontend.preprocessing import InputPreprocessor


def require_path(variable: str) -> Path:
    value = os.environ.get(variable)
    if not value:
        pytest.skip(f"Set {variable} to enable real normalizer integration checks.")
    path = Path(value)
    assert path.exists(), f"Configured path missing: {path}"
    return path


@pytest.fixture(scope="module")
def real_registry():
    import sys
    from importlib.util import module_from_spec, spec_from_file_location

    methods = require_path("TTS_FRONTEND_METHODS_ROOT")
    cache = require_path("TTS_FRONTEND_MODEL_CACHE")
    examples = Path(__file__).resolve().parents[2] / "examples"
    sys.path.insert(0, str(examples))
    spec = spec_from_file_location(
        "_normalization_pipeline_example", examples / "normalization_pipeline.py"
    )
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    registry = module.create_registry(methods, cache)
    yield registry
    adapter = registry.resolve("gemma_uk")
    adapter.close()
    sys.path.remove(str(examples))


class ContextDetector:
    method = "fixture"

    def rank(self, texts):
        return [[] for _ in texts]


@pytest.mark.parametrize(
    "engine,weight,contextual,expected_status",
    [
        ("rule_based", "Вага п’ять кілограмів.", "Я маю 2 книжки.", "partial"),
        ("lilnormalizer_uk", "Вага п'ять кілограмів.", "Я маю дві книжки.", "success"),
        ("gemma_uk", "Вага п'ять кілограмів.", "Я маю дві книжки.", "success"),
    ],
)
def test_real_engines_with_same_registry_and_pipeline(
    real_registry, engine, weight, contextual, expected_status
):
    tool = TextNormalizationTool(real_registry)
    config = NormalizationConfig(
        engine=engine,
        engine_options={"device": "cpu", "threads": 1} if engine == "gemma_uk" else {},
    )
    direct = tool.normalize("Вага 5 кг.", config)
    assert direct.status == "success" and direct.normalized_text == weight
    pipeline = Pipeline.from_stages(
        preprocessing=InputPreprocessor(),
        analysis=TextAnalyzer(segmenter=RuleSentenceSegmenter(), detector=ContextDetector()),
        normalization=TextNormalizer(config, tool=tool),
    )
    document = pipeline.process("Вага 5 кг. Я маю 2 книжки.", language="uk")
    assert document.text == weight + " " + contextual
    assert document.metadata["text_normalization"]["status"] == expected_status
    print(f"{engine}: {document.text!r}, {expected_status}")


def test_real_native_span_protection_and_lil_deletion(real_registry):
    tool = TextNormalizationTool(real_registry)
    protected = NormalizationInput(
        "Код 42, кількість: 5.", protected_ranges=[{"start": 4, "end": 6}]
    )
    for engine in ("rule_based", "lilnormalizer_uk"):
        result = tool.normalize(protected, NormalizationConfig(engine=engine))
        assert result.normalized_text.startswith("Код 42,")
        assert result.offset_mapping is not None
    deleted = tool.normalize("Привіт! 😊", NormalizationConfig(engine="lilnormalizer_uk"))
    assert deleted.normalized_text == "Привіт!" and deleted.status == "partial"
    assert "LIL_DELETION" in {w.code for w in deleted.warnings}


def test_real_digit_router_and_numeric_spacing(real_registry):
    tool = TextNormalizationTool(real_registry)
    for engine in ("rule_based", "lilnormalizer_uk", "gemma_uk"):
        config = NormalizationConfig(
            engine=engine,
            engine_options={"device": "cpu", "threads": 1} if engine == "gemma_uk" else {},
        )
        result = tool.normalize("000000", config)
        assert result.status in ("success", "partial")
        print(f"digits {engine}: {result.normalized_text!r}, {result.status}")
        if engine == "gemma_uk":
            assert result.normalized_text == "нуль нуль нуль нуль нуль нуль"
            assert result.metadata["preprocessing"]["digit_router"] is True
    result = tool.normalize(
        "Борг сягнув 2625414042726 гривень.",
        NormalizationConfig(engine="gemma_uk", engine_options={"device": "cpu", "threads": 1}),
    )
    assert result.status in ("success", "partial")
    assert (
        result.metadata["preprocessing"]["preprocessed_text"]
        == "Борг сягнув 2 625 414 042 726 гривень."
    )
    print("Gemma quantity:", repr(result.normalized_text), result.status)


@pytest.mark.parametrize(
    "engine,normalized",
    [
        ("rule_based", "Вага п’ять кілограмів."),
        ("lilnormalizer_uk", "Вага п'ять кілограмів."),
        ("gemma_uk", "Вага п'ять кілограмів."),
    ],
)
def test_normalizers_with_real_stress_and_g2p(engine, normalized):
    import json
    import subprocess
    import sys

    methods = require_path("TTS_FRONTEND_METHODS_ROOT")
    cache = require_path("TTS_FRONTEND_MODEL_CACHE")
    require_path("TTS_FRONTEND_STRESS_REPO")
    require_path("TTS_FRONTEND_G2P_REPO")
    example = Path(__file__).resolve().parents[2] / "examples/normalization_pipeline.py"
    result = subprocess.run(
        [
            sys.executable,
            str(example),
            "Вага 5 кг.",
            "--engine",
            engine,
            "--methods",
            str(methods),
            "--model-cache",
            str(cache),
            "--stress",
            "--g2p",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    document = json.loads(result.stdout)
    assert document["normalization"]["normalized_text"] == normalized
    assert document["text"] == normalized.replace("кілограмів", "кілогра́мів")
    assert document["stress"]["status"] == "success"
    assert document["phonemization"]["status"] == "success"
    assert document["phonemization"]["units"][0]["value"] == "vɑɦɑ pjɑtʲ kʲiɫoɦr'ɑmʲiw."
