"""Adapter for the Ukrainian Word Stress dictionary API."""

from importlib.metadata import version
from threading import Lock

from ..core.annotations import ProcessingWarning
from ..stress.config import StressMarkingConfig
from ..stress.contracts import (
    ACUTE,
    StressEngineCapabilities,
    StressEngineFailure,
    StressMarkingInput,
    StressMarkingResult,
)
from ..stress.policy import eligible_words


class UkrainianWordStressAdapter:
    engine_id = "ukrainian_word_stress"
    capabilities = StressEngineCapabilities(
        version="1",
        languages=frozenset({"uk"}),
        mixed_language=True,
        uses_language_spans=True,
        uses_annotations=True,
        preserves_existing=True,
        deterministic=True,
    )

    def __init__(self) -> None:
        self._stressifier = None
        self._lock = Lock()
        self._package_version: str | None = None

    def _load(self):
        with self._lock:
            if self._stressifier is None:
                try:
                    from ukrainian_word_stress import (
                        Disambiguation,
                        OnAmbiguity,
                        Stressifier,
                        StressSymbol,
                        __version__,
                    )

                    self._package_version = __version__
                    self._stressifier = Stressifier(
                        disambiguation=Disambiguation.Dictionary,
                        on_ambiguity=OnAmbiguity.Skip,
                        stress_symbol=StressSymbol.CombiningAcuteAccent,
                    )
                except (ImportError, OSError, AttributeError, TypeError) as error:
                    raise StressEngineFailure(
                        "DICTIONARY_UNAVAILABLE",
                        "Install Ukrainian Word Stress and marisa-trie in the frontend environment.",
                    ) from error
            return self._stressifier

    def mark(
        self, input_data: StressMarkingInput, config: StressMarkingConfig
    ) -> StressMarkingResult:
        text = input_data.text
        words = list(eligible_words(input_data, config))
        if not words:
            return StressMarkingResult(
                text,
                text,
                self.engine_id,
                "success",
                diagnostics={"words_examined": 0, "words_marked": 0, "words_unchanged": 0},
            )
        stressify = self._load()
        parts, warnings = [], []
        cursor = 0
        marked_count = 0
        for start, end in words:
            word = text[start:end]
            with self._lock:
                marked = stressify(word)
            if marked.count(ACUTE) > 1:
                warnings.append(
                    ProcessingWarning(
                        "MULTIPLE_MARKS_SKIPPED",
                        "Dictionary returned multiple marks for one word.",
                        (start, end),
                    )
                )
                marked = word
            if marked != word:
                marked_count += 1
            parts.extend((text[cursor:start], marked))
            cursor = end
        parts.append(text[cursor:])
        return StressMarkingResult(
            text,
            "".join(parts),
            self.engine_id,
            "success",
            warnings=warnings,
            diagnostics={
                "words_examined": len(words),
                "words_marked": marked_count,
                "words_unchanged": len(words) - marked_count,
            },
            metadata={
                "package_version": self._package_version,
                "trie_version": version("marisa-trie"),
                "disambiguation": "dictionary",
                "on_ambiguity": "skip",
            },
        )
