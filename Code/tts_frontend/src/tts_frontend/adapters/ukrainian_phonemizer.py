"""Adapter for the independent Ukrainian phonemizer from Senyk et al."""

from collections.abc import Callable

import regex

from ..phonemization.config import PhonemizationConfig
from ..phonemization.contracts import (
    ACUTE,
    G2PEngineCapabilities,
    G2PEngineError,
    PhonemizationInput,
    PhonemizationResult,
    PhoneticUnit,
)

PROFILE = "senyk-uk-allophonic-v1"
ALPHABET = f"custom:{PROFILE}"
_UK_LETTERS = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя"
_UK_VOWELS = "аеєиіїоуюя"
_INVALID = regex.compile(rf"(?i)[^\s\p{{P}}{_UK_LETTERS}{ACUTE}ʼ]")
_SHIFTED_STRESS = regex.compile(rf"{ACUTE}[{_UK_VOWELS}]", regex.IGNORECASE)
_NATIVE_APOSTROPHES = str.maketrans({"ʼ": "'", "’": "'"})


class UkrainianPhonemizerAdapter:
    engine_id = "ukrainian_phonemizer"
    capabilities = G2PEngineCapabilities(
        frozenset({"uk"}),
        ALPHABET,
        PROFILE,
        supports_explicit_stress=True,
        preserves_punctuation=False,
        deterministic=True,
        override_pattern=r"[ɑɛɪioubdfgɦʒzkɫlmnprstvw xʃʦʣʧʤjʲ'.,!?\s]+",
    )

    def __init__(self, phonemize: Callable[[str], str], *, revision: str | None = None):
        if not callable(phonemize):
            raise TypeError(
                "Supply UkrainianPhonemizer.phonemize from the selected implementation."
            )
        self._phonemize = phonemize
        self._revision = revision

    def available(self, language: str, config: PhonemizationConfig) -> bool:
        return language.split("-")[0] == "uk"

    def phonemize(
        self, input_data: PhonemizationInput, config: PhonemizationConfig
    ) -> PhonemizationResult:
        source = input_data.text
        text = source.translate(_NATIVE_APOSTROPHES)
        if _INVALID.search(text):
            raise G2PEngineError("UNSUPPORTED_GRAPHEMES", "Text is outside the Ukrainian rules.")
        if config.stress_policy == "engine_native":
            text = text.replace(ACUTE, "")
        else:
            insertions = {
                item["vowel_offset"] + 1
                for item in input_data.stress_annotations or []
                if text[item["vowel_offset"] + 1 : item["vowel_offset"] + 2] != ACUTE
            }
            for point in sorted(insertions, reverse=True):
                text = text[:point] + ACUTE + text[point:]
            # The pinned rules move an acute before a vowel onto that following vowel.
            if _SHIFTED_STRESS.search(text):
                raise G2PEngineError(
                    "EXPLICIT_STRESS_UNSUPPORTED",
                    "The Ukrainian rules can relocate stress between adjacent vowels.",
                )
        value = self._phonemize(text)
        if not isinstance(value, str):
            raise G2PEngineError("INVALID_G2P_RESPONSE", "The phonemizer must return a string.")
        if value.count("'") != text.count(ACUTE):
            raise G2PEngineError(
                "EXPLICIT_STRESS_UNSUPPORTED", "The Ukrainian rules lost an explicit stress mark."
            )
        metadata = {"profile": PROFILE, "revision": self._revision, "locale": "uk"}
        unit = PhoneticUnit(
            0,
            len(source),
            value,
            "PHONEMES",
            input_data.context_language,
            ALPHABET,
            self.engine_id,
            metadata=metadata,
        )
        return PhonemizationResult(source, [unit], self.engine_id, "success", metadata=metadata)
