import re
import unicodedata as ud
from fractions import Fraction

from ...contracts import FeatureProvider, NodeType

_DIGIT, _WORD, _SYMBOL, _SEQUENCE = NodeType

_ROMAN = re.compile(r"M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})")

_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def _roman_value(text):
    if all(0x2160 <= ord(char) <= 0x217F for char in text):
        text = ud.normalize("NFKC", text).upper()
    if text and _ROMAN.fullmatch(text):
        values = [_ROMAN_VALUES[char] for char in text]
        return sum(
            -value if value < next_value else value
            for value, next_value in zip(values, [*values[1:], 0])
        )
    return None


class _StructuralFeatures:
    def extract(self, token, context):
        text = context.source_text[token.start : token.end]
        result = {"unicode_categories": sorted({ud.category(char) for char in text})}
        if text.isupper():
            result["case"] = "upper"
        elif text.islower():
            result["case"] = "lower"
        elif text.istitle():
            result["case"] = "title"
        elif any(char.islower() or char.isupper() for char in text):
            result["case"] = "mixed"

        if token.type is _DIGIT:
            result["ascii_digits"] = "".join(str(ud.decimal(char)) for char in text)
            result["fullwidth_digits"] = all("０" <= char <= "９" for char in text)
        elif token.type is _WORD:
            roman = _roman_value(text)
            if roman is not None:
                result["roman_value"] = roman
        else:
            name = ud.name(text, "") if len(text) == 1 else ""
            if name.startswith("VULGAR FRACTION"):
                fraction = Fraction(ud.numeric(text)).limit_denominator(1000)
                result["fraction"] = {
                    "numerator": fraction.numerator,
                    "denominator": fraction.denominator,
                }
            elif name.startswith(("SUPERSCRIPT", "SUBSCRIPT")) and text.isdigit():
                script = "superscript" if name.startswith("SUPERSCRIPT") else "subscript"
                result.update({script: True, "digit_value": ud.digit(text)})
            else:
                roman = _roman_value(text)
                if roman is not None:
                    result["roman_value"] = roman
        return result


def register(features):
    features.register(
        FeatureProvider(
            "structural.unicode",
            "structural",
            (
                "unicode_categories",
                "case",
                "ascii_digits",
                "fullwidth_digits",
                "roman_value",
                "fraction",
                "superscript",
                "subscript",
                "digit_value",
            ),
            _StructuralFeatures(),
        )
    )
