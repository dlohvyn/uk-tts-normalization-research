"""Explicit text-only G2P bypass."""

from ..config import PhonemizationConfig
from ..contracts import (
    G2PEngineCapabilities,
    PhonemizationInput,
    PhonemizationResult,
    PhoneticUnit,
)


class IdentityEngine:
    engine_id = "identity"
    capabilities = G2PEngineCapabilities(None, None, None, deterministic=True)

    def available(self, language: str, config: PhonemizationConfig) -> bool:
        return True

    def phonemize(
        self, input_data: PhonemizationInput, config: PhonemizationConfig
    ) -> PhonemizationResult:
        text = input_data.text
        units = (
            [
                PhoneticUnit(
                    0,
                    len(text),
                    text,
                    "RAW_TEXT",
                    input_data.context_language,
                    engine_id=self.engine_id,
                )
            ]
            if text
            else []
        )
        return PhonemizationResult(
            text, units, self.engine_id, "skipped", annotations=input_data.annotations
        )
