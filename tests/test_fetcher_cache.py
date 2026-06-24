from __future__ import annotations

from evaluator.fetchers import FetchCache, InMemoryCache


def test_cache_satisfies_protocol() -> None:
    c = InMemoryCache()
    assert isinstance(c, FetchCache)


def test_cache_get_returns_none_when_missing() -> None:
    c = InMemoryCache()
    assert c.get("k") is None


def test_cache_set_then_get() -> None:
    c = InMemoryCache()
    c.set("k", {"v": 1})
    assert c.get("k") == {"v": 1}


def test_cache_per_entry_ttl_expires() -> None:
    clock = [0.0]
    c = InMemoryCache(monotonic_clock=lambda: clock[0])
    c.set("k", "v", ttl=10.0)
    clock[0] = 5.0
    assert c.get("k") == "v"
    clock[0] = 11.0
    assert c.get("k") is None
    assert len(c) == 0


def test_cache_default_ttl_applied_when_none_passed() -> None:
    clock = [0.0]
    c = InMemoryCache(default_ttl=2.0, monotonic_clock=lambda: clock[0])
    c.set("k", "v")
    clock[0] = 3.0
    assert c.get("k") is None


def test_cache_clear() -> None:
    c = InMemoryCache()
    c.set("a", 1)
    c.set("b", 2)
    c.clear()
    assert c.get("a") is None
    assert len(c) == 0
