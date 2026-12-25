"""Select one independent normalizer and optional pronunciation stages."""

import argparse
import json
import sys
from pathlib import Path

from nemo_uk_pipeline import ContextOnlyDetector, g2p_stage, source_checkout, stress_stage

from tts_frontend import Pipeline
from tts_frontend.adapters.custom_cascade import CODE_REVISION as CASCADE_REVISION
from tts_frontend.adapters.custom_cascade import CustomCascadeAdapter
from tts_frontend.adapters.gemma_uk import GemmaUKAdapter
from tts_frontend.adapters.lilnormalizer import CODE_REVISION, LilNormalizerAdapter
from tts_frontend.adapters.nemo_uk import NemoUKAdapter
from tts_frontend.adapters.rule_based import RuleBasedAdapter
from tts_frontend.adapters.stanza import StanzaSentenceSegmenter
from tts_frontend.analysis import RuleSentenceSegmenter, TextAnalyzer
from tts_frontend.normalization import (
    EngineRegistry,
    NormalizationConfig,
    TextNormalizationTool,
    TextNormalizer,
)
from tts_frontend.preprocessing import InputPreprocessor

PACKAGE = Path(__file__).resolve().parents[1]
RULE_REVISION = "7991a515497782f7ddf88102d67c65a2287f1686"


def create_registry(
    methods: Path, model_cache: Path, *, nemo_python: Path | None = None
) -> EngineRegistry:
    """Register factories. Only the selected implementation and model are loaded."""

    def rule_based():
        source = source_checkout(methods / "Own/uk-rule-based-tn", RULE_REVISION)
        import rule_based as backend

        if not Path(backend.__file__).resolve().is_relative_to(source):
            raise RuntimeError("Rule-Based TN was imported from a different checkout.")
        return RuleBasedAdapter(source_revision=RULE_REVISION)

    def custom_cascade():
        source = source_checkout(methods / "Own/uk-custom-cascade-tn", CASCADE_REVISION)
        sys.path.insert(0, str(source / "src"))
        import uk_custom_cascade_tn as backend

        if not Path(backend.__file__).resolve().is_relative_to(source):
            raise RuntimeError("UK-Custom-Cascade-TN was imported from a different checkout.")
        return CustomCascadeAdapter(source_revision=CASCADE_REVISION)

    def lilnormalizer():
        source = source_checkout(methods / "External/lilnormalizer-uk", CODE_REVISION)
        import lilnormalizer as backend

        if not Path(backend.__file__).resolve().is_relative_to(source):
            raise RuntimeError("LilNormalizer was imported from a different checkout.")
        return LilNormalizerAdapter(
            model_cache / "lilnormalizer-uk/onnx", source_revision=CODE_REVISION
        )

    registry = EngineRegistry()
    registry.register(NemoUKAdapter.engine_id, lambda: NemoUKAdapter(nemo_python))
    registry.register(RuleBasedAdapter.engine_id, rule_based)
    registry.register(CustomCascadeAdapter.engine_id, custom_cascade)
    registry.register(LilNormalizerAdapter.engine_id, lilnormalizer)
    registry.register(
        GemmaUKAdapter.engine_id,
        lambda: GemmaUKAdapter(
            methods / "External/gemma-3-270m-uk-verbalizer",
            model_cache / "gemma-3-270m-uk-verbalizer/gguf/model-f16.gguf",
        ),
    )
    return registry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text")
    parser.add_argument(
        "--engine",
        required=True,
        choices=("nemo_uk", "rule_based", "custom_cascade", "lilnormalizer_uk", "gemma_uk"),
    )
    parser.add_argument("--methods", type=Path, default=PACKAGE.parents[1] / "Research/Methods")
    parser.add_argument("--model-cache", type=Path, default=PACKAGE / ".models")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--gemma-device", choices=("cpu", "auto", "gpu"), default="cpu")
    parser.add_argument("--nemo-python", type=Path)
    parser.add_argument("--nemo-cache", type=Path)
    parser.add_argument(
        "--nemo-mode",
        choices=("rules", "deterministic_routed", "hybrid_pll", "hybrid_spacy_pll"),
        default="rules",
    )
    parser.add_argument("--semantic-head", type=Path)
    parser.add_argument("--optimization-profile", choices=("h1", "h2d", "h2e"), default="h1")
    parser.add_argument(
        "--cascade-diagnostics", choices=("basic", "debug", "trace"), default="basic"
    )
    parser.add_argument("--segmenter", choices=("rules", "stanza"), default="rules")
    parser.add_argument("--stanza-model-dir", type=Path, default=PACKAGE / ".models/stanza")
    parser.add_argument("--stress", action="store_true")
    parser.add_argument("--g2p", action="store_true")
    args = parser.parse_args()

    options = {}
    if args.engine == NemoUKAdapter.engine_id:
        runtime = {
            "mode": args.nemo_mode,
            "device": "cpu",
            "optimization_profile": args.optimization_profile,
        }
        if args.nemo_cache is not None:
            runtime["cache_dir"] = str(args.nemo_cache.resolve())
        if args.semantic_head is not None:
            runtime["semantic_head_path"] = str(args.semantic_head.resolve())
        options = {"runtime_config": runtime}
    elif args.engine == CustomCascadeAdapter.engine_id:
        options = {"diagnostics_level": args.cascade_diagnostics}
    elif args.engine == LilNormalizerAdapter.engine_id:
        options = {"threads": args.threads}
    elif args.engine == GemmaUKAdapter.engine_id:
        options = {"threads": args.threads, "device": args.gemma_device}

    segmenter = (
        StanzaSentenceSegmenter(args.stanza_model_dir)
        if args.segmenter == "stanza"
        else RuleSentenceSegmenter()
    )
    registry = create_registry(args.methods, args.model_cache, nemo_python=args.nemo_python)
    tool = TextNormalizationTool(registry)
    config = NormalizationConfig(engine=args.engine, engine_options=options)
    adapter = registry.resolve(args.engine)
    try:
        pipeline = Pipeline.from_stages(
            preprocessing=InputPreprocessor(),
            analysis=TextAnalyzer(segmenter=segmenter, detector=ContextOnlyDetector()),
            normalization=TextNormalizer(config, tool=tool),
            stress_marking=stress_stage(
                args.methods / "External/ukrainian-word-stress" if args.stress else None
            ),
            phonemization=g2p_stage(
                args.methods / "External/ukrainian-tts-preprocessing" if args.g2p else None
            ),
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
    finally:
        close = getattr(adapter, "close", None)
        if close is not None:
            close()


if __name__ == "__main__":
    main()
