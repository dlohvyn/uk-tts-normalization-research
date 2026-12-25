"""Language rankings from the optional Lingua Python bindings."""

from collections.abc import Sequence
from threading import Lock

from ..core.languages import language_tag


class LinguaLanguageDetector:
    """Rank languages using Lingua's confidence values."""

    method = "lingua"

    def __init__(self, languages: Sequence[str] | None = None, *, top_k: int = 3):
        if type(top_k) is not int or top_k < 2:
            raise ValueError("top_k must be at least two for the language margin.")
        if isinstance(languages, (str, bytes)):
            raise TypeError("Supply a sequence of ISO 639-1 language codes.")
        self.languages = (
            tuple(language_tag(code) for code in languages) if languages is not None else None
        )
        if self.languages is not None and (
            len(set(self.languages)) < 2
            or len(set(self.languages)) != len(self.languages)
            or any(len(code) != 2 for code in self.languages)
        ):
            raise ValueError("Supply at least two distinct ISO 639-1 language codes.")
        self.top_k = top_k
        self._detector = None
        self._lock = Lock()

    def _load(self):
        with self._lock:
            if self._detector is None:
                from lingua import IsoCode639_1, Language, LanguageDetectorBuilder

                if self.languages is None:
                    builder = LanguageDetectorBuilder.from_all_languages()
                else:
                    selected = []
                    for code in self.languages:
                        try:
                            iso = getattr(IsoCode639_1, code.upper())
                            selected.append(Language.from_iso_code_639_1(iso))
                        except AttributeError as error:
                            raise ValueError(f"Lingua does not support {code!r}.") from error
                    builder = LanguageDetectorBuilder.from_languages(*selected)
                self._detector = builder.build()
            return self._detector

    def rank(self, texts: list[str]) -> list[list[tuple[str, float]]]:
        if not isinstance(texts, list) or any(not isinstance(text, str) for text in texts):
            raise TypeError("rank expects a list of strings.")
        if not any(text.strip() for text in texts):
            return [[] for _ in texts]
        detector = self._load()
        result = []
        for text in texts:
            if not any(character.isalpha() for character in text):
                result.append([])
                continue
            values = detector.compute_language_confidence_values(text)
            result.append(
                [
                    (value.language.iso_code_639_1.name.lower(), float(value.value))
                    for value in values[: self.top_k]
                    if value.language.iso_code_639_1 is not None
                ]
            )
        return result
