"""Adapter for the pinned Ukrainian LilNormalizer v10 ONNX model."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path
from threading import Lock

from ..normalization.annotation_projection import ExactAnnotationProjection
from ..normalization.config import NormalizationConfig
from ..normalization.contracts import (
    EngineCapabilities,
    EngineFailure,
    NormalizationConfigError,
    NormalizationInput,
    NormalizationResult,
    ProcessingWarning,
)
from ..normalization.protection import EXPLICIT_TN_PROTECTION, explicit_protection
from ..normalization.validation import exact_output_layers, identity_mapping

MODEL_ID = "skypro1111/lilnormalizer-uk"
REVISION = "fa5345a614b4890d93d2b7f4baccee70e0c00fa0"
CODE_REVISION = "f3a087391779db9773f5b2e8683123e28dd6ab01"
HASHES = {
    "config.json": "8bca21bebd766f279b5edb1691bc248bb3a0ef31bf1b3f1ad99cd8155efa7f37",
    "encoder.onnx": "ce64438b278cc0bb745a3e7294ddb5daf6236dbc891527edfc6a0e325e173225",
    "spans.onnx": "447a027a4ffcc0cc4ba1e1eb218550be28d2ebab964037d6a6fba1082d6f31d3",
    "decoder_step.onnx": "5c4f856b6ab6d6bb4f9ee4df46366349b077bbdbc254fb11fd18a910dd7658ea",
}


@dataclass(frozen=True)
class _Options:
    model_dir: str | Path | None = None
    threads: int = 1
    provider: str = "CPUExecutionProvider"

    def __post_init__(self):
        if self.model_dir is not None and not isinstance(self.model_dir, (str, Path)):
            raise NormalizationConfigError("model_dir must be a local ONNX directory.")
        if type(self.threads) is not int or self.threads < 1:
            raise NormalizationConfigError("threads must be a positive integer.")
        if self.provider not in (
            "CPUExecutionProvider",
            "CUDAExecutionProvider",
            "CoreMLExecutionProvider",
        ):
            raise NormalizationConfigError("Choose a local CPU, CUDA or CoreML execution provider.")


def _options(values: Mapping[str, object]) -> _Options:
    try:
        return _Options(**values)
    except TypeError as exc:
        raise NormalizationConfigError(f"Invalid LilNormalizer options: {exc}") from exc


def _directory(opts, configured_path):
    path = opts.model_dir or configured_path or os.environ.get("UK_TN_LIL_ONNX")
    if path:
        return Path(path).expanduser().resolve()
    raise EngineFailure("MODEL_NOT_CACHED", "Set UK_TN_LIL_ONNX to the ONNX directory.")


def _load(directory, threads, provider):
    for name, digest in HASHES.items():
        path = directory / name
        if not path.is_file():
            raise EngineFailure("MODEL_NOT_CACHED", f"Missing LilNormalizer file: {name}.")
        with path.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != digest:
                raise EngineFailure("MODEL_HASH_MISMATCH", f"Unexpected checksum for {name}.")
    try:
        import lilnormalizer
        import onnxruntime as ort
    except (ImportError, OSError) as exc:
        raise EngineFailure(
            "LIL_RUNTIME_UNAVAILABLE",
            "Install the LilNormalizer source package and ONNX runtime dependencies.",
        ) from exc
    if provider not in ort.get_available_providers():
        raise EngineFailure("PROVIDER_UNAVAILABLE", f"{provider} is unavailable.")
    model = lilnormalizer.OnnxNormalizer(directory, threads=threads, providers=[provider])
    sessions = (model.enc, model.sp, model.dec)
    for session in sessions:
        if session.get_providers()[0] != provider:
            raise EngineFailure("PROVIDER_UNAVAILABLE", f"Could not initialize {provider}.")
        session.disable_fallback()
    return model, {"onnxruntime": ort.__version__, "lilnormalizer": lilnormalizer.__version__}


def _render(data, analysis, protected, metadata, config):
    source = data.text
    mapping = identity_mapping(source)
    segments = mapping["segments"] = []
    spans, parts, native, warnings = [], [], [], []
    cursor = out = 0
    deleted = []

    def append(a, b, value):
        nonlocal out
        if not value:
            return
        parts.append(value)
        segments.append(
            {
                "mode": "linear" if source[a:b] == value else "range",
                "source_range": [a, b],
                "output_range": [out, out + len(value)],
            }
        )
        out += len(value)

    for item in analysis["spans"]:
        a, b = item["start"], item["end"]
        if not (cursor <= a < b <= len(source) and source[a:b] == item["raw"]):
            raise EngineFailure("INVALID_LIL_TRACE", "Invalid LilNormalizer source span.")
        gap = source[cursor:a]
        native.extend([gap, item["norm"]])
        append(cursor, a, gap)
        blocked = any(left < b and a < right for left, right in protected)
        replacement = item["raw"] if blocked else item["norm"]
        start = out
        append(a, b, replacement)
        # The native model can delete a span. Its output interval is then empty.
        spans.append(
            {
                **item,
                "replacement": replacement,
                "status": "protected" if blocked else "resolved",
                "output_range": [start, out],
            }
        )
        if not replacement:
            deleted.append((a, b))
            warnings.append(
                ProcessingWarning("LIL_DELETION", "Model removed a source span.", (a, b))
            )
        cursor = b
    native.append(source[cursor:])
    if "".join(native) != analysis["output"]:
        raise EngineFailure("INVALID_LIL_TRACE", "Native spans disagree with the model output.")
    append(cursor, len(source), source[cursor:])
    output = "".join(parts)
    # A deletion leaves a source gap. Stage 03 verifies surviving projections
    # against the original records and enforces the required annotation policy.
    if not deleted:
        annotations, language_spans, projection_warnings = exact_output_layers(
            data,
            output,
            mapping,
            config.require_output_annotations,
        )
        warnings.extend(projection_warnings)
    else:
        projection = ExactAnnotationProjection(source, output, mapping)

        def project(layer, annotation):
            if layer is None:
                return None
            return [
                mapped
                for item in layer
                if not any(left < item["end"] and item["start"] < right for left, right in deleted)
                if (mapped := projection.project(item, annotation=annotation)[0]) is not None
            ]

        annotations = project(data.annotations, True)
        language_spans = project(data.language_spans, False)

    return NormalizationResult(
        source,
        output,
        LilNormalizerAdapter.engine_id,
        "partial" if deleted else "success",
        spans=spans,
        warnings=warnings,
        offset_mapping=mapping,
        annotations=annotations,
        language_spans=language_spans,
        metadata=metadata,
    )


class LilNormalizerAdapter:
    engine_id = "lilnormalizer_uk"
    capabilities = EngineCapabilities(
        version="v10",
        languages=frozenset({"uk"}),
        granularity=frozenset({"sentence", "segment", "document"}),
        profiles=frozenset({"natural_tts"}),
        runtime="onnxruntime",
        input_features=frozenset({"annotations", "protected_ranges", "language_spans"}),
        output_features=frozenset({"spans", "offset_mapping", "remapped_annotations"}),
        operations=frozenset({EXPLICIT_TN_PROTECTION}),
    )

    def __init__(self, model_dir: str | Path | None = None, *, source_revision: str | None = None):
        self._model_dir = model_dir
        self._source_revision = source_revision
        self._lock = Lock()
        self._key = None
        self._runtime = None

    @staticmethod
    def validate_options(options):
        _options(options)

    def normalize(
        self, input_data: NormalizationInput, config: NormalizationConfig
    ) -> NormalizationResult:
        opts = _options(config.engine_options)
        protected = explicit_protection(
            input_data.text, input_data.annotations, input_data.protected_ranges
        )
        metadata = {
            "model_id": MODEL_ID,
            "revision": REVISION,
            "source_revision": self._source_revision,
            "model_hashes": dict(HASHES),
            "threads": opts.threads,
            "provider": opts.provider,
            "decoding": {"beam_size": 1},
        }
        try:
            key = (_directory(opts, self._model_dir), opts.threads, opts.provider)
            with self._lock:
                if self._key != key:
                    self._runtime = _load(*key)
                    self._key = key
                model, runtime = self._runtime
                metadata["runtime"] = dict(runtime)
                analysis = model.analyze(input_data.text)
        except EngineFailure as exc:
            exc.metadata = metadata
            raise
        except Exception as exc:
            raise EngineFailure(
                "LIL_RUNTIME_FAILURE", f"LilNormalizer raised {type(exc).__name__}.", metadata
            ) from exc
        return _render(input_data, analysis, protected, metadata, config)
