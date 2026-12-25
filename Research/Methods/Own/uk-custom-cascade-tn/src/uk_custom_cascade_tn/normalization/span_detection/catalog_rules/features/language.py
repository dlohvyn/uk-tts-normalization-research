import unicodedata as ud
from dataclasses import dataclass

from ...contracts import NodeType

_DIGIT, _WORD, _SYMBOL, _SEQUENCE = NodeType


@dataclass(frozen=True, slots=True)
class _LanguageFeatures:
    lang: str

    def extract(self, token, context):
        if token.type is not _WORD:
            return {}
        text = context.source_text[token.start : token.end]
        letters = [
            char
            for char in ud.normalize("NFC", text).lower()
            if char not in "'’ʼ" and not ud.category(char).startswith("M")
        ]
        alphabet = context.resources.get(f"{self.lang}.alphabet")
        if not letters or not all(char in alphabet for char in letters):
            return {}
        vowels = context.resources.get(f"{self.lang}.vowels")
        has_vowels = any(char in vowels for char in letters)
        return {
            f"{self.lang}.has_vowels": has_vowels,
            f"{self.lang}.consonant_only": not has_vowels
            and any(char not in "ь" for char in letters),
        }
