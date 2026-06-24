from __future__ import annotations

import httpx

from evaluator.fetchers import LivenessChecker


def _mock(handler) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(handler), follow_redirects=True
    )


def test_liveness_alive_via_head() -> None:
    def handler(request):
        return httpx.Response(200, text="ok")

    c = LivenessChecker(http=_mock(handler))
    alive, reason = c("https://example.com")
    assert alive is True
    assert "HEAD" in reason or "GET" in reason


def test_liveness_head_405_falls_back_to_get() -> None:
    state = {"step": "head"}

    def handler(request):
        if state["step"] == "head" and request.method == "HEAD":
            state["step"] = "get"
            return httpx.Response(405, text="not allowed")
        return httpx.Response(200, text="ok")

    c = LivenessChecker(http=_mock(handler))
    alive, reason = c("https://example.com")
    assert alive is True
    assert "GET" in reason


def test_liveness_404_is_dead() -> None:
    def handler(request):
        return httpx.Response(404)

    c = LivenessChecker(http=_mock(handler))
    alive, reason = c("https://example.com")
    assert alive is False


def test_liveness_empty_url_is_dead() -> None:
    c = LivenessChecker()
    alive, _ = c("")
    assert alive is False


def test_liveness_adds_scheme_if_missing() -> None:
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        return httpx.Response(200)

    c = LivenessChecker(http=_mock(handler))
    c("example.com")
    assert captured["url"].startswith("https://")
