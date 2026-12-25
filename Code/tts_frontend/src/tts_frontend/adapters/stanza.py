"""Sentence segmentation using a locally installed Stanza tokenizer model."""

from pathlib import Path
from threading import Lock

from ..analysis.contracts import ProtectedRange, Span
from ..analysis.segmentation import _hard_ends, trim, validate_sentences


class StanzaSentenceSegmenter:
    """Produce original document offsets and preserve hard protected ranges."""

    method = "stanza"

    def __init__(self, model_dir: str | Path, *, language: str = "uk", package: str = "default"):
        self.model_dir = Path(model_dir).expanduser().resolve()
        self.language = language
        self.package = package
        self._pipeline = None
        self._lock = Lock()

    def _load(self):
        if self._pipeline is None:
            import stanza

            self._pipeline = stanza.Pipeline(
                lang=self.language,
                dir=str(self.model_dir),
                package=self.package,
                processors="tokenize",
                use_gpu=False,
                download_method=None,
                verbose=False,
            )
        return self._pipeline

    def segment(self, text: str, block: Span, protected: list[ProtectedRange]) -> list[Span]:
        start, end = block
        if not text[start:end].strip():
            return []
        with self._lock:
            document = self._load()(text[start:end])
        spans = [
            trim(text, start + sentence.tokens[0].start_char, start + sentence.tokens[-1].end_char)
            for sentence in document.sentences
            if sentence.tokens
        ]
        validate_sentences(text, block, spans, [])
        hard_end = _hard_ends(protected)
        merged: list[Span] = []
        for left, right in spans:
            if merged and hard_end(merged[-1][1]) > merged[-1][1]:
                merged[-1] = (merged[-1][0], right)
            else:
                merged.append((left, right))
        validate_sentences(text, block, merged, protected)
        return merged
