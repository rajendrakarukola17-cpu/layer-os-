from __future__ import annotations

import datetime
import email.utils
import sys
import threading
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


def test_retry_after_accepts_http_date():
    now = datetime.datetime(2026, 12, 16, 12, 0, tzinfo=datetime.timezone.utc)
    retry_at = now + datetime.timedelta(seconds=7)
    header = email.utils.format_datetime(retry_at, usegmt=True)
    assert router._retry_after_seconds(header, now=now) == 7.0


def test_router_cancel_pending_requests_reaches_active_ask_context():
    session = _Session([_Response(503)])
    instance = router.CelinaRouter.__new__(router.CelinaRouter)
    instance._request_cancel_lock = threading.Lock()
    instance._active_request_cancel_events = set()
    instance._http = session
    entered = threading.Event()
    release = threading.Event()
    captured: list[threading.Event] = []

    def active_ask(self, text):
        cancel_event = router._HTTP_REQUEST_CANCEL_EVENT.get()
        assert cancel_event is not None
        captured.append(cancel_event)
        entered.set()
        release.wait(timeout=2)
        return router.CelinaRouter._post_with_retry(
            self, "https://example.invalid", {}, timeout=1, retries=2
        ), "test"

    failures: list[Exception] = []

    def call_ask() -> None:
        try:
            router._trace_pipeline(active_ask)(instance, "test")
        except RuntimeError as exc:
            failures.append(exc)

    worker = threading.Thread(target=call_ask, daemon=True)
    worker.start()
    try:
        assert entered.wait(timeout=1)
        assert router.CelinaRouter.cancel_pending_requests(instance) == 1
        assert captured[0].is_set()
    finally:
        release.set()
        worker.join(timeout=2)
    assert not worker.is_alive()
    assert len(failures) == 1 and "cancelled" in str(failures[0]).lower()
    assert session.calls == 0
    assert instance._active_request_cancel_events == set()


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
