"""Exercise stress and eSpeak contracts without loading optional runtimes."""

from types import SimpleNamespace

import pytest

from tts_frontend.adapters.lilstressor import LilStressorAdapter
from tts_frontend.adapters.phonemizer_espeak import PhonemizerEspeakAdapter
from tts_frontend.phonemization import (
    G2PEngineRegistry,
    PhonemizationConfig,
    PhonemizationInput,
    PhonemizationTool,
)
from tts_frontend.stress import (
    StressEngineRegistry,
    StressMarkingConfig,
    StressMarkingInput,
    StressMarkingTool,
)


def stress_tool(adapter):
    registry = StressEngineRegistry()
    registry.register(adapter.engine_id, lambda: adapter)
    return StressMarkingTool(registry), StressMarkingConfig(engine=adapter.engine_id)


def g2p_tool(adapter, policy="preserve"):
    registry = G2PEngineRegistry()
    registry.register(adapter.engine_id, lambda: adapter)
    return PhonemizationTool(registry), PhonemizationConfig(
        engine=adapter.engine_id, stress_policy=policy
    )


def test_lil_preserves_existing_and_protected_text_and_maps_source(monkeypatch, tmp_path):
    adapter = LilStressorAdapter(tmp_path)
    calls = []

    class Model:
        def analyze(self, text, **kwargs):
            calls.append((text, kwargs))
            return {
                "words": [
                    {"start": 0, "end": 4, "surface": "мова", "stress_idx": 1, "confidence": 0.9},
                    {"start": 5, "end": 10, "surface": "слово", "stress_idx": 2, "confidence": 0.8},
                    {
                        "start": 12,
                        "end": 17,
                        "surface": "замок",
                        "stress_idx": 3,
                        "confidence": 0.7,
                    },
                ]
            }

    monkeypatch.setattr(adapter, "_load", lambda: Model())
    tool, config = stress_tool(adapter)
    result = tool.mark(
        StressMarkingInput("мова сло́во, замок", protected_ranges=[{"start": 12, "end": 17}]),
        config,
    )
    assert calls == [("мова слово, замок", {"strip_existing": False})]
    assert result.stressed_text == "мо́ва сло́во, замок"
    assert result.status == "success"
    assert [w["outcome"] for w in result.diagnostics["words"]] == ["marked"]
    assert result.stress_annotations[0]["vowel_offset"] == 1


def test_lil_threshold_abstention_and_bad_output(monkeypatch, tmp_path):
    adapter = LilStressorAdapter(tmp_path, min_confidence=0.95)
    model = SimpleNamespace(
        analyze=lambda *a, **kw: {
            "words": [{"start": 0, "end": 4, "surface": "мова", "stress_idx": 1, "confidence": 0.8}]
        }
    )
    monkeypatch.setattr(adapter, "_load", lambda: model)
    tool, config = stress_tool(adapter)
    result = tool.mark("мова", config)
    assert result.status == "partial" and result.stressed_text == "мова"
    assert result.warnings[-1].code == "LILSTRESSOR_ABSTAINED"
    model.analyze = lambda *a, **kw: {
        "words": [{"start": 0, "end": 4, "surface": "мова", "stress_idx": 0, "confidence": 0.8}]
    }
    result = tool.mark("мова", config)
    assert result.status == "failed" and result.warnings[-1].code == "INVALID_LILSTRESSOR_OUTPUT"


def test_lil_checks_local_model_before_loading(tmp_path):
    tool, config = stress_tool(LilStressorAdapter(tmp_path))
    result = tool.mark("мова", config)
    assert result.status == "failed" and result.warnings[-1].code == "MODEL_NOT_CACHED"
    (tmp_path / "model.onnx").write_bytes(b"wrong")
    result = tool.mark("мова", config)
    assert result.status == "failed" and result.warnings[-1].code == "MODEL_HASH_MISMATCH"


@pytest.mark.parametrize("value", [0, -1, True, 1.5])
def test_lil_rejects_invalid_threads(tmp_path, value):
    with pytest.raises(ValueError):
        LilStressorAdapter(tmp_path, threads=value)


@pytest.mark.parametrize("value", [-0.1, 1.1, float("nan"), True, "0.5"])
def test_lil_rejects_invalid_threshold(tmp_path, value):
    with pytest.raises(ValueError):
        LilStressorAdapter(tmp_path, min_confidence=value)


def fake_espeak(native, calls):
    adapter = PhonemizerEspeakAdapter(source_revision="fixture")

    def phonemize(text, **options):
        calls.append((text, options))
        return native

    adapter._runtime = (
        phonemize,
        lambda **kw: kw,
        {"phonemizer": "fixture", "espeak_ng": "1.52.0"},
    )
    return adapter


def test_espeak_verifies_native_stress_and_records_profile():
    calls = []
    adapter = fake_espeak("mˈoβa|slˈoβo.", calls)
    tool, config = g2p_tool(adapter)
    result = tool.process(PhonemizationInput("мо́ва сло́во.", context_language="uk"), config)
    assert result.status == "success"
    assert result.units[0].value == "mˈoβa slˈoβo."
    assert result.units[0].metadata["explicit_stress"] == "verified_native"
    assert calls[0][1]["language"] == "uk" and calls[0][1]["with_stress"]
    assert calls[0][1]["separator"]["word"] == "|"


def test_espeak_never_silently_replaces_conflicting_stress():
    calls = []
    tool, config = g2p_tool(fake_espeak("zamˈok.", calls))
    result = tool.process(PhonemizationInput("за́мок.", context_language="uk"), config)
    assert result.status == "partial"
    assert result.units[0].unit_type == "RAW_TEXT"
    assert result.warnings[-1].code == "EXPLICIT_STRESS_UNSUPPORTED"
    tool, config = g2p_tool(fake_espeak("zamˈok.", calls), "engine_native")
    result = tool.process(PhonemizationInput("за́мок.", context_language="uk"), config)
    assert result.status == "success"
    assert calls[-1][0] == "замок."
    assert "EXPLICIT_STRESS_IGNORED" in {w.code for w in result.warnings}


@pytest.mark.parametrize(
    "native,code",
    [
        ("mˈoβa|extra", "EXPLICIT_STRESS_UNVERIFIABLE"),
        ("mˈoˈβa", "EXPLICIT_STRESS_UNVERIFIABLE"),
        ("mˈoβ", "EXPLICIT_STRESS_UNVERIFIABLE"),
        ("(en)ˈwɜːd", "LANGUAGE_SWITCH_UNSUPPORTED"),
        ("", "INVALID_G2P_RESPONSE"),
    ],
)
def test_espeak_rejects_ambiguous_or_invalid_native_output(native, code):
    tool, config = g2p_tool(fake_espeak(native, []))
    result = tool.process(PhonemizationInput("мо́ва", context_language="uk"), config)
    assert result.status == "partial"
    assert result.warnings[-1].code == code


def test_espeak_accepts_structured_stress_without_changing_source():
    calls = []
    tool, config = g2p_tool(fake_espeak("mˈoβa", calls))
    result = tool.process(
        PhonemizationInput(
            "мова",
            context_language="uk",
            stress_annotations=[{"start": 0, "end": 4, "vowel_offset": 1, "surface": "мова"}],
        ),
        config,
    )
    assert result.status == "success" and result.units[0].source_end == 4
    assert calls[0][0] == "мо́ва"


def test_espeak_unsupported_graphemes_are_not_fabricated():
    calls = []
    adapter = fake_espeak("unused", calls)
    tool, config = g2p_tool(adapter)
    result = tool.process(PhonemizationInput("English", context_language="uk"), config)
    assert result.status == "partial" and not calls


def test_lil_context_fallback_for_undetermined_spans_is_conservative():
    from tts_frontend.stress.policy import eligible_words

    text = "мова слово «замок»"
    spans = [
        {"start": 0, "end": 4, "detected_language": "und", "context_language": "uk"},
        {"start": 5, "end": 10, "detected_language": "ru", "context_language": "uk"},
        {"start": 12, "end": 17, "detected_language": "und", "context_language": "uk"},
    ]
    data = StressMarkingInput(text, context_language="uk", language_spans=spans)
    assert list(eligible_words(data, StressMarkingConfig())) == [(0, 4)]
    assert (
        list(
            eligible_words(data, StressMarkingConfig(missing_language_annotations_policy="strict"))
        )
        == []
    )


def test_lil_uses_adjacent_context_without_modifying_it(monkeypatch, tmp_path):
    adapter = LilStressorAdapter(tmp_path)
    calls = []

    def analyze(text, **options):
        calls.append(text)
        return {
            "words": [
                {"start": 0, "end": 2, "surface": "до", "stress_idx": None, "confidence": 1.0},
                {"start": 3, "end": 8, "surface": "замку", "stress_idx": 4, "confidence": 0.8},
                {"start": 9, "end": 12, "surface": "під", "stress_idx": None, "confidence": 1.0},
            ]
        }

    monkeypatch.setattr(adapter, "_load", lambda: SimpleNamespace(analyze=analyze))
    tool, config = stress_tool(adapter)
    result = tool.mark(StressMarkingInput("замку", left_context="до", right_context="під"), config)
    assert calls == ["до замку під"]
    assert result.stressed_text == "замку́"
    assert result.stress_annotations[0]["vowel_offset"] == 4


def test_espeak_reports_unmatched_native_word_count():
    tool, config = g2p_tool(fake_espeak("mˈoβa", []))
    result = tool.process(PhonemizationInput("мова слово", context_language="uk"), config)
    assert result.status == "partial"
    assert result.warnings[-1].code == "G2P_WORD_ALIGNMENT_UNVERIFIABLE"
