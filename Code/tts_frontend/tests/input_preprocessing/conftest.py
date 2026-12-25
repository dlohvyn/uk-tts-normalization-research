"""Shared fixtures for Stage 01 tests."""

import pytest

from tts_frontend import TextDocument
from tts_frontend.preprocessing import InputPreprocessor


@pytest.fixture
def preprocess_text():
    processor = InputPreprocessor()

    def preprocess(text: str) -> TextDocument:
        return processor.process(TextDocument.from_text(text))

    return preprocess
