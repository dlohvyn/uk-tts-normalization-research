"""Public package import checks."""

from tts_frontend import Pipeline, TextDocument
from tts_frontend.adapters import TextOutputAdapter
from tts_frontend.analysis import TextAnalyzer
from tts_frontend.normalization import TextNormalizer
from tts_frontend.phonemization import Phonemizer
from tts_frontend.postprocessing import OutputPostprocessor
from tts_frontend.preprocessing import InputPreprocessor
from tts_frontend.stress import StressMarker


def test_public_components_are_importable() -> None:
    assert Pipeline
    assert TextDocument
    assert InputPreprocessor
    assert TextAnalyzer
    assert TextNormalizer
    assert StressMarker
    assert Phonemizer
    assert OutputPostprocessor
    assert TextOutputAdapter
