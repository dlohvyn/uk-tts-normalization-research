"""Optional verification against separately prepared research repositories."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tts_frontend.adapters.nemo_uk import NemoUKAdapter
from tts_frontend.normalization import (
    EngineRegistry,
    NormalizationConfig,
    NormalizationInput,
    TextNormalizationTool,
)


def required_path(variable: str) -> Path:
    value = os.environ.get(variable)
    if not value:
        pytest.skip(f"Set {variable} to enable this integration check.")
    path = Path(value)
    assert path.exists(), f"Configured path does not exist: {path}"
    return path


def configured_tool(adapter: NemoUKAdapter):
    registry = EngineRegistry()
    registry.register(adapter.engine_id, lambda: adapter)
    return TextNormalizationTool(registry)


def test_real_rules_and_protected_source():
    python = required_path("TTS_FRONTEND_NEMO_PYTHON")
    cache = required_path("TTS_FRONTEND_NEMO_CACHE_DIR")
    with NemoUKAdapter(python) as adapter:
        tool = configured_tool(adapter)
        config = NormalizationConfig(
            engine=adapter.engine_id,
            engine_options={
                "runtime_config": {"mode": "rules", "device": "cpu", "cache_dir": str(cache)}
            },
        )
        result = tool.normalize("Вага 5 кг.", config)
        assert result.status == "success"
        assert result.normalized_text == "Вага п’ять кілограмів."
        assert result.offset_mapping is None
        assert result.metadata["runtime"]["grammar_fingerprint"]
        assert result.diagnostics["mode"] == "rules"
        assert any(d["status"] == "selected" for d in result.diagnostics["decisions"])
        ambiguity = tool.normalize("Я маю 2 книжки.", config)
        assert ambiguity.status == "partial"
        assert ambiguity.normalized_text == "Я маю 2 книжки."
        assert any(w.code == "NEMO_UK_ABSTAINED" for w in ambiguity.warnings)
        locked = tool.normalize(
            NormalizationInput("Код 42, кількість: 5.", protected_ranges=[{"start": 4, "end": 6}]),
            config,
        )
        assert locked.normalized_text == "Код 42, кількість: п’ять."
        assert locked.status == "success"
        assert locked.diagnostics["protected_spans"]
        print(
            "rules:",
            repr(result.normalized_text),
            "ambiguous:",
            repr(ambiguity.normalized_text),
            "protected:",
            repr(locked.normalized_text),
        )


@pytest.mark.parametrize(
    "mode,expected",
    [
        ("deterministic_routed", "Я маю два книжки."),
        ("hybrid_pll", "Я маю дві книжки."),
        ("hybrid_spacy_pll", "Я маю дві книжки."),
    ],
)
def test_real_runtime_modes(mode, expected):
    python = required_path("TTS_FRONTEND_NEMO_PYTHON")
    cache = required_path("TTS_FRONTEND_NEMO_CACHE_DIR")
    settings = {"mode": mode, "device": "cpu", "cache_dir": str(cache)}
    if mode.startswith("hybrid"):
        settings.update(
            semantic_head_path=str(required_path("TTS_FRONTEND_NEMO_SEMANTIC_HEAD")),
            optimization_profile="h2e",
        )
    with NemoUKAdapter(python) as adapter:
        tool = configured_tool(adapter)
        config = NormalizationConfig(
            engine=adapter.engine_id,
            engine_options={"runtime_config": settings, "timeout_seconds": 180},
        )
        result = tool.normalize("Я маю 2 книжки.", config)
        assert result.status in {"success", "partial"}
        assert result.diagnostics["mode"] == mode
        assert result.metadata["runtime"]["config"]["mode"] == mode
        assert result.normalized_text
        assert result.normalized_text == expected
        print(f"{mode}: {result.normalized_text!r}, {result.status}")


def test_real_three_stage_pipeline():
    python = required_path("TTS_FRONTEND_NEMO_PYTHON")
    cache = required_path("TTS_FRONTEND_NEMO_CACHE_DIR")
    stress = required_path("TTS_FRONTEND_STRESS_REPO")
    g2p = required_path("TTS_FRONTEND_G2P_REPO")
    example = Path(__file__).resolve().parents[2] / "examples/nemo_uk_pipeline.py"
    completed = subprocess.run(
        [
            sys.executable,
            str(example),
            "Вага 5 кг.",
            "--nemo-python",
            str(python),
            "--cache-dir",
            str(cache),
            "--stress-repo",
            str(stress),
            "--g2p-repo",
            str(g2p),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=240,
    )
    document = json.loads(completed.stdout)
    assert document["original_text"] == "Вага 5 кг."
    assert document["normalization"]["normalized_text"] == "Вага п’ять кілограмів."
    assert document["normalization"]["status"] == "success"
    assert document["text"] == "Вага п’ять кілогра́мів."
    assert document["stress"]["status"] == "success"
    assert document["phonemization"]["status"] == "success"
    assert [u["value"] for u in document["phonemization"]["units"]] == ["vɑɦɑ pjɑtʲ kʲiɫoɦr'ɑmʲiw."]
    assert document["phonemization"]["units"][0]["source_end"] == len(document["text"])
    print(
        "pipeline:",
        document["normalization"]["normalized_text"],
        "→",
        document["text"],
        "→",
        document["phonemization"]["units"][0]["value"],
    )
