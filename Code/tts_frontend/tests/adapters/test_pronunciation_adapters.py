"""Verify pronunciation contracts with injected backend implementations."""

import sys
from types import SimpleNamespace

from tts_frontend.adapters import ukrainian_word_stress as stress_module
from tts_frontend.adapters.ukrainian_phonemizer import UkrainianPhonemizerAdapter
from tts_frontend.phonemization import G2PEngineRegistry, PhonemizationConfig, PhonemizationTool
from tts_frontend.stress import StressEngineRegistry, StressMarkingConfig, StressMarkingTool


def test_dictionary_selected_and_preserves_existing_and_ambiguous_marks(monkeypatch):
    calls = []

    class Stressifier:
        def __init__(self, **options):
            assert options == {
                "disambiguation": "dictionary",
                "on_ambiguity": "skip",
                "stress_symbol": "\u0301",
            }

        def __call__(self, text):
            calls.append(text)
            return {"мова": "мо́ва", "замок": "замок", "слово": "сло́во́"}.get(text, text)

    monkeypatch.setitem(
        sys.modules,
        "ukrainian_word_stress",
        SimpleNamespace(
            Stressifier=Stressifier,
            Disambiguation=SimpleNamespace(Dictionary="dictionary"),
            OnAmbiguity=SimpleNamespace(Skip="skip"),
            StressSymbol=SimpleNamespace(CombiningAcuteAccent="\u0301"),
            __version__="fixture",
        ),
    )
    monkeypatch.setattr(stress_module, "version", lambda name: "fixture")
    registry = StressEngineRegistry()
    registry.register(
        stress_module.UkrainianWordStressAdapter.engine_id, stress_module.UkrainianWordStressAdapter
    )
    tool = StressMarkingTool(registry)
    result = tool.mark(
        "мова замок сло́ва слово", StressMarkingConfig(engine="ukrainian_word_stress")
    )
    assert result.status == "success"
    assert result.stressed_text == "мо́ва замок сло́ва слово"
    assert calls == ["мова", "замок", "слово"]
    assert result.diagnostics == {"words_examined": 3, "words_marked": 1, "words_unchanged": 2}
    assert "MULTIPLE_MARKS_SKIPPED" in {w.code for w in result.warnings}


def test_g2p_uses_external_callable_and_keeps_explicit_stress():
    calls = []

    def phonemize(text):
        calls.append(text)
        return "m'ovɑ"

    registry = G2PEngineRegistry()
    registry.register(
        UkrainianPhonemizerAdapter.engine_id,
        lambda: UkrainianPhonemizerAdapter(phonemize, revision="fixture"),
    )
    tool = PhonemizationTool(registry)
    config = PhonemizationConfig(engine=UkrainianPhonemizerAdapter.engine_id)
    result = tool.phonemize("мо́ва", language="uk", config=config)
    assert result.status == "success"
    assert calls == ["мо́ва"]
    assert result.units[0].value == "m'ovɑ"
    assert result.units[0].metadata["revision"] == "fixture"
    assert result.units[0].source_end == len("мо́ва")
    unsupported = tool.phonemize("ма́ю", language="uk", config=config)
    assert unsupported.status == "partial"
    assert "EXPLICIT_STRESS_UNSUPPORTED" in {w.code for w in unsupported.warnings}
    assert unsupported.units[0].unit_type == "RAW_TEXT"
    assert calls == ["мо́ва"]


def test_g2p_rejects_lost_explicit_stress():
    registry = G2PEngineRegistry()
    registry.register(
        UkrainianPhonemizerAdapter.engine_id,
        lambda: UkrainianPhonemizerAdapter(lambda text: "movɑ"),
    )
    tool = PhonemizationTool(registry)
    result = tool.phonemize("мо́ва", language="uk", engine=UkrainianPhonemizerAdapter.engine_id)
    assert result.status == "partial"
    assert "EXPLICIT_STRESS_UNSUPPORTED" in {w.code for w in result.warnings}
