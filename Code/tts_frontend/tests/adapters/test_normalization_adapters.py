"""Check independent methods and trace handling without loading model weights."""

from dataclasses import dataclass
from pathlib import Path

from tts_frontend.adapters import gemma_uk, lilnormalizer
from tts_frontend.adapters.rule_based import RuleBasedAdapter
from tts_frontend.normalization import (
    EngineRegistry,
    NormalizationConfig,
    NormalizationInput,
    TextNormalizationTool,
)


def tool_for(adapter):
    registry = EngineRegistry()
    registry.register(adapter.engine_id, lambda: adapter)
    return TextNormalizationTool(registry), NormalizationConfig(engine=adapter.engine_id)


@dataclass
class Trace:
    start: int
    end: int
    original: str
    replacement: str
    status: str = "resolved"
    reason: str | None = None


@dataclass
class CoreResult:
    text: str
    trace: list[Trace]


def test_rule_based_preserves_protected_span_and_verified_coordinates(monkeypatch):
    adapter = RuleBasedAdapter()
    monkeypatch.setattr(
        adapter,
        "_execute",
        lambda source, settings: CoreResult("Маса п’ять кг", [Trace(5, 6, "5", "п’ять")]),
    )
    tool, config = tool_for(adapter)
    result = tool.normalize(
        NormalizationInput(
            "Маса 5 кг", language_spans=[{"start": 0, "end": 9, "detected_language": "uk"}]
        ),
        config,
    )
    assert result.normalized_text == "Маса п’ять кг"
    assert result.language_spans[0]["end"] == len(result.normalized_text)
    assert result.spans[0]["output_start"] == 5
    locked = tool.normalize(
        NormalizationInput(
            "Маса 5 кг",
            annotations=[
                {"start": 5, "end": 6, "kind": "protected", "surface": "5", "required": True}
            ],
        ),
        config,
    )
    assert locked.normalized_text == "Маса 5 кг" and locked.annotations[0]["surface"] == "5"
    assert locked.spans[0]["status"] == "protected"


def test_rule_based_detects_unresolved_and_corrupt_native_trace(monkeypatch):
    adapter = RuleBasedAdapter()
    tool, config = tool_for(adapter)
    monkeypatch.setattr(
        adapter,
        "_execute",
        lambda source, settings: CoreResult(
            "Маса 5", [Trace(5, 6, "5", "5", "unresolved", "ambiguous")]
        ),
    )
    assert tool.normalize("Маса 5", config).status == "partial"
    monkeypatch.setattr(
        adapter,
        "_execute",
        lambda source, settings: CoreResult("corrupt", [Trace(5, 6, "5", "п’ять")]),
    )
    result = tool.normalize(
        NormalizationInput("Маса 5", protected_ranges=[{"start": 5, "end": 6}]), config
    )
    assert result.status == "failed" and result.warnings[0].code == "INVALID_CORE_TRACE"


def test_lil_native_spans_keep_annotations_and_protected_input(monkeypatch, tmp_path):
    class Model:
        def analyze(self, text):
            return {
                "output": "Маса п'ять кг",
                "spans": [
                    {
                        "start": 5,
                        "end": 6,
                        "raw": "5",
                        "norm": "п'ять",
                        "semiotic_class": "CARDINAL",
                    }
                ],
            }

    monkeypatch.setattr(lilnormalizer, "_load", lambda *_: (Model(), {"version": "fixture"}))
    tool, config = tool_for(lilnormalizer.LilNormalizerAdapter(tmp_path))
    result = tool.normalize(
        NormalizationInput(
            "Маса 5 кг", language_spans=[{"start": 0, "end": 9, "detected_language": "uk"}]
        ),
        config,
    )
    assert result.normalized_text == "Маса п'ять кг"
    assert result.language_spans[0]["end"] == len(result.normalized_text)
    assert result.spans[0]["semiotic_class"] == "CARDINAL"
    assert result.offset_mapping is not None
    protected = tool.normalize(
        NormalizationInput("Маса 5 кг", protected_ranges=[{"start": 5, "end": 6}]), config
    )
    assert protected.normalized_text == "Маса 5 кг" and protected.spans[0]["status"] == "protected"


def test_lil_deletion_is_explicit_and_required_annotation_cannot_be_lost(monkeypatch, tmp_path):
    class Model:
        def analyze(self, text):
            return {
                "output": "Привіт!",
                "spans": [
                    {"start": 7, "end": 9, "raw": " 😊", "norm": "", "semiotic_class": "EMOJI"}
                ],
            }

    monkeypatch.setattr(lilnormalizer, "_load", lambda *_: (Model(), {}))
    tool, config = tool_for(lilnormalizer.LilNormalizerAdapter(tmp_path))
    result = tool.normalize("Привіт! 😊", config)
    assert result.status == "partial" and result.normalized_text == "Привіт!"
    assert result.warnings[0].code == "LIL_DELETION"
    assert result.offset_mapping["segments"][-1]["source_range"] == [0, 7]
    annotated = tool.normalize(
        NormalizationInput(
            "Привіт! 😊",
            annotations=[{"start": 8, "end": 9, "kind": "pronunciation", "required": True}],
        ),
        config,
    )
    assert annotated.status == "failed"
    assert any(w.code == "OUTPUT_ANNOTATIONS_LOST" for w in annotated.warnings)


def test_lil_rejects_wrong_artifact(tmp_path):
    (tmp_path / "config.json").write_text("{}")
    tool, config = tool_for(lilnormalizer.LilNormalizerAdapter(tmp_path))
    result = tool.normalize("5", config)
    assert result.status == "failed" and result.warnings[0].code == "MODEL_HASH_MISMATCH"


def test_gemma_routes_digits_before_loading_and_spaces_before_generation(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(
        gemma_uk,
        "_load_preprocessing",
        lambda _: (
            lambda text: (True, "нуль нуль сім") if text == "007" else (False, None),
            lambda text: text.replace("10000000000", "10 000 000 000"),
        ),
    )

    class FakeModel:
        def close(self):
            calls.append("close")

    def load(*args):
        calls.append("load")
        return FakeModel(), {}, {}

    def generate(model, bias, text, limit, metadata):
        calls.append(text)
        return "десять мільярдів"

    monkeypatch.setattr(gemma_uk, "_load", load)
    monkeypatch.setattr(gemma_uk, "_generate", generate)
    adapter = gemma_uk.GemmaUKAdapter(tmp_path, tmp_path / "model-f16.gguf")
    tool, config = tool_for(adapter)
    routed = tool.normalize(" 007 ", config)
    assert routed.normalized_text == " нуль нуль сім "
    assert routed.metadata["preprocessing"]["digit_router"] is True and calls == []
    result = tool.normalize("Борг 10000000000 грн", config)
    # This test simulates a non-routed long quantity, so it reaches the spacing function.
    assert result.normalized_text == "десять мільярдів"
    assert calls == ["load", "Борг 10 000 000 000 грн"]
    assert result.metadata["preprocessing"]["preprocessed_text"] == "Борг 10 000 000 000 грн"
    protected = tool.normalize(
        NormalizationInput("007", protected_ranges=[{"start": 0, "end": 3}]), config
    )
    assert protected.status == "failed" and any(
        w.code == "PROTECTION_UNSUPPORTED" for w in protected.warnings
    )
    adapter.close()
    assert calls[-1] == "close"


def test_gemma_rejects_wrong_preprocessing_file(tmp_path: Path):
    (tmp_path / "digit_router.py").write_text(
        "raise AssertionError('Do not execute unverified code.')\n"
    )
    tool, config = tool_for(gemma_uk.GemmaUKAdapter(tmp_path))
    result = tool.normalize("007", config)
    assert result.status == "failed" and result.warnings[0].code == "GEMMA_PREPROCESSING_MISMATCH"
