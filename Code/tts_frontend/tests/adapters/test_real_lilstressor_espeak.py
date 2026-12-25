"""Opt-in tests of the pinned source checkouts, ONNX model and eSpeak NG."""

import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tts_frontend.adapters.lilstressor import CODE_REVISION as LIL_REVISION
from tts_frontend.adapters.lilstressor import LilStressorAdapter
from tts_frontend.adapters.phonemizer_espeak import CODE_REVISION as ESPEAK_REVISION
from tts_frontend.adapters.phonemizer_espeak import PhonemizerEspeakAdapter
from tts_frontend.phonemization import G2PEngineRegistry, PhonemizationConfig, PhonemizationTool
from tts_frontend.stress import StressEngineRegistry, StressMarkingConfig, StressMarkingTool


def required_path(variable):
    value = os.environ.get(variable)
    if not value:
        pytest.skip(f"Set {variable} to enable this integration check.")
    path = Path(value).resolve()
    assert path.exists(), f"Configured path does not exist: {path}"
    return path


def checkout(monkeypatch, variable, revision, module):
    path = required_path(variable)
    actual = subprocess.check_output(
        ["git", "-C", str(path), "rev-parse", "HEAD"], text=True
    ).strip()
    assert actual == revision
    monkeypatch.syspath_prepend(str(path))
    imported = importlib.import_module(module)
    assert Path(imported.__file__).resolve().is_relative_to(path)
    return path


def test_real_lilstressor_onnx(monkeypatch):
    model = required_path("TTS_FRONTEND_LILSTRESSOR_MODEL")
    checkout(monkeypatch, "TTS_FRONTEND_LILSTRESSOR_REPO", LIL_REVISION, "lilstressor")
    registry = StressEngineRegistry()
    registry.register(LilStressorAdapter.engine_id, lambda: LilStressorAdapter(model))
    tool = StressMarkingTool(registry)
    config = StressMarkingConfig(engine=LilStressorAdapter.engine_id)
    result = tool.mark("Вони підійшли до високих стін старого замку.", config)
    assert result.status == "success"
    assert result.stressed_text == "Вони́ підійшли́ до висо́ких стін старо́го за́мку."
    assert result.metadata["provider"] == "CPUExecutionProvider"
    assert result.diagnostics["words_marked"] == 5
    protected = tool.mark("мо́ва слово замок", config)
    assert protected.stressed_text.startswith("мо́ва сло́во")
    print("LilStressor:", result.stressed_text)


def test_real_phonemizer_espeak(monkeypatch):
    checkout(monkeypatch, "TTS_FRONTEND_PHONEMIZER_REPO", ESPEAK_REVISION, "phonemizer")
    registry = G2PEngineRegistry()
    registry.register(PhonemizerEspeakAdapter.engine_id, PhonemizerEspeakAdapter)
    tool = PhonemizationTool(registry)
    config = PhonemizationConfig(engine=PhonemizerEspeakAdapter.engine_id)
    result = tool.phonemize("мо́ва і сло́во.", language="uk", config=config)
    assert result.status == "success"
    assert result.units[0].value == "mˈoβa ˈiː slˈoβo."
    assert result.units[0].metadata["espeak_ng"]
    conflict = tool.phonemize("за́мок.", language="uk", config=config)
    assert conflict.status == "partial"
    assert conflict.warnings[-1].code == "EXPLICIT_STRESS_UNSUPPORTED"
    print("eSpeak NG:", result.units[0].value, "conflict:", conflict.warnings[-1].code)


@pytest.mark.parametrize("stress", ["lilstressor_uk", "ukrainian_word_stress"])
@pytest.mark.parametrize("g2p", ["phonemizer_espeak_uk", "ukrainian_phonemizer"])
def test_real_switchable_pipeline(stress, g2p):
    methods = required_path("TTS_FRONTEND_METHODS_ROOT")
    model = required_path("TTS_FRONTEND_LILSTRESSOR_MODEL")
    example = Path(__file__).resolve().parents[2] / "examples/pronunciation_pipeline.py"
    completed = subprocess.run(
        [
            sys.executable,
            str(example),
            "Мова і слово.",
            "--methods",
            str(methods),
            "--model-cache",
            str(model.parent),
            "--normalizer",
            "rule_based",
            "--stress",
            stress,
            "--g2p",
            g2p,
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=90,
    )
    result = json.loads(completed.stdout)
    assert result["normalization"]["status"] == "success"
    assert result["stress"]["status"] == "success"
    assert result["phonemization"]["status"] == "success"
    assert result["phonemization"]["units"][0]["engine_id"] == g2p
    print(stress, g2p, result["text"], result["phonemization"]["units"][0]["value"])
