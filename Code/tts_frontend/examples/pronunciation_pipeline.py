"""Choose independent Ukrainian stress and G2P engines in the frontend."""

import argparse
import json
from pathlib import Path

from nemo_uk_pipeline import ContextOnlyDetector, source_checkout
from normalization_pipeline import create_registry

from tts_frontend import Pipeline
from tts_frontend.adapters.lilstressor import CODE_REVISION as LIL_REVISION
from tts_frontend.adapters.lilstressor import LilStressorAdapter
from tts_frontend.adapters.phonemizer_espeak import CODE_REVISION as ESPEAK_REVISION
from tts_frontend.adapters.phonemizer_espeak import PhonemizerEspeakAdapter
from tts_frontend.adapters.ukrainian_phonemizer import UkrainianPhonemizerAdapter
from tts_frontend.adapters.ukrainian_word_stress import UkrainianWordStressAdapter
from tts_frontend.analysis import RuleSentenceSegmenter, TextAnalyzer
from tts_frontend.normalization import NormalizationConfig, TextNormalizationTool, TextNormalizer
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

PACKAGE = Path(__file__).resolve().parents[1]
WORD_STRESS_REVISION = "541d33edf89042913006c50968f91fd48a2b71db"
UK_G2P_REVISION = "f090a78a2a03fe94840013baafd6073a25dffa47"


def pronunciation_stages(
    methods: Path,
    model_cache: Path,
    *,
    stress_engine: str,
    g2p_engine: str,
    threads: int = 1,
    min_confidence: float | None = None,
    stress_policy: str = "preserve",
) -> tuple[StressMarker | None, Phonemizer | None]:
    """Register factories without loading unselected runtimes or models."""

    def lil():
        source = source_checkout(methods / "External/lilstressor-uk", LIL_REVISION)
        import lilstressor

        if not Path(lilstressor.__file__).resolve().is_relative_to(source):
            raise RuntimeError("LilStressor was imported from a different checkout.")
        return LilStressorAdapter(
            model_cache / "lilstressor-uk", threads=threads, min_confidence=min_confidence
        )

    def dictionary():
        source = source_checkout(methods / "External/ukrainian-word-stress", WORD_STRESS_REVISION)
        import ukrainian_word_stress

        if not Path(ukrainian_word_stress.__file__).resolve().is_relative_to(source):
            raise RuntimeError("Ukrainian Word Stress was imported from a different checkout.")
        return UkrainianWordStressAdapter()

    def espeak():
        source = source_checkout(methods / "External/phonemizer", ESPEAK_REVISION)
        import phonemizer

        if not Path(phonemizer.__file__).resolve().is_relative_to(source):
            raise RuntimeError("Phonemizer was imported from a different checkout.")
        return PhonemizerEspeakAdapter(source_revision=ESPEAK_REVISION)

    def ukrainian():
        source = source_checkout(methods / "External/ukrainian-tts-preprocessing", UK_G2P_REVISION)
        from src.phonemizer import UkrainianPhonemizer, processor

        if not Path(processor.__file__).resolve().is_relative_to(source):
            raise RuntimeError("Ukrainian phonemizer was imported from a different checkout.")
        return UkrainianPhonemizerAdapter(UkrainianPhonemizer.phonemize, revision=UK_G2P_REVISION)

    stress_registry = StressEngineRegistry()
    stress_registry.register(LilStressorAdapter.engine_id, lil)
    stress_registry.register(UkrainianWordStressAdapter.engine_id, dictionary)
    g2p_registry = G2PEngineRegistry()
    g2p_registry.register(PhonemizerEspeakAdapter.engine_id, espeak)
    g2p_registry.register(UkrainianPhonemizerAdapter.engine_id, ukrainian)
    stress = (
        StressMarker(
            StressMarkingConfig(engine=stress_engine), tool=StressMarkingTool(stress_registry)
        )
        if stress_engine != "identity"
        else None
    )
    g2p = (
        Phonemizer(
            PhonemizationConfig(engine=g2p_engine, stress_policy=stress_policy),
            tool=PhonemizationTool(g2p_registry),
        )
        if g2p_engine != "identity"
        else None
    )
    return stress, g2p


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text")
    parser.add_argument("--methods", type=Path, default=PACKAGE.parents[1] / "Research/Methods")
    parser.add_argument("--model-cache", type=Path, default=PACKAGE / ".models")
    parser.add_argument(
        "--normalizer",
        choices=("identity", "nemo_uk", "rule_based", "lilnormalizer_uk", "gemma_uk"),
        default="identity",
    )
    parser.add_argument("--nemo-python", type=Path)
    parser.add_argument("--nemo-cache", type=Path)
    parser.add_argument(
        "--stress",
        choices=("identity", "ukrainian_word_stress", "lilstressor_uk"),
        default="lilstressor_uk",
    )
    parser.add_argument(
        "--g2p",
        choices=("identity", "ukrainian_phonemizer", "phonemizer_espeak_uk"),
        default="phonemizer_espeak_uk",
    )
    parser.add_argument(
        "--stress-policy", choices=("preserve", "engine_native", "require"), default="preserve"
    )
    parser.add_argument("--min-confidence", type=float)
    parser.add_argument("--threads", type=int, default=1)
    args = parser.parse_args()
    if args.normalizer == "nemo_uk" and args.nemo_python is None:
        parser.error("--normalizer nemo_uk requires --nemo-python.")
    stress, g2p = pronunciation_stages(
        args.methods,
        args.model_cache,
        stress_engine=args.stress,
        g2p_engine=args.g2p,
        threads=args.threads,
        min_confidence=args.min_confidence,
        stress_policy=args.stress_policy,
    )
    adapter = None
    normalization = None
    try:
        if args.normalizer != "identity":
            registry = create_registry(args.methods, args.model_cache, nemo_python=args.nemo_python)
            adapter = registry.resolve(args.normalizer)
            options = {}
            if args.normalizer == "nemo_uk" and args.nemo_cache:
                options = {"runtime_config": {"cache_dir": str(args.nemo_cache.resolve())}}
            if args.normalizer == "lilnormalizer_uk":
                options = {"threads": args.threads}
            normalization = TextNormalizer(
                NormalizationConfig(engine=args.normalizer, engine_options=options),
                tool=TextNormalizationTool(registry),
            )
        pipeline = Pipeline.from_stages(
            preprocessing=InputPreprocessor(),
            analysis=TextAnalyzer(
                segmenter=RuleSentenceSegmenter(), detector=ContextOnlyDetector()
            ),
            normalization=normalization,
            stress_marking=stress,
            phonemization=g2p,
        )
        document = pipeline.process(args.text, language="uk")
        print(
            json.dumps(
                {
                    "original_text": document.original_text,
                    "text": document.text,
                    "normalization": document.metadata.get("text_normalization"),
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
