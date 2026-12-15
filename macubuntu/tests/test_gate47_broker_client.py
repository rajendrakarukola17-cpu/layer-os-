"""Broker command-channel client tests (fake in-process broker server).

Pins the fail-closed contract of `approval_broker_client`: a healthy
broker answers health/request/execute on ONE persistent connection
(grants are connection-bound daemon-side); a missing, broken, or
malformed peer yields None/False everywhere — never an exception and
never a grant.
"""

from __future__ import annotations

import base64
import socket
import threading
from pathlib import Path

import pytest

from celina_pkg import approval
from celina_pkg.approval_broker_client import BrokerCommandClient, default_command_socket
from celina_pkg.approval_transport import read_message, send_message

_GRANT = "a" * 64
_CANONICAL = base64.b64encode(b'{"tool":"test_echo"}').decode()


class _FakeBroker:
    """Minimal command-socket server speaking the daemon framing."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._srv: socket.socket | None = None

    def __enter__(self) -> _FakeBroker:
        self._srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._srv.bind(str(self.path))
        self._srv.listen(4)
        self._srv.settimeout(0.5)
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        if self._srv is not None:
            self._srv.close()

    def _serve(self) -> None:
        assert self._srv is not None  # noqa: S101 - set in __enter__
        while not self._stop.is_set():
            try:
                conn, _ = self._srv.accept()
            except (TimeoutError, OSError):
                continue
            with conn:
                conn.settimeout(10.0)
                try:
                    while not self._stop.is_set():
                        msg = read_message(conn)
                        op = msg.get("op")
                        if op == "health":
                            reply = {"ok": True, "version": "fake-1"}
                        elif op == "request":
                            if msg.get("tool") == "test_echo":
                                reply = {
                                    "ok": True,
                                    "grant": _GRANT,
                                    "canonical_bytes_b64": _CANONICAL,
                                }
                            else:
                                reply = {"ok": False, "error": "unknown_tool"}
                        elif op == "execute":
                            reply = {
                                "ok": True,
                                "dispatched": msg.get("grant") == _GRANT,
                            }
                        else:
                            reply = {"ok": False, "error": "unknown_op"}
                        send_message(conn, reply)
                except Exception:  # noqa: BLE001 - fake server: drop conn on any error
                    continue


@pytest.fixture()
def fake_broker(tmp_path: Path):
    sock = tmp_path / "cmd.sock"
    with _FakeBroker(sock) as broker:
        yield broker, sock


def test_client_health_request_execute_on_one_connection(fake_broker) -> None:
    _broker, sock_path = fake_broker
    with BrokerCommandClient(sock_path, timeout=5.0) as client:
        health = client.health()
        assert health is not None and health.get("ok") is True
        grant = client.request("test_echo", {"target": "x"})
        assert grant is not None
        assert grant["grant"] == _GRANT
        assert grant["canonical_bytes_b64"] == _CANONICAL
        assert client.execute(grant["grant"], grant["canonical_bytes_b64"]) is True
        # Wrong grant fails closed (broker-side dispatched=false).
        assert client.execute("f" * 64, _CANONICAL) is False
        # Unknown tool is denied by the broker and surfaced as None.
        assert client.request("does_not_exist", {}) is None


def test_client_missing_socket_fails_closed(tmp_path: Path) -> None:
    missing = tmp_path / "nope.sock"
    with BrokerCommandClient(missing, timeout=2.0) as client:
        assert client.health() is None
        assert client.request("test_echo", {}) is None
        assert client.execute(_GRANT, _CANONICAL) is False


def test_client_rejects_bad_arguments(fake_broker) -> None:
    _broker, sock_path = fake_broker
    with BrokerCommandClient(sock_path, timeout=5.0) as client:
        assert client.request("", {}) is None
        assert client.request("test_echo", None) is None  # type: ignore[arg-type]
        assert client.execute("", _CANONICAL) is False
        assert client.execute(_GRANT, "") is False


def test_default_command_socket_env_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom = tmp_path / "custom.sock"
    monkeypatch.setenv("CELINA_APPROVAL_BROKER_CMD_SOCKET", str(custom))
    assert default_command_socket() == custom


def test_approval_broker_available_gating(fake_broker, monkeypatch: pytest.MonkeyPatch) -> None:
    _broker, sock_path = fake_broker
    monkeypatch.setenv("CELINA_APPROVAL_BROKER_CMD_SOCKET", str(sock_path))
    # Broker mode off (default): always False, never probes.
    monkeypatch.delenv("CELINA_APPROVAL_BROKER_MODE", raising=False)
    assert approval.approval_broker_available() is False
    # Broker mode on + healthy fake broker: True (probe only — dispatch
    # still requires a grant; tools/router.py keeps its deny gate).
    monkeypatch.setenv("CELINA_APPROVAL_BROKER_MODE", "1")
    assert approval.approval_broker_available() is True
    # Broker mode on + socket gone: fail closed.
    monkeypatch.setenv("CELINA_APPROVAL_BROKER_CMD_SOCKET", str(sock_path) + ".gone")
    assert approval.approval_broker_available() is False
