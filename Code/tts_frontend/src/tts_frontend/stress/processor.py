"""Stage 04 adapter over verified frontend text snapshots."""

from dataclasses import asdict, replace

from ..core import TextDocument
from ..core.annotations import ProcessingWarning
from ..core.snapshots import current_text_layers
from .config import StressMarkingConfig
from .contracts import StressMarkingInput, StressMarkingResult
from .tool import StressMarkingTool
from .validation import validate_input, validate_result


class StressMarker:
    """Apply optional lexical stress to the current pipeline text."""

    def __init__(
        self,
        config: StressMarkingConfig | None = None,
        *,
        tool: StressMarkingTool | None = None,
        enabled: bool = True,
    ) -> None:
        self.config = config if config is not None else StressMarkingConfig()
        self._tool = tool
        self.enabled = enabled

    def process(self, document: TextDocument) -> TextDocument:
        if not self.enabled:
            return document
        if not isinstance(document, TextDocument) or not isinstance(document.text, str):
            raise TypeError("StressMarker expects a TextDocument with string text.")
        if not isinstance(document.metadata, dict):
            raise TypeError("TextDocument.metadata must be a dictionary.")
        data, warnings, missing_required = _current_input(document)
        validate_input(data)
        if missing_required:
            result = validate_result(
                data,
                self.config,
                self.config.engine,
                StressMarkingResult(
                    data.text,
                    data.text,
                    self.config.engine,
                    "failed",
                    warnings=[
                        ProcessingWarning(
                            "REQUIRED_ANNOTATION_UNAVAILABLE",
                            "A required annotation has no trusted coordinates on the current text.",
                        )
                    ],
                    metadata={"engine_invoked": False},
                ),
            )
        else:
            if self._tool is None:
                self._tool = StressMarkingTool()
            result = self._tool.mark(data, self.config)

        state = {
            **asdict(result),
            "schema_version": 1,
            "input_text": data.text,
            "input_coordinate_system": data.source.coordinate_system,
            "input_offset_mapping": data.source.offset_mapping,
            "warnings": [
                *(asdict(warning) for warning in warnings),
                *(asdict(w) for w in result.warnings),
            ],
        }
        metadata = {**document.metadata, "stress_marking": state}
        if result.stressed_text != document.text and "annotations" in metadata:
            state["upstream_annotations"] = metadata.pop("annotations")
        return replace(document, text=result.stressed_text, metadata=metadata)


def _current_input(
    document: TextDocument,
) -> tuple[StressMarkingInput, list[ProcessingWarning], bool]:
    layers = current_text_layers(document, "stress_input")
    return (
        StressMarkingInput(
            document.text,
            context_language=layers.context_language,
            source=layers.source,
            language_spans=layers.language_spans,
            annotations=layers.annotations,
            protected_ranges=layers.protected_ranges,
        ),
        layers.warnings,
        any(
            item.get("required", item.get("kind") != "block") for item in layers.missing_annotations
        ),
    )
