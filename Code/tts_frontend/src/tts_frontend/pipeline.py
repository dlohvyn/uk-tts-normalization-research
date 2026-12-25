"""Sequential execution of independently selected processing components."""

from collections.abc import Iterable, Sequence
from copy import deepcopy
from typing import Any

from .core import Processor, TextDocument
from .core.annotation_policy import (
    AnnotationCompatibilityError,
    AnnotationPolicy,
    prepare_annotations,
)
from .core.annotations import Annotation
from .structured_input import parse_annotated_text


class Pipeline:
    """Run the selected processors in order for each input text."""

    def __init__(
        self,
        processors: Iterable[Processor] = (),
        *,
        annotation_policy: AnnotationPolicy | None = None,
    ) -> None:
        self._processors = tuple(processors)
        if annotation_policy is not None and not isinstance(annotation_policy, AnnotationPolicy):
            raise TypeError("annotation_policy must be an AnnotationPolicy.")
        self._annotation_policy = (
            annotation_policy if annotation_policy is not None else AnnotationPolicy()
        )

    @classmethod
    def from_stages(
        cls,
        *,
        preprocessing: Processor | None = None,
        analysis: Processor | None = None,
        normalization: Processor | None = None,
        stress_marking: Processor | None = None,
        phonemization: Processor | None = None,
        postprocessing: Processor | None = None,
        annotation_policy: AnnotationPolicy | None = None,
    ) -> "Pipeline":
        """Compose explicitly supplied stages in the TTS frontend order."""
        stages = (
            preprocessing,
            analysis,
            normalization,
            stress_marking,
            phonemization,
            postprocessing,
        )
        return cls(
            (stage for stage in stages if stage is not None), annotation_policy=annotation_policy
        )

    def process(
        self,
        text: str,
        *,
        language: str | None = None,
        annotations: Sequence[Annotation | dict[str, Any]] | None = None,
    ) -> TextDocument:
        """Create a document, pass it through every processor, and return it."""
        return self._process(TextDocument.from_text(text, language=language), annotations)

    def process_json(self, source: str) -> TextDocument:
        """Process a versioned JSON request containing text and explicit annotations."""
        document, annotations = parse_annotated_text(source)
        return self._process(document, annotations)

    def _process(
        self,
        document: TextDocument,
        annotations: Sequence[Annotation | dict[str, Any]] | None,
    ) -> TextDocument:
        if annotations is not None:
            active, audit = prepare_annotations(document.text, annotations, self._annotation_policy)
            document.metadata.update(annotations=active, annotation_input=audit)
        for processor in self._processors:
            previous = document
            retained = deepcopy(previous.metadata.get("annotations"))
            previous_text = previous.text
            document = processor.process(previous)
            if not isinstance(document, TextDocument) or not isinstance(document.text, str):
                raise TypeError("Each processor must return a TextDocument with string text.")
            if document.original_text != previous.original_text:
                raise ValueError("A processor changed the original text.")
            if not isinstance(document.metadata, dict):
                raise TypeError("Each processor must return dictionary metadata.")
            if (
                document.text != previous_text
                and retained
                and document.metadata.get("annotations") == retained
            ):
                raise AnnotationCompatibilityError(
                    "Processor changed the text and retained unverified input annotations."
                )
        return document
