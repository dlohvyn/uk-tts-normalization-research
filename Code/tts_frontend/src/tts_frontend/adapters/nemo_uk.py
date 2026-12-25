"""Connect the independent NeMo-UK runtime to the normalization contract."""

import json
import os
import subprocess
from collections.abc import Mapping
from contextlib import suppress
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock, Timer
from typing import Self
from weakref import finalize

from ..core.annotations import ProcessingWarning
from ..normalization.config import NormalizationConfig
from ..normalization.contracts import (
    EngineCapabilities,
    EngineFailure,
    NormalizationConfigError,
    NormalizationInput,
    NormalizationResult,
)
from ..normalization.protection import EXPLICIT_TN_PROTECTION, explicit_protection
from ..normalization.validation import identity_mapping


@dataclass(frozen=True)
class _Options:
    python: str | None = None
    runtime_config: dict = field(default_factory=dict)
    format_locale: str | None = None
    timeout_seconds: float = 120

    def __post_init__(self):
        if self.python is not None and (not isinstance(self.python, str) or not self.python):
            raise NormalizationConfigError("NeMo UK python must be a local interpreter path.")
        if self.format_locale not in (None, "uk-UA", "en-GB", "en-US"):
            raise NormalizationConfigError("NeMo UK format_locale must be uk-UA, en-GB or en-US.")
        timeout = self.timeout_seconds
        if type(timeout) not in (int, float) or not 0 < timeout <= 3600:
            raise NormalizationConfigError("NeMo UK timeout_seconds must be in (0, 3600].")
        if not isinstance(self.runtime_config, dict):
            raise NormalizationConfigError("NeMo UK runtime_config must be a JSON object.")
        try:
            config = json.loads(json.dumps(self.runtime_config, allow_nan=False))
        except (TypeError, ValueError) as exc:
            raise NormalizationConfigError(
                "NeMo UK runtime_config must be JSON serializable."
            ) from exc
        config.setdefault("local_files_only", True)
        object.__setattr__(self, "runtime_config", config)


def _options(values: Mapping[str, object]) -> _Options:
    try:
        return _Options(**values)
    except TypeError as exc:
        raise NormalizationConfigError(f"Invalid NeMo UK options: {exc}") from exc


def _stop(process):
    if process.poll() is None:
        with suppress(ProcessLookupError):
            process.kill()
    process.wait()
    with suppress(OSError):
        process.stdin.close()
    with suppress(OSError):
        process.stdout.close()


class _Worker:
    def __init__(self, python: Path, settings: _Options):
        self.python = python
        self.settings = settings
        try:
            self.process = subprocess.Popen(
                [
                    str(python),
                    "-I",
                    "-B",
                    "-u",
                    str(Path(__file__).with_name("_nemo_uk_worker.py")),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                encoding="utf-8",
            )
        except (OSError, ValueError) as exc:
            raise NormalizationConfigError(f"Cannot start NeMo UK Python at {python}.") from exc
        self.close = finalize(self, _stop, self.process)
        try:
            reply = self.exchange(
                {"runtime_config": settings.runtime_config, "format_locale": settings.format_locale}
            )
            if "error" in reply:
                raise NormalizationConfigError(f"Cannot configure NeMo UK: {reply['error']}")
            if not isinstance(reply.get("runtime"), dict):
                raise NormalizationConfigError("Invalid NeMo UK worker configuration response.")
            self.runtime = reply["runtime"]
        except EngineFailure as exc:
            self.close()
            raise NormalizationConfigError(f"Cannot initialize NeMo UK: {exc}") from exc
        except NormalizationConfigError:
            self.close()
            raise

    def exchange(self, message: dict) -> dict:
        process = self.process
        timer = Timer(self.settings.timeout_seconds, process.kill)
        timer.start()
        try:
            process.stdin.write(json.dumps(message) + "\n")
            process.stdin.flush()
            line = process.stdout.readline()
        except (OSError, UnicodeError) as exc:
            raise EngineFailure(
                "NEMO_UK_WORKER_FAILED", "NeMo UK worker communication failed."
            ) from exc
        finally:
            timer.cancel()
            timer.join()
        if not line:
            raise EngineFailure(
                "NEMO_UK_WORKER_FAILED",
                "NeMo UK worker exited or exceeded timeout_seconds. Check the local runtime and FAR cache.",
            )
        try:
            reply = json.loads(line)
        except ValueError as exc:
            raise EngineFailure(
                "NEMO_UK_WORKER_FAILED", "Invalid NeMo UK worker response."
            ) from exc
        if not isinstance(reply, dict):
            raise EngineFailure("NEMO_UK_WORKER_FAILED", "Invalid NeMo UK worker response.")
        return reply


def _caller_locks(data: NormalizationInput) -> list[dict]:
    intervals = sorted(explicit_protection(data.text, data.annotations, data.protected_ranges))
    merged = []
    for start, end in intervals:
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(end, merged[-1][1])
        else:
            merged.append([start, end])
    return [{"start": start, "end": end, "surface": data.text[start:end]} for start, end in merged]


class NemoUKAdapter:
    engine_id = "nemo_uk"
    capabilities = EngineCapabilities(
        version="1",
        languages=frozenset({"uk"}),
        granularity=frozenset({"sentence", "segment"}),
        profiles=frozenset({"natural_tts"}),
        input_features=frozenset({"protected_ranges"}),
        operations=frozenset({EXPLICIT_TN_PROTECTION}),
        max_input_length=4096,
        length_unit="code_points",
        runtime="uk_tn_runtime",
    )

    def __init__(self, python: str | Path | None = None):
        self._python = str(python) if python is not None else None
        self._lock = Lock()
        self._worker: _Worker | None = None

    def close(self) -> None:
        """Release the isolated runtime. A later request can start it again."""
        with self._lock:
            if self._worker is not None:
                self._worker.close()
                self._worker = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()

    @staticmethod
    def validate_options(values: Mapping[str, object]) -> None:
        _options(values)

    def normalize(
        self, input_data: NormalizationInput, config: NormalizationConfig
    ) -> NormalizationResult:
        settings = _options(config.engine_options)
        path = settings.python or self._python or os.environ.get("TTS_FRONTEND_NEMO_PYTHON")
        if not path:
            raise NormalizationConfigError(
                "Set the NeMo UK interpreter in the adapter, engine_options['python'], or TTS_FRONTEND_NEMO_PYTHON "
                "to the interpreter in the prepared NeMo UK environment."
            )
        # Resolving the executable symlink would bypass the virtual environment.
        python = Path(path).expanduser().absolute()
        locks = _caller_locks(input_data)
        if locks and settings.runtime_config.get("mode") == "deterministic_routed":
            raise EngineFailure(
                "NEMO_UK_PROTECTION_UNSUPPORTED", "NeMo UK caller locks require a contextual mode."
            )
        with self._lock:
            worker = self._worker
            if (
                worker is None
                or worker.settings != settings
                or worker.python != python
                or worker.process.poll() is not None
            ):
                if worker is not None:
                    self._worker = None
                    worker.close()
                worker = self._worker = _Worker(python, settings)
            try:
                reply = worker.exchange({"text": input_data.text, "protected_spans": locks})
                if "error" not in reply and (
                    not isinstance(reply.get("text"), str)
                    or not isinstance(reply.get("diagnostics"), dict)
                    or not isinstance(reply["diagnostics"].get("decisions"), (list, type(None)))
                ):
                    raise EngineFailure("NEMO_UK_WORKER_FAILED", "Invalid NeMo UK worker output.")
            except EngineFailure:
                self._worker = None
                worker.close()
                raise
            metadata = {"runtime": deepcopy(worker.runtime)}
        if "error" in reply:
            raise EngineFailure("NEMO_UK_FAILED", reply["error"], metadata)
        diagnostics = reply["diagnostics"]
        warnings = []
        for decision in diagnostics.get("decisions") or []:
            if (
                decision["status"] == "abstained"
                and decision["reason"] != "protected_source_interval"
            ):
                span = decision["span"]
                warnings.append(
                    ProcessingWarning(
                        "NEMO_UK_ABSTAINED", decision["reason"], (span["start"], span["end"])
                    )
                )
        output = reply["text"]
        return NormalizationResult(
            input_data.text,
            output,
            self.engine_id,
            "partial" if warnings else "success",
            warnings=warnings,
            offset_mapping=identity_mapping(output) if output == input_data.text else None,
            diagnostics=diagnostics,
            metadata=metadata,
        )
