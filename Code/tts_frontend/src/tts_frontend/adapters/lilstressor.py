"""Adapter for the pinned LilStressor-UK ONNX model."""

from hashlib import file_digest
from math import isfinite
from pathlib import Path
from threading import Lock

from ..core.annotations import ProcessingWarning
from ..stress.config import StressMarkingConfig
from ..stress.contracts import (
    ACUTE,
    StressEngineCapabilities,
    StressEngineFailure,
    StressMarkingInput,
    StressMarkingResult,
)
from ..stress.policy import eligible_words

MODEL_REVISION = "9c73870bb46ca8ffc541f27892873f920bb24303"
CODE_REVISION = "3d3952895904e94f25920503de5b51da6c515a95"
HASHES = {
    "model.onnx": "7dc60839f67c7eb583308b5f3f0ae0d00f730a4925e2b3541a1cd78021944ce5",
    "config.json": "59ab3f7eba4bb4569188ed102af69a69dcfb7d40554d2e89c93df4e85c1c2bc5",
}
_VOWELS = frozenset("аеєиіїоуюяАЕЄИІЇОУЮЯ")


class LilStressorAdapter:
    engine_id = "lilstressor_uk"
    capabilities = StressEngineCapabilities(
        version="1",
        languages=frozenset({"uk"}),
        mixed_language=True,
        uses_language_spans=True,
        uses_annotations=True,
        uses_context=True,
        preserves_existing=True,
        deterministic=True,
    )

    def __init__(
        self, model_dir: str | Path, *, threads: int = 1, min_confidence: float | None = None
    ) -> None:
        if type(threads) is not int or threads < 1:
            raise ValueError("threads must be a positive integer.")
        if min_confidence is not None and (
            isinstance(min_confidence, bool)
            or not isinstance(min_confidence, (float, int))
            or not isfinite(min_confidence)
            or not 0 <= min_confidence <= 1
        ):
            raise ValueError("min_confidence must be between 0 and 1.")
        self._directory = Path(model_dir).expanduser().resolve()
        self._threads = threads
        self._min_confidence = min_confidence
        self._model = None
        self._versions = {}
        self._lock = Lock()

    def _load(self):
        with self._lock:
            if self._model is None:
                for name, expected in HASHES.items():
                    path = self._directory / name
                    if not path.is_file():
                        raise StressEngineFailure(
                            "MODEL_NOT_CACHED", f"Missing LilStressor {name}."
                        )
                    with path.open("rb") as stream:
                        digest = file_digest(stream, "sha256").hexdigest()
                    if digest != expected:
                        raise StressEngineFailure(
                            "MODEL_HASH_MISMATCH", f"Unexpected checksum for {name}."
                        )
                try:
                    import lilstressor
                    import onnxruntime
                except (ImportError, OSError) as error:
                    raise StressEngineFailure(
                        "LILSTRESSOR_UNAVAILABLE",
                        "Install the pinned LilStressor source and ONNX Runtime dependencies.",
                    ) from error
                self._model = lilstressor.OnnxStressor.from_pretrained(
                    self._directory, threads=self._threads, providers=["CPUExecutionProvider"]
                )
                if self._model.sess.get_providers()[0] != "CPUExecutionProvider":
                    self._model = None
                    raise StressEngineFailure(
                        "PROVIDER_UNAVAILABLE", "ONNX CPU provider unavailable."
                    )
                self._model.sess.disable_fallback()
                self._versions = {
                    "lilstressor": lilstressor.__version__,
                    "onnxruntime": onnxruntime.__version__,
                }
            return self._model

    def mark(
        self, input_data: StressMarkingInput, config: StressMarkingConfig
    ) -> StressMarkingResult:
        text = input_data.text
        eligible = list(eligible_words(input_data, config))
        if not eligible:
            return StressMarkingResult(
                text,
                text,
                self.engine_id,
                "success",
                diagnostics={
                    "words_examined": 0,
                    "words_marked": 0,
                    "words_abstained": 0,
                    "words": [],
                },
            )

        # The native tokenizer treats combining accents as separate tokens. Remove only
        # acute accents for inference and retain a map back to the original text.
        clean_chars, source_offsets = [], []
        for index, char in enumerate(text):
            if char != ACUTE:
                clean_chars.append(char)
                source_offsets.append(index)
        left = (input_data.left_context or "").replace(ACUTE, "")
        right = (input_data.right_context or "").replace(ACUTE, "")
        prefix = left + " " if left else ""
        suffix = " " + right if right else ""
        clean = prefix + "".join(clean_chars) + suffix
        source_to_clean = {
            source: index + len(prefix) for index, source in enumerate(source_offsets)
        }
        model = self._load()
        try:
            analysis = model.analyze(clean, strip_existing=False)
            details = analysis["words"]
            if not isinstance(details, list):
                raise TypeError("Missing word details.")
            predictions = {}
            previous_end = 0
            for item in details:
                start, end, surface = item["start"], item["end"], item["surface"]
                if (
                    type(start) is not int
                    or type(end) is not int
                    or not previous_end <= start < end <= len(clean)
                    or clean[start:end] != surface
                ):
                    raise ValueError("Invalid native word coordinates.")
                previous_end = end
                position, confidence = item["stress_idx"], item["confidence"]
                if position is not None and (
                    type(position) is not int
                    or not 0 <= position < len(surface)
                    or surface[position] not in _VOWELS
                ):
                    raise ValueError("Invalid native stress position.")
                if (
                    isinstance(confidence, bool)
                    or not isinstance(confidence, (float, int))
                    or not isfinite(confidence)
                    or not 0 <= confidence <= 1
                ):
                    raise ValueError("Invalid native confidence.")
                predictions[start, end] = position, float(confidence)
        except (KeyError, TypeError, ValueError) as error:
            raise StressEngineFailure("INVALID_LILSTRESSOR_OUTPUT", str(error)) from error

        marks, words, warnings = [], [], []
        abstained = 0
        for start, end in eligible:
            first = source_to_clean.get(start)
            last = source_to_clean.get(end - 1)
            prediction = predictions.get((first, last + 1)) if last is not None else None
            position, confidence = prediction if prediction is not None else (None, None)
            word = text[start:end]
            record = {"start": start, "end": end, "surface": word, "confidence": confidence}
            if position is None:
                outcome = "no_stress" if sum(c in _VOWELS for c in word) <= 1 else "abstained"
            elif self._min_confidence is not None and confidence < self._min_confidence:
                outcome = "abstained"
            else:
                absolute = source_offsets[first + position - len(prefix)]
                if not start <= absolute < end or text[absolute] not in _VOWELS:
                    raise StressEngineFailure(
                        "INVALID_LILSTRESSOR_OUTPUT", "Invalid source offset."
                    )
                marks.append(absolute + 1)
                record["vowel_offset"] = absolute
                outcome = "marked"
            record["outcome"] = outcome
            words.append(record)
            if outcome == "abstained":
                abstained += 1
                warnings.append(
                    ProcessingWarning(
                        "LILSTRESSOR_ABSTAINED",
                        "No accepted stress prediction for this word.",
                        (start, end),
                    )
                )

        parts, cursor = [], 0
        for point in marks:
            parts.extend((text[cursor:point], ACUTE))
            cursor = point
        parts.append(text[cursor:])
        return StressMarkingResult(
            text,
            "".join(parts),
            self.engine_id,
            "partial" if abstained else "success",
            warnings=warnings,
            diagnostics={
                "words_examined": len(eligible),
                "words_marked": len(marks),
                "words_abstained": abstained,
                "words": words,
            },
            metadata={
                **self._versions,
                "model_revision": MODEL_REVISION,
                "code_revision": CODE_REVISION,
                "provider": "CPUExecutionProvider",
                "threads": self._threads,
                "min_confidence": self._min_confidence,
            },
        )
