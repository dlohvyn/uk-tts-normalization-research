"""Adapter for pinned Gemma 3 GGUF and the author's preprocessing functions."""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from threading import Lock

from ..normalization.config import NormalizationConfig
from ..normalization.contracts import (
    EngineCapabilities,
    EngineFailure,
    NormalizationConfigError,
    NormalizationInput,
    NormalizationResult,
    ProcessingWarning,
)
from ..normalization.protection import explicit_protection

MODEL_ID = "skypro1111/gemma-3-270m-uk-verbalizer"
REVISION = "6771e190c394f4d83080650a1c4497be53264b97"
SHA256 = "069adb9b5c04ffdd8ace64b810f68e5a05b1ec1e165933a2b240d5eef4c4f370"
CONTEXT = 2048


@dataclass(frozen=True)
class _Options:
    model_path: str | Path | None = None
    device: str = "cpu"
    threads: int | None = None
    max_new_tokens: int = 192

    def __post_init__(self):
        if self.model_path is not None and not isinstance(self.model_path, (str, Path)):
            raise NormalizationConfigError("model_path must be a local path.")
        if self.device not in ("auto", "cpu", "gpu"):
            raise NormalizationConfigError("device must be auto, cpu or gpu.")
        if self.threads is not None and (type(self.threads) is not int or self.threads < 1):
            raise NormalizationConfigError("threads must be a positive integer.")
        if type(self.max_new_tokens) is not int or not 1 <= self.max_new_tokens <= 1024:
            raise NormalizationConfigError("max_new_tokens must be between 1 and 1024.")


def _options(values: Mapping[str, object]) -> _Options:
    try:
        return _Options(**values)
    except TypeError as exc:
        raise NormalizationConfigError(f"Invalid Gemma options: {exc}") from exc


def _model_path(options: _Options, configured_path) -> Path:
    path = options.model_path or configured_path or os.environ.get("UK_TN_GEMMA_GGUF")
    if path:
        return Path(path).expanduser().resolve()
    raise EngineFailure("MODEL_NOT_CACHED", "Set UK_TN_GEMMA_GGUF or engine_options.model_path.")


PREPROCESSING_HASHES = {
    "digit_router.py": "33b770926294ad491d8a6e524de5c9cd801ffc406d8f373b56e078cc50993553",
    "bignum_spacing.py": "c2257d5e3a4557196a2641e4f86c929f16198a968ab9a113e9be36c56c8728a1",
}


def _load_preprocessing(repository: Path):
    functions = []
    for name, function in (("digit_router.py", "route"), ("bignum_spacing.py", "add_spacing")):
        path = repository / name
        if not path.is_file():
            raise EngineFailure(
                "GEMMA_PREPROCESSING_MISSING", f"Missing author preprocessing file: {name}."
            )
        with path.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != PREPROCESSING_HASHES[name]:
                raise EngineFailure(
                    "GEMMA_PREPROCESSING_MISMATCH", f"Unexpected checksum for {name}."
                )
        spec = spec_from_file_location(f"_tts_gemma_{path.stem}", path)
        if spec is None or spec.loader is None:
            raise EngineFailure("GEMMA_PREPROCESSING_MISSING", f"Cannot load {name}.")
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        functions.append(getattr(module, function))
    return tuple(functions)


def _load(path: Path, device: str, threads: int | None):
    if not path.is_file():
        raise EngineFailure("MODEL_NOT_CACHED", "Set UK_TN_GEMMA_GGUF to the pinned F16 GGUF.")
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != SHA256:
            raise EngineFailure("MODEL_HASH_MISMATCH", "Unexpected Gemma GGUF checksum.")
    try:
        import llama_cpp
    except (ImportError, OSError) as exc:
        raise EngineFailure(
            "GEMMA_RUNTIME_UNAVAILABLE", "Install the gemma optional dependency."
        ) from exc
    offload = device != "cpu" and llama_cpp.llama_supports_gpu_offload()
    if device == "gpu" and not offload:
        raise EngineFailure("GPU_UNAVAILABLE", "This llama.cpp runtime lacks GPU offload.")
    try:
        model = llama_cpp.Llama(
            model_path=str(path),
            n_ctx=CONTEXT,
            n_gpu_layers=-1 if offload else 0,
            offload_kqv=offload,
            op_offload=offload,
            n_threads=threads,
            n_threads_batch=threads,
            verbose=False,
        )
    except (ValueError, RuntimeError) as exc:
        raise EngineFailure(
            "GEMMA_INIT_FAILED",
            "Cannot initialize llama.cpp. Check device permissions or install a CPU-only build.",
        ) from exc
    # Match the author's vocabulary-level digit suppression, including byte tokens.
    bias = {
        i: -100.0
        for i in range(model.n_vocab())
        if any(c.isdigit() for c in model._model.token_get_text(i))
    }
    return (
        model,
        bias,
        {"llama_cpp_python": llama_cpp.__version__, "gpu_offload_requested": offload},
    )


def _generate(model, bias, text, limit, metadata):
    # The pinned single-user template uses BOS=2, start_of_turn=6, end_of_turn=7.
    # Encode content as ordinary text so literal turn markers cannot escape the user turn.
    prompt = [
        2,
        6,
        *model.tokenize(("user\n" + text.strip()).encode(), add_bos=False),
        7,
        *model.tokenize(b"\n", add_bos=False),
        6,
        *model.tokenize(b"model\n", add_bos=False),
    ]
    metadata["prompt_tokens"] = len(prompt)
    if len(prompt) + limit > CONTEXT:
        raise EngineFailure("INPUT_TOO_LONG", "Gemma input plus output budget exceeds context.")
    response = model.create_completion(
        prompt=prompt,
        max_tokens=limit,
        temperature=0.0,
        top_k=1,
        repeat_penalty=1.0,
        stop=["<end_of_turn>"],
        logit_bias=bias,
        seed=42,
    )
    choice = response["choices"][0]
    metadata["completion_tokens"] = response["usage"]["completion_tokens"]
    if choice["finish_reason"] != "stop":
        raise EngineFailure("OUTPUT_LIMIT", "Gemma did not finish within the output budget.")
    output = choice["text"].strip()
    if not output:
        raise EngineFailure("EMPTY_OUTPUT", "Gemma returned no text.")
    return text[: len(text) - len(text.lstrip())] + output + text[len(text.rstrip()) :]


class GemmaUKAdapter:
    engine_id = "gemma_uk"
    capabilities = EngineCapabilities(
        version="gemma-3-270m-uk",
        languages=frozenset({"uk"}),
        granularity=frozenset({"sentence", "segment"}),
        profiles=frozenset({"natural_tts"}),
        runtime="llama.cpp",
        max_input_length=CONTEXT,
        length_unit="model_tokens",
    )

    def __init__(self, preprocessing_repository: str | Path, model_path: str | Path | None = None):
        self._repository = Path(preprocessing_repository)
        self._model_path = model_path
        self._preprocessing = None
        self._lock = Lock()
        self._key = None
        self._runtime = None

    def close(self) -> None:
        with self._lock:
            if self._runtime is not None:
                self._runtime[0].close()
                self._runtime = None
                self._key = None

    @staticmethod
    def validate_options(options):
        _options(options)

    def normalize(
        self, input_data: NormalizationInput, config: NormalizationConfig
    ) -> NormalizationResult:
        opts = _options(config.engine_options)
        metadata = {
            "model_id": MODEL_ID,
            "revision": REVISION,
            "sha256": SHA256,
            "preprocessing_hashes": dict(PREPROCESSING_HASHES),
            "device": opts.device,
            "threads": opts.threads,
            "decoding": {"greedy": True, "digit_bias": -100, "max_new_tokens": opts.max_new_tokens},
        }
        if not input_data.text.strip():
            return NormalizationResult(
                input_data.text, input_data.text, self.engine_id, "success", metadata=metadata
            )
        try:
            if explicit_protection(
                input_data.text, input_data.annotations, input_data.protected_ranges
            ):
                raise EngineFailure(
                    "PROTECTION_UNSUPPORTED", "Gemma cannot preserve protected ranges."
                )
            source = input_data.text
            with self._lock:
                if self._preprocessing is None:
                    self._preprocessing = _load_preprocessing(self._repository)
                route, spacing = self._preprocessing
                handled, routed = route(source.strip())
                if handled:
                    if not isinstance(routed, str):
                        raise EngineFailure(
                            "GEMMA_INVALID_PREPROCESSING", "Digit routing must return text."
                        )
                    metadata["preprocessing"] = {
                        "digit_router": True,
                        "preprocessed_text": source.strip(),
                    }
                    output = (
                        source[: len(source) - len(source.lstrip())]
                        + routed
                        + source[len(source.rstrip()) :]
                    )
                    return NormalizationResult(
                        source, output, self.engine_id, "success", metadata=metadata
                    )
                prepared = spacing(source.strip())
                metadata["preprocessing"] = {"digit_router": False, "preprocessed_text": prepared}
                key = (_model_path(opts, self._model_path), opts.device, opts.threads)
                if self._key != key:
                    if self._runtime is not None:
                        self._runtime[0].close()
                        self._runtime = None
                        self._key = None
                    self._runtime = _load(*key)
                    self._key = key
                model, bias, runtime = self._runtime
                metadata["runtime"] = dict(runtime)
                value = _generate(model, bias, prepared, opts.max_new_tokens, metadata)
                output = (
                    source[: len(source) - len(source.lstrip())]
                    + value
                    + source[len(source.rstrip()) :]
                )
        except EngineFailure as error:
            error.metadata = metadata
            raise
        except Exception as exc:
            raise EngineFailure(
                "GEMMA_RUNTIME_FAILURE", f"Gemma raised {type(exc).__name__}.", metadata
            ) from exc
        warnings = [
            ProcessingWarning(
                "GEMMA_DIGIT_RISK",
                "Check the reading of this uninterrupted digit sequence for value changes.",
                match.span(),
            )
            for match in re.finditer(r"\d{6,}", input_data.text)
        ]
        residual_digits = any(c.isdigit() for c in output)
        if residual_digits:
            warnings.append(
                ProcessingWarning(
                    "GEMMA_RESIDUAL_DIGITS", "Generated output still contains digits."
                )
            )
        return NormalizationResult(
            input_data.text,
            output,
            self.engine_id,
            "partial" if residual_digits else "success",
            warnings=warnings,
            metadata=metadata,
        )
