from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class FetchCache(Protocol):
    """Cache abstraction. Phase 6a ships an in-memory implementation; Phase 8
    upgrades to a Postgres-backed cache so multi-process runs share state.
    """

    def get(self, key: str) -> Any | None: ...
    def set(self, key: str, value: Any, *, ttl: float | None = None) -> None: ...
    def clear(self) -> None: ...


@dataclass
class InMemoryCache:
    """Process-local cache with per-entry TTL.

    `default_ttl` is in seconds. A `monotonic_clock` hook is exposed for
    tests so they can advance time without sleeping.
    """

    default_ttl: float = 3600.0  # 1 hour
    monotonic_clock: Callable[[], float] = field(default=time.monotonic)
    _store: dict[str, tuple[float, Any]] = field(default_factory=dict, repr=False)

    def get(self, key: str) -> Any | None:
        item = self._store.get(key)
        if item is None:
            return None
        expires_at, value = item
        if self.monotonic_clock() > expires_at:
            del self._store[key]
            return None
        return value

    def set(self, key: str, value: Any, *, ttl: float | None = None) -> None:
        ttl_eff = self.default_ttl if ttl is None else ttl
        self._store[key] = (self.monotonic_clock() + ttl_eff, value)

    def clear(self) -> None:
        self._store.clear()

    def __len__(self) -> int:
        return len(self._store)
