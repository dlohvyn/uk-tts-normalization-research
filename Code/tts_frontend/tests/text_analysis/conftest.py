"""Deterministic tests exercise the real resolver with controlled model scores."""

import pytest

from tts_frontend import TextDocument
from tts_frontend.analysis import AnalysisConfig, RuleSentenceSegmenter, TextAnalyzer
from tts_frontend.preprocessing import InputPreprocessor


class FixtureDetector:
    method = "fixture"

    def rank(self, texts):
        evidence = {
            "погода": "uk",
            "arrived": "en",
            "english": "en",
            "back": "en",
            "price": "en",
            "years": "en",
            "dzień": "pl",
            "morgen": "de",
            "доброе": "ru",
            "bonjour": "fr",
        }
        return [
            [(evidence[word], 0.95) for word in text.lower().split() if word in evidence][:1]
            for text in texts
        ]


@pytest.fixture
def analyze():
    def run(text, *, annotations=None, language=None, config=None, **backends):
        document = TextDocument.from_text(text, language=language)
        document = InputPreprocessor().process(document)
        if annotations is not None:
            document.metadata["annotations"] = annotations
        backends.setdefault("segmenter", RuleSentenceSegmenter())
        if "resolver" not in backends:
            backends.setdefault("detector", FixtureDetector())
        return TextAnalyzer(config or AnalysisConfig(), **backends).process(document)

    return run
