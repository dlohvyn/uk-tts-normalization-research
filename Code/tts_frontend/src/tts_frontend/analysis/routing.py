"""Capability declarations and route hints for downstream processing."""

from ..core.languages import language_tag
from .config import STAGES, AnalysisConfig


class LanguageRoutes:
    def __init__(self, config: AnalysisConfig):
        self.capabilities = {
            language_tag(code): frozenset(stages) for code, stages in config.capabilities.items()
        }
        self.fallback = config.unsupported_language_policy
        self.default = language_tag(config.default_context_language)
        self.missing: set[tuple[str, str, str]] = set()

    def _available(self, language: str, capability: str) -> bool:
        return capability in (
            self.capabilities.get(language, self.capabilities.get(language.split("-")[0], ()))
        )

    def hints(
        self, normalization: str | None, pronunciation: str | None
    ) -> dict[str, dict[str, str | None]]:
        routes = {}
        for stage in STAGES:
            language = normalization if stage == "normalization" else pronunciation
            if language is None or language in {"und", "zxx"}:
                routes[stage] = {"language": None, "action": "passthrough"}
                continue
            if self._available(language, stage):
                routes[stage] = {"language": language, "action": "processor"}
                continue
            fallback_language = language
            action = "passthrough"
            if self.fallback == "strict":
                raise ValueError(f"No {stage} capability for language {language!r}.")
            if self.fallback == "host_language" and self._available(self.default, stage):
                fallback_language, action = self.default, "host_language"
            if self.fallback == "backend_native" and self._available(language, "backend_native"):
                action = "backend_native"
            self.missing.add((language, stage, action))
            routes[stage] = {"language": fallback_language, "action": action}
        return routes
