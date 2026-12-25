import json
from importlib.resources import files


def register_language_resources(language, resources):
    data = json.loads(
        files("uk_custom_cascade_tn.normalization.span_detection")
        .joinpath(f"resources/{language}.json")
        .read_text(encoding="utf-8")
    )
    for key, value in data.items():
        resources.register(f"{language}.{key}", value)


def register_common_resources(resources):
    data = json.loads(
        files("uk_custom_cascade_tn.normalization.span_detection")
        .joinpath("resources/common.json")
        .read_text(encoding="utf-8")
    )
    for key, value in data.items():
        resources.register(f"common.{key}", value)
