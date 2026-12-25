"""Ukrainian IPA adapter for Phonemizer with the eSpeak NG backend."""

from threading import Lock

import regex

from ..core.annotations import ProcessingWarning
from ..phonemization.config import PhonemizationConfig
from ..phonemization.contracts import (
    ACUTE,
    G2PEngineCapabilities,
    G2PEngineError,
    PhonemizationInput,
    PhonemizationResult,
    PhoneticUnit,
)

CODE_REVISION = "7fcf1b4631fac4580f94f65b4d6515b9fe276448"
PROFILE = "phonemizer-espeak-ng-uk-ipa-v1"
_UK = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя"
_UK_VOWELS = frozenset("аеєиіїоуюя")
_IPA_VOWELS = frozenset("ɑɐəɛɪiɨoeɔuʊaɯɤæɜɞɵʌɒɘɚ")
_INVALID = regex.compile(rf"(?i)[^\s\p{{P}}{_UK}{ACUTE}ʼ]")
_WORD = regex.compile(rf"(?i)[{_UK}{ACUTE}]+(?:['’ʼ][{_UK}{ACUTE}]+)*")
_SWITCH = regex.compile(r"\([a-z]{2,3}(?:[-_][a-z0-9]+)?\)")
_SEPARATOR = "|"


def _with_annotations(text: str, annotations: list[dict]) -> str:
    positions = {
        item["vowel_offset"] + 1
        for item in annotations
        if text[item["vowel_offset"] + 1 : item["vowel_offset"] + 2] != ACUTE
    }
    for point in sorted(positions, reverse=True):
        text = text[:point] + ACUTE + text[point:]
    return text


def _verify_stress(text: str, native: str) -> None:
    """Accept only unambiguous one-to-one word and vowel alignment."""
    words = list(_WORD.finditer(text))
    outputs = [part.strip() for part in regex.split(r"[|\n]+", native) if part.strip()]
    if len(words) != len(outputs):
        raise G2PEngineError(
            "EXPLICIT_STRESS_UNVERIFIABLE", "eSpeak word boundaries do not match the input."
        )
    for word, output in zip(words, outputs, strict=True):
        surface = word[0]
        if ACUTE not in surface:
            continue
        if surface.count(ACUTE) != 1 or output.count("ˈ") != 1:
            raise G2PEngineError(
                "EXPLICIT_STRESS_UNVERIFIABLE", "A unique primary stress could not be verified."
            )
        mark = surface.index(ACUTE)
        if mark == 0 or surface[mark - 1].lower() not in _UK_VOWELS:
            raise G2PEngineError(
                "INVALID_STRESS_MARK", "A stress mark must follow a Ukrainian vowel."
            )
        expected = sum(c.lower() in _UK_VOWELS for c in surface[: mark - 1])
        source_vowels = sum(c.lower() in _UK_VOWELS for c in surface)
        ipa_vowels = sum(c in _IPA_VOWELS for c in output)
        actual = sum(c in _IPA_VOWELS for c in output.split("ˈ", 1)[0])
        if source_vowels != ipa_vowels:
            raise G2PEngineError(
                "EXPLICIT_STRESS_UNVERIFIABLE", "Ukrainian and IPA vowel counts differ."
            )
        if expected != actual:
            raise G2PEngineError(
                "EXPLICIT_STRESS_UNSUPPORTED",
                "eSpeak NG chose a different stress than the supplied mark.",
            )


class PhonemizerEspeakAdapter:
    engine_id = "phonemizer_espeak_uk"
    capabilities = G2PEngineCapabilities(
        frozenset({"uk"}),
        "ipa",
        PROFILE,
        supports_explicit_stress=True,
        predicts_stress=True,
        preserves_punctuation=None,
        returns_word_boundaries=True,
        deterministic=True,
    )

    def __init__(self, *, source_revision: str | None = None, preserve_punctuation: bool = True):
        if type(preserve_punctuation) is not bool:
            raise TypeError("preserve_punctuation must be boolean.")
        self._revision = source_revision
        self._punctuation = preserve_punctuation
        self._runtime = None
        self._lock = Lock()

    def _load(self):
        with self._lock:
            if self._runtime is None:
                try:
                    import phonemizer
                    from phonemizer.backend import EspeakBackend
                    from phonemizer.separator import Separator

                    if not EspeakBackend.is_available() or not EspeakBackend.is_espeak_ng():
                        raise RuntimeError("eSpeak NG is unavailable.")
                    version = EspeakBackend.version()
                    if "uk" not in EspeakBackend.supported_languages():
                        raise RuntimeError("The Ukrainian eSpeak NG voice is unavailable.")
                    self._runtime = (
                        phonemizer.phonemize,
                        Separator,
                        {
                            "phonemizer": phonemizer.__version__,
                            "espeak_ng": ".".join(map(str, version)),
                        },
                    )
                except (ImportError, OSError, RuntimeError, AttributeError) as error:
                    raise G2PEngineError(
                        "ENGINE_OR_VOICE_UNAVAILABLE",
                        "Install Phonemizer and the eSpeak NG shared library with the Ukrainian voice.",
                    ) from error
            return self._runtime

    def available(self, language: str, config: PhonemizationConfig) -> bool:
        if language.split("-")[0] != "uk":
            return False
        try:
            self._load()
        except G2PEngineError:
            return False
        return True

    def phonemize(
        self, input_data: PhonemizationInput, config: PhonemizationConfig
    ) -> PhonemizationResult:
        source = input_data.text
        if _INVALID.search(source):
            raise G2PEngineError("UNSUPPORTED_GRAPHEMES", "Text is outside the Ukrainian profile.")
        text = (
            source.replace(ACUTE, "")
            if config.stress_policy == "engine_native"
            else _with_annotations(source, input_data.stress_annotations or [])
        )
        phonemize, separator, versions = self._load()
        native = phonemize(
            text,
            language="uk",
            backend="espeak",
            separator=separator(phone="", word=_SEPARATOR, syllable=""),
            strip=True,
            preserve_punctuation=self._punctuation,
            with_stress=True,
            language_switch="keep-flags",
            words_mismatch="ignore",
            njobs=1,
        )
        if not isinstance(native, str) or not regex.search(r"\p{L}", native):
            raise G2PEngineError("INVALID_G2P_RESPONSE", "eSpeak returned no phonetic text.")
        if _SWITCH.search(native):
            raise G2PEngineError(
                "LANGUAGE_SWITCH_UNSUPPORTED", "eSpeak switched to another language."
            )
        if ACUTE in text:
            _verify_stress(text, native)
        metadata = {
            **versions,
            "profile": PROFILE,
            "source_revision": self._revision,
            "locale": "uk",
            "backend": "espeak",
            "with_stress": True,
            "preserve_punctuation": self._punctuation,
            "explicit_stress": "verified_native" if ACUTE in text else "native",
        }
        input_words = len(_WORD.findall(text))
        output_words = sum(
            bool(regex.search(r"\p{L}", part)) for part in regex.split(r"[|\n]+", native)
        )
        warnings = []
        if input_words != output_words:
            warnings.append(
                ProcessingWarning(
                    "G2P_WORD_ALIGNMENT_UNVERIFIABLE",
                    "The number of native phonetic words differs from the input.",
                )
            )
        unit = PhoneticUnit(
            0,
            len(source),
            native.replace(_SEPARATOR, " "),
            "PHONEMES",
            input_data.context_language,
            "ipa",
            self.engine_id,
            metadata=metadata,
        )
        return PhonemizationResult(
            source,
            [unit],
            self.engine_id,
            "partial" if warnings else "success",
            warnings=warnings,
            diagnostics={"input_words": input_words, "output_words": output_words},
            metadata=metadata,
        )
