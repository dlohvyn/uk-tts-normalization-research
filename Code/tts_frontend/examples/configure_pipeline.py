"""Example of adapting a caller-supplied normalization method.

The demonstration function only covers one input. Replace it with the callable
from the selected independent normalization package when composing a real run.
"""

from collections.abc import Callable

from tts_frontend import Pipeline
from tts_frontend.adapters import TextOutputAdapter
from tts_frontend.normalization import (
    EngineCapabilities,
    EngineRegistry,
    NormalizationConfig,
    NormalizationInput,
    NormalizationResult,
    TextNormalizationTool,
    TextNormalizer,
)
from tts_frontend.preprocessing import InputPreprocessor


class NormalizationAdapter:
    def __init__(self, engine_id: str, normalize: Callable[[str], str]) -> None:
        self.engine_id = engine_id
        self._normalize = normalize
        self.capabilities = EngineCapabilities(
            version="example",
            languages=frozenset({"uk"}),
            granularity=frozenset({"segment"}),
            profiles=frozenset({"natural_tts"}),
        )

    def normalize(
        self, data: NormalizationInput, config: NormalizationConfig
    ) -> NormalizationResult:
        return NormalizationResult(
            original_text=data.text,
            normalized_text=self._normalize(data.text),
            engine_id=self.engine_id,
            status="success",
        )


def build_pipeline(adapter: NormalizationAdapter) -> tuple[Pipeline, TextNormalizationTool]:
    registry = EngineRegistry()
    registry.register(adapter.engine_id, lambda: adapter)
    tool = TextNormalizationTool(registry=registry)
    normalizer = TextNormalizer(NormalizationConfig(engine=adapter.engine_id), tool=tool)
    return Pipeline.from_stages(preprocessing=InputPreprocessor(), normalization=normalizer), tool


if __name__ == "__main__":
    adapter = NormalizationAdapter("demo", lambda text: text.replace("25", "двадцять п’ять"))
    pipeline, tool = build_pipeline(adapter)
    document = pipeline.process("25", language="uk")
    print(TextOutputAdapter().adapt(document))
    print(tool.normalize("25", NormalizationConfig(engine=adapter.engine_id)).normalized_text)
