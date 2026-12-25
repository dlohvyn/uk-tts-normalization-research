"""Bridge a callable that operates on the shared document contract."""

from collections.abc import Callable

from ..core import TextDocument


class DocumentAdapter:
    """Adapt a caller-supplied document function to the Processor protocol."""

    def __init__(self, process: Callable[[TextDocument], TextDocument]) -> None:
        if not callable(process):
            raise TypeError("A callable document processor is required.")
        self._process = process

    def process(self, document: TextDocument) -> TextDocument:
        return self._process(document)
