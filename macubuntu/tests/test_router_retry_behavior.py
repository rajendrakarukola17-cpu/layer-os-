from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "features" / "celina"))

from celina_pkg import router  # noqa: E402


class _Response:
    def __init__(self, status: int, retry_after: str = "") -> None:
        self.status_code = status
        self.headers = {"Retry-After": retry_after} if retry_after else {}
        self.closed = False

    def close(self) -> None:
        self.closed = True


class _Session:
    def __init__(self, responses: list[_Response]) -> None:
        self.responses = iter(responses)
        self.calls = 0

    def post(self, *_args, **_kwargs) -> _Response:
        self.calls += 1
        return next(self.responses)


def test_retry_honors_retry_after_before_next_attempt(monkeypatch):
    first = _Response(429, "4")
    final = _Response(200)
    session = _Session([first, final])
    waits: list[float] = []

    class Cancel:
        def is_set(self) -> bool:
            return False

        def wait(self, seconds: float) -> bool:
            waits.append(seconds)
            return False

    monkeypatch.setattr(router.random, "uniform", lambda low, _high: low)
    fake_router = SimpleNamespace(_http=session)
    result = router.CelinaRouter._post_with_retry(
        fake_router, "https://example.invalid", {}, timeout=1, retries=2,
        cancel_event=Cancel(),
    )
    assert result is final
    assert first.closed
    assert waits == [4.0]
    assert session.calls == 2


def test_retry_wait_is_interruptible_by_cancel_event():
    session = _Session([_Response(503)])

    class Cancel:
        def is_set(self) -> bool:
            return False

        def wait(self, _seconds: float) -> bool:
            return True

    fake_router = SimpleNamespace(_http=session)
    with pytest.raises(RuntimeError, match="retry cancelled"):
        router.CelinaRouter._post_with_retry(
            fake_router, "https://example.invalid", {}, timeout=1, retries=2,
            cancel_event=Cancel(),
        )
    assert session.calls == 1
