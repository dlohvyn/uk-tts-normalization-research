"""Shared lazy registry for independently configured frontend engines."""

from collections.abc import Callable
from threading import Lock
from typing import Protocol


class Engine[C](Protocol):
    @property
    def engine_id(self) -> str: ...

    @property
    def capabilities(self) -> C: ...


class LazyEngineRegistry[C, E: Engine]:
    def __init__(
        self,
        capabilities_type: type[C],
        config_error: type[ValueError],
        *,
        label: str,
    ) -> None:
        self._capabilities_type = capabilities_type
        self._config_error = config_error
        self._label = label
        self._factories: dict[str, Callable[[], E]] = {}
        self._engines: dict[str, E] = {}
        self._lock = Lock()

    def register(self, engine_id: str, factory: Callable[[], E]) -> None:
        if not isinstance(engine_id, str) or not engine_id.strip() or not callable(factory):
            raise self._config_error("Register a nonempty ID and a callable factory.")
        with self._lock:
            if engine_id in self._factories:
                raise self._config_error(f"Engine already registered: {engine_id!r}")
            self._factories[engine_id] = factory

    def list_engines(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._factories))

    def resolve(self, engine_id: str) -> E:
        with self._lock:
            if engine_id not in self._factories:
                raise self._config_error(f"Unknown {self._label} engine: {engine_id!r}")
            if engine_id not in self._engines:
                engine = self._factories[engine_id]()
                if engine.engine_id != engine_id or not isinstance(
                    engine.capabilities, self._capabilities_type
                ):
                    raise self._config_error(f"Invalid factory for {engine_id!r}.")
                self._engines[engine_id] = engine
            return self._engines[engine_id]

    def describe_engine(self, engine_id: str) -> C:
        return self.resolve(engine_id).capabilities
