"""Run with the NeMo interpreter. This script has no frontend dependencies."""

import json
import os
import platform
import subprocess
import sys
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path


def source_revision(module):
    """Report the actual editable checkout, when available."""
    try:
        return subprocess.check_output(
            ["git", "-C", str(Path(module.__file__).resolve().parent), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def main():
    # Keep native or Python runtime logs off the JSON response stream.
    with os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", buffering=1) as response:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())

        def send(data):
            print(json.dumps(data, allow_nan=False), file=response)

        try:
            import uk_tn_runtime
            from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint
            from uk_tn_runtime import HybridRuntime, RuntimeConfig

            settings = json.loads(sys.stdin.readline())
            options = settings["runtime_config"]
            cache = options.get("cache_dir") or os.environ.get("UK_TN_SENTENCE_CACHE_DIR")
            if cache is not None:
                options["cache_dir"] = str(Path(cache).expanduser().resolve())
            if options.get("semantic_head_path") is not None:
                options["semantic_head_path"] = str(
                    Path(options["semantic_head_path"]).expanduser().resolve()
                )
            config = RuntimeConfig(**options)
            runtime = HybridRuntime(config)
            format_locale = settings["format_locale"]
            send(
                {
                    "runtime": {
                        "python": platform.python_version(),
                        "uk_tn_runtime": version("uk-tn-runtime"),
                        "nemo_uk_revision": source_revision(uk_tn_runtime),
                        "nemo_text_processing": version("nemo-text-processing"),
                        "pynini": version("pynini"),
                        "grammar_fingerprint": fingerprint(),
                        "grammar_profile": "strict",
                        "format_locale": format_locale,
                        "config": asdict(config),
                    }
                }
            )
        except (ImportError, OSError, TypeError, ValueError) as exc:
            send({"error": f"{type(exc).__name__}: {exc}"})
            return

        for line in sys.stdin:
            request = json.loads(line)
            try:
                result = runtime.normalize(**request, format_locale=format_locale)
                diagnostics = asdict(result)
                diagnostics.pop("text")
                diagnostics.pop("analysis")
                diagnostics.pop("initial_analysis")
                send({"text": result.text, "diagnostics": diagnostics})
            except Exception as exc:  # noqa: BLE001 - retain the runtime for the next request
                send({"error": f"NeMo UK raised {type(exc).__name__} during normalization."})


if __name__ == "__main__":
    main()
