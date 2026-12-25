"""Configuration for the supported input preprocessing format."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PreprocessingConfig:
    """Configuration for the P0 Plain Text profile."""

    source_format: str = "plain_text"

    def __post_init__(self) -> None:
        if self.source_format != "plain_text":
            raise ValueError("Stage 01 currently supports only source_format='plain_text'.")
