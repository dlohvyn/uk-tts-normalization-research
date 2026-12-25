"""Run a selected language detector through Stage 02."""

import argparse
import json
from pathlib import Path

from tts_frontend import Pipeline
from tts_frontend.adapters.fasttext_lid import LID176_FTZ_SHA256, FastTextLanguageDetector
from tts_frontend.adapters.lingua import LinguaLanguageDetector
from tts_frontend.adapters.stanza import StanzaSentenceSegmenter
from tts_frontend.analysis import RuleSentenceSegmenter, TextAnalyzer
from tts_frontend.preprocessing import InputPreprocessor

PACKAGE = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text")
    parser.add_argument("--engine", choices=("lingua", "fasttext"), required=True)
    parser.add_argument("--languages", default="uk,en,ru,pl,de", help="Lingua ISO 639-1 codes")
    parser.add_argument("--model", type=Path, default=PACKAGE / ".models/lid.176.ftz")
    parser.add_argument("--context", default=None, help="Document language hint")
    parser.add_argument("--segmenter", choices=("rules", "stanza"), default="rules")
    parser.add_argument("--stanza-model-dir", type=Path, default=PACKAGE / ".models/stanza")
    args = parser.parse_args()

    if args.engine == "lingua":
        detector = LinguaLanguageDetector(args.languages.split(","))
    else:
        detector = FastTextLanguageDetector(args.model, sha256=LID176_FTZ_SHA256)
    segmenter = (
        StanzaSentenceSegmenter(args.stanza_model_dir)
        if args.segmenter == "stanza"
        else RuleSentenceSegmenter()
    )
    pipeline = Pipeline.from_stages(
        preprocessing=InputPreprocessor(),
        analysis=TextAnalyzer(segmenter=segmenter, detector=detector),
    )
    document = pipeline.process(args.text, language=args.context)
    analysis = document.metadata["text_analysis"]
    print(
        json.dumps(
            {
                "detector": detector.method,
                "segmenter": segmenter.method,
                "primary_language": analysis["primary_language"],
                "languages": analysis["languages"],
                "language_spans": analysis["language_spans"],
                "warnings": analysis["warnings"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
