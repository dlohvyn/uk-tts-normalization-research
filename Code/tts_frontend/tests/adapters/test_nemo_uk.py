"""Protocol, lifecycle and abstention checks without requiring native NeMo."""

import sys
from dataclasses import replace

import pytest

from tts_frontend import Pipeline
from tts_frontend.adapters import nemo_uk
from tts_frontend.normalization import (
    EngineRegistry,
    NormalizationConfig,
    NormalizationConfigError,
    NormalizationInput,
    TextNormalizationTool,
    TextNormalizer,
)


def make_tool(adapter):
    registry = EngineRegistry()
    registry.register(adapter.engine_id, lambda: adapter)
    return TextNormalizationTool(registry)


def test_default_registry_does_not_select_nemo(monkeypatch):
    monkeypatch.delenv("TTS_FRONTEND_NEMO_PYTHON", raising=False)
    with nemo_uk.NemoUKAdapter() as adapter:
        tool = make_tool(adapter)
        config = NormalizationConfig(engine=adapter.engine_id)
        assert tool.registry.describe_engine(adapter.engine_id).max_input_length == 4096
        with pytest.raises(NormalizationConfigError, match="interpreter"):
            tool.normalize("Маса 5 кг.", config)
        assert TextNormalizationTool().registry.list_engines() == ("identity",)
        with pytest.raises(NormalizationConfigError, match="JSON serializable"):
            tool.normalize(
                "5", replace(config, engine_options={"runtime_config": {"nan": float("nan")}})
            )


@pytest.fixture
def fake_worker(tmp_path, monkeypatch):
    monkeypatch.setattr(nemo_uk, "__file__", str(tmp_path / "nemo_uk.py"))
    (tmp_path / "_nemo_uk_worker.py").write_text(
        """import json, sys, time
settings = json.loads(sys.stdin.readline())
print(json.dumps({"runtime": settings}), flush=True)
for i, line in enumerate(sys.stdin, 1):
    data = json.loads(line)
    text = data["text"]
    if text == "exit":
        sys.exit(1)
    if text == "timeout":
        time.sleep(10)
    if text == "invalid":
        print("not-json", flush=True)
        continue
    if text == "abstain":
        reply = {"text": text, "diagnostics": {"decisions": [{"status": "abstained", "reason": "ambiguous_interpretation", "span": {"start": 0, "end": len(text)}}]}}
    else:
        reply = {"text": f"{i} " + (text if data["protected_spans"] else text.replace("5", "п’ять")), "diagnostics": {"decisions": [], "locks": data["protected_spans"]}}
    print(json.dumps(reply), flush=True)
""",
        encoding="utf-8",
    )


def test_worker_reuse_reconfiguration_restart_and_close(fake_worker):
    with nemo_uk.NemoUKAdapter(sys.executable) as adapter:
        tool = make_tool(adapter)
        config = NormalizationConfig(engine=adapter.engine_id)
        pipeline = Pipeline.from_stages(normalization=TextNormalizer(config, tool=tool))
        assert pipeline.process("Є 5.", language="uk").text == "1 Є п’ять."
        data = NormalizationInput("🙂 5", protected_ranges=[{"start": 2, "end": 3}])
        locked = tool.normalize(data, config)
        assert locked.normalized_text == "2 🙂 5"
        assert locked.diagnostics["locks"] == [{"start": 2, "end": 3, "surface": "5"}]
        previous = adapter._worker.process
        new_config = replace(config, engine_options={"runtime_config": {"mode": "rules"}})
        result = tool.normalize("5", new_config)
        assert result.normalized_text == "1 п’ять"
        assert result.metadata["runtime"]["runtime_config"] == {
            "mode": "rules",
            "local_files_only": True,
        }
        assert previous.poll() is not None
        failed = tool.normalize("exit", new_config)
        assert failed.status == "failed" and failed.warnings[0].code == "NEMO_UK_WORKER_FAILED"
        assert tool.normalize("5", new_config).normalized_text == "1 п’ять"
        process = adapter._worker.process
    assert process.poll() is not None


def test_abstention_and_protection_are_distinct(fake_worker):
    with nemo_uk.NemoUKAdapter(sys.executable) as adapter:
        tool = make_tool(adapter)
        config = NormalizationConfig(engine=adapter.engine_id)
        result = tool.normalize("abstain", config)
        assert result.status == "partial"
        assert result.normalized_text == "abstain"
        assert result.warnings[0].code == "NEMO_UK_ABSTAINED"
        assert result.warnings[0].input_range == (0, 7)
        assert result.offset_mapping is not None
        locked = NormalizationInput("42", protected_ranges=[{"start": 0, "end": 2}])
        result = tool.normalize(
            locked,
            replace(config, engine_options={"runtime_config": {"mode": "deterministic_routed"}}),
        )
        assert result.status == "failed"
        assert result.warnings[0].code == "NEMO_UK_PROTECTION_UNSUPPORTED"


@pytest.mark.parametrize("request_text", ["timeout", "invalid"])
def test_protocol_failure_restarts_clean_worker(fake_worker, request_text):
    with nemo_uk.NemoUKAdapter(sys.executable) as adapter:
        tool = make_tool(adapter)
        config = NormalizationConfig(
            engine=adapter.engine_id, engine_options={"timeout_seconds": 1}
        )
        assert tool.normalize("5", config).status == "success"
        worker = adapter._worker.process
        result = tool.normalize(request_text, config)
        assert result.status == "failed" and result.warnings[0].code == "NEMO_UK_WORKER_FAILED"
        assert worker.poll() is not None
        assert tool.normalize("5", config).normalized_text == "1 п’ять"
