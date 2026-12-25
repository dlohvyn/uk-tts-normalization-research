import unicodedata as ud

import regex

from ...contracts import FeatureProvider

_SCRIPTS = {
    code: regex.compile(rf"\p{{scx={code}}}")
    for code in (
        "Arab",
        "Armn",
        "Cyrl",
        "Deva",
        "Geor",
        "Grek",
        "Hang",
        "Hani",
        "Hebr",
        "Hira",
        "Kana",
        "Latn",
        "Thai",
    )
}


class _CommonFeatures:
    def extract(self, token, context):
        text = context.source_text[token.start : token.end]
        letters = [char for char in text if char.isalpha() and char != "ʼ"]
        if not letters:
            script = "Zinh" if all(ud.category(char).startswith("M") for char in text) else "Zyyy"
        else:
            scripts = [
                code
                for code, pattern in _SCRIPTS.items()
                if all(pattern.fullmatch(char) for char in letters)
            ]
            script = min(scripts, default="Zzzz")
        return {"length": len(text), "script": script}


def register(features):
    features.register(
        FeatureProvider("common.surface", "common", ("length", "script"), _CommonFeatures())
    )
