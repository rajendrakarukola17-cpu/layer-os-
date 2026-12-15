"""Router-side command-channel client for the Celina approval broker.

The broker daemon (`approval_broker_daemon.py`) is a separate-process trust
boundary: it alone holds the issuer key and dispatches registered actions.
This client is the only router-side speaker for its command socket:

* ``health``  -> liveness probe (a healthy reply grants no authority)
* ``request`` -> blocks until the trusted UI decides; returns a one-use grant
* ``execute`` -> spends the grant on the broker side

Grants are bound to the requesting **connection** (daemon-enforced), so one
client instance holds one persistent socket for request+execute. Every
failure mode (missing socket, timeout, malformed frame, peer rejection)
fails closed: health -> None, request -> None, execute -> False.

This module grants nothing by itself. ``approval.approval_broker_available``
probes health only when broker mode is explicitly enabled in the
environment, and Tier-2 dispatch remains denied until a reviewed
grant-flow integration replaces the legacy deny gate in
``tools/router.py`` (see ``approval.approval_broker_available``).
"""

from __future__ import annotations

import contextlib
import os
import socket
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import config
from .approval_broker import ApprovalProtocolError
from .approval_transport import read_message, send_message

if TYPE_CHECKING:
    from types import TracebackType

COMMAND_SOCKET_ENV = "CELINA_APPROVAL_BROKER_CMD_SOCKET"
_DEFAULT_COMMAND_SOCKET = ".local/state/celina/approval-broker-cmd.sock"
_MAX_TIMEOUT_SEC = 300.0


def default_command_socket() -> Path:
    """Resolve the broker command socket path (env override > unit default)."""
    override = os.environ.get(COMMAND_SOCKET_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    return config.HOME / _DEFAULT_COMMAND_SOCKET


class BrokerCommandClient:
    """Persistent command-channel client (grants are connection-bound)."""

    def __init__(self, socket_path: str | Path | None = None, *, timeout: float = 30.0) -> None:
        """Create a client for `socket_path` (default: unit template path)."""
        if not 0 < timeout <= _MAX_TIMEOUT_SEC:
            msg = "broker client timeout must be in (0, 300] seconds"
            raise ValueError(msg)
        self._path = Path(socket_path).expanduser() if socket_path else default_command_socket()
        self._timeout = float(timeout)
        self._sock: socket.socket | None = None

    def __enter__(self) -> BrokerCommandClient:
        """Connect (best-effort) and return self (context-manager protocol).

        A missing broker socket does not raise here: subsequent calls fail
        closed (None/False) via _roundtrip, which is the client contract.
        """
        with contextlib.suppress(OSError):
            self.connect()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Close the connection (idempotent)."""
        self.close()

    def connect(self) -> None:
        """Open the command socket. Raises OSError if the broker is absent."""
        if self._sock is not None:
            return
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self._timeout)
        try:
            sock.connect(str(self._path))
        except OSError:
            sock.close()
            raise
        self._sock = sock

    def close(self) -> None:
        """Close the connection (idempotent)."""
        if self._sock is not None:
            with contextlib.suppress(OSError):
                self._sock.close()
            self._sock = None

    def _roundtrip(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Send one framed message and read its reply; None on any failure."""
        try:
            if self._sock is None:
                self.connect()
            assert self._sock is not None  # noqa: S101 - invariant after connect()
            send_message(self._sock, message)
            reply = read_message(self._sock)
        except (OSError, ApprovalProtocolError, TimeoutError, ValueError):
            # A broken connection can never be reused safely (grants are
            # connection-bound): drop it so later calls fail closed fast.
            self.close()
            return None
        return reply if type(reply) is dict else None

    def health(self) -> dict[str, Any] | None:
        """Probe broker liveness; return the reply dict, or None if unavailable."""
        reply = self._roundtrip({"op": "health"})
        if reply is None or reply.get("ok") is not True:
            return None
        return reply

    def request(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any] | None:
        """Ask the broker (and the trusted UI behind it) to approve a tool call.

        Blocks until the UI decides or the broker timeout expires. Returns
        the broker reply containing ``grant`` + ``canonical_bytes_b64`` on
        approval, or None on any denial/failure (fail-closed).
        """
        if not tool or type(arguments) is not dict:
            return None
        reply = self._roundtrip({"op": "request", "tool": tool, "arguments": arguments})
        if reply is None or reply.get("ok") is not True:
            return None
        if not isinstance(reply.get("grant"), str) or not isinstance(
            reply.get("canonical_bytes_b64"), str
        ):
            return None
        return reply

    def execute(self, grant: str, canonical_bytes_b64: str) -> bool:
        """Spend a one-use grant broker-side. True only if actually dispatched."""
        if not grant or not canonical_bytes_b64:
            return False
        reply = self._roundtrip(
            {
                "op": "execute",
                "grant": grant,
                "canonical_bytes_b64": canonical_bytes_b64,
            }
        )
        return bool(
            reply is not None and reply.get("ok") is True and reply.get("dispatched") is True
        )
