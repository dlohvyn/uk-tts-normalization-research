"""Compose NeMo-UK with optional independent Ukrainian stress and G2P methods."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from tts_frontend import Pipeline
from tts_frontend.adapters.nemo_uk import NemoUKAdapter
from tts_frontend.adapters.ukrainian_phonemizer import UkrainianPhonemizerAdapter
from tts_frontend.adapters.ukrainian_word_stress import UkrainianWordStressAdapter
from tts_frontend.analysis import RuleSentenceSegmenter, TextAnalyzer
from tts_frontend.normalization import (
    EngineRegistry,
    NormalizationConfig,
    TextNormalizationTool,
    TextNormalizer,
)
from tts_frontend.phonemization import (
    G2PEngineRegistry,
    PhonemizationConfig,
    PhonemizationTool,
    Phonemizer,
)
from tts_frontend.preprocessing import InputPreprocessor
from tts_frontend.stress import (
    StressEngineRegistry,
    StressMarker,
    StressMarkingConfig,
    StressMarkingTool,
)


class ContextOnlyDetector:
    """Abstain from statistical LID, allowing the caller's Ukrainian context."""

    method = "caller-context"

    def rank(self, texts: list[str]) -> list[list[tuple[str, float]]]:
        return [[] for _ in texts]


def source_checkout(path: Path, expected_revision: str) -> Path:
    """Verify the selected source checkout before making its package importable."""
    path = path.resolve(strict=True)
    revision = subprocess.check_output(
        ["git", "-C", str(path), "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != expected_revision:
        raise ValueError(f"Unexpected source revision in {path}: {revision}")
    sys.path.insert(0, str(path))
    return path


def stress_stage(repository: Path | None) -> StressMarker | None:
    if repository is None:
        return None
    source = source_checkout(repository, "541d33edf89042913006c50968f91fd48a2b71db")
    import ukrainian_word_stress

    if not Path(ukrainian_word_stress.__file__).resolve().is_relative_to(source):
        raise RuntimeError("Ukrainian Word Stress was imported from a different checkout.")
    registry = StressEngineRegistry()
    registry.register(UkrainianWordStressAdapter.engine_id, UkrainianWordStressAdapter)
    return StressMarker(
        StressMarkingConfig(engine=UkrainianWordStressAdapter.engine_id),
        tool=StressMarkingTool(registry),
    )


def g2p_stage(repository: Path | None) -> Phonemizer | None:
    if repository is None:
        return None
    revision = "f090a78a2a03fe94840013baafd6073a25dffa47"
    source = source_checkout(repository, revision)
    from src.phonemizer import UkrainianPhonemizer, processor

    if not Path(processor.__file__).resolve().is_relative_to(source):
        raise RuntimeError("Ukrainian phonemizer was imported from a different checkout.")
    registry = G2PEngineRegistry()
    registry.register(
        UkrainianPhonemizerAdapter.engine_id,
        lambda: UkrainianPhonemizerAdapter(UkrainianPhonemizer.phonemize, revision=revision),
    )
    return Phonemizer(
        PhonemizationConfig(engine=UkrainianPhonemizerAdapter.engine_id),
        tool=PhonemizationTool(registry),
    )


def build_pipeline(
    engine: NemoUKAdapter,
    runtime_config: dict,
    *,
    stress_repository: Path | None = None,
    g2p_repository: Path | None = None,
) -> tuple[Pipeline, TextNormalizationTool, NormalizationConfig]:
    registry = EngineRegistry()
    registry.register(engine.engine_id, lambda: engine)
    tool = TextNormalizationTool(registry)
    config = NormalizationConfig(
        engine=engine.engine_id, engine_options={"runtime_config": runtime_config}
    )
    pipeline = Pipeline.from_stages(
        preprocessing=InputPreprocessor(),
        analysis=TextAnalyzer(segmenter=RuleSentenceSegmenter(), detector=ContextOnlyDetector()),
        normalization=TextNormalizer(config, tool=tool),
        stress_marking=stress_stage(stress_repository),
        phonemization=g2p_stage(g2p_repository),
    )
    return pipeline, tool, config


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text")
    parser.add_argument("--nemo-python", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument(
        "--mode",
        choices=("rules", "deterministic_routed", "hybrid_pll", "hybrid_spacy_pll"),
        default="rules",
    )
    parser.add_argument("--semantic-head", type=Path)
    parser.add_argument("--optimization-profile", choices=("h1", "h2d", "h2e"), default="h1")
    parser.add_argument("--stress-repo", type=Path)
    parser.add_argument("--g2p-repo", type=Path)
    args = parser.parse_args()
    if args.mode.startswith("hybrid") and args.semantic_head is None:
        parser.error("Hybrid modes require --semantic-head.")
    runtime_config = {
        "mode": args.mode,
        "device": "cpu",
        "cache_dir": str(args.cache_dir.resolve()),
        "optimization_profile": args.optimization_profile,
    }
    if args.semantic_head is not None:
        runtime_config["semantic_head_path"] = str(args.semantic_head.resolve())
    with NemoUKAdapter(args.nemo_python) as engine:
        pipeline, _, _ = build_pipeline(
            engine, runtime_config, stress_repository=args.stress_repo, g2p_repository=args.g2p_repo
        )
        document = pipeline.process(args.text, language="uk")
        print(
            json.dumps(
                {
                    "original_text": document.original_text,
                    "text": document.text,
                    "normalization": document.metadata["text_normalization"],
                    "stress": document.metadata.get("stress_marking"),
                    "phonemization": document.metadata.get("phonemization"),
                },
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            )
        )


if __name__ == "__main__":
    main()
