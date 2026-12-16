"""D6/W0-03: broker socket activation fd adoption.

The daemon must adopt systemd-passed listening fds (LISTEN_FDS, in
ListenStream order) when present and keep its direct-bind behaviour
otherwise. Real systemd user-session activation remains NOT VERIFIED
(needs a live host, G4); this exercises the fd mechanics only.
"""

from __future__ import annotations

import os
import socket
from pathlib import Path


MACUBUNTU = Path(__file__).resolve().parent.parent


def _load():
    import importlib

    return importlib.import_module("celina_pkg.approval_broker_daemon")


def test_listen_fds_parsing():
    m = _load()
    assert m._systemd_listen_fds({}) == 0
    assert m._systemd_listen_fds({"LISTEN_FDS": "2"}) == 2
    assert m._systemd_listen_fds({"LISTEN_FDS": "junk"}) == 0
    assert m._systemd_listen_fds({"LISTEN_FDS": "-1"}) == 0


def test_adopts_systemd_fd_instead_of_binding(tmp_path, monkeypatch):
    m = _load()
    path = tmp_path / "cmd.sock"
    real = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    real.bind(str(path))
    real.listen(4)
    # Hand the listening socket over as fd 3, as systemd would.
    saved = None
    try:
        saved = os.dup(3)
    except OSError:
        pass
    os.dup2(real.fileno(), 3)
    monkeypatch.setenv("LISTEN_FDS", "1")
    monkeypatch.delenv("LISTEN_PID", raising=False)
    try:
        adopted, was_adopted = m._bind_private_socket(str(path), systemd_fd_index=0)
        try:
            assert was_adopted is True
            assert adopted.fileno() == 3
            assert adopted.getsockname() == str(path)
        finally:
            adopted.close()
    finally:
        if saved is not None:
            os.dup2(saved, 3)
            os.close(saved)
        real.close()


def test_direct_bind_unchanged_without_systemd_fds(tmp_path, monkeypatch):
    m = _load()
    monkeypatch.delenv("LISTEN_FDS", raising=False)
    path = tmp_path / "ui.sock"
    listener, was_adopted = m._bind_private_socket(str(path), systemd_fd_index=1)
    try:
        assert was_adopted is False
        assert path.exists()
        assert oct(path.stat().st_mode & 0o777) == "0o600"
    finally:
        listener.close()


def test_listen_pid_for_another_process_is_ignored(monkeypatch):
    """sd_listen_fds semantics: LISTEN_PID != our pid means 0 fds."""
    m = _load()
    monkeypatch.setenv("LISTEN_FDS", "2")
    monkeypatch.setenv("LISTEN_PID", str(os.getpid() + 1))
    assert m._systemd_listen_fds() == 0
    monkeypatch.setenv("LISTEN_PID", str(os.getpid()))
    assert m._systemd_listen_fds() == 2


def test_listen_fds_passed_explicitly_overrides_scrubbed_env(tmp_path, monkeypatch):
    """main() scrubs os.environ; an explicit count must still adopt fds."""
    m = _load()
    path = tmp_path / "cmd.sock"
    real = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    real.bind(str(path))
    real.listen(4)
    saved = None
    try:
        saved = os.dup(3)
    except OSError:
        pass
    os.dup2(real.fileno(), 3)
    monkeypatch.delenv("LISTEN_FDS", raising=False)
    try:
        adopted, was_adopted = m._bind_private_socket(str(path), systemd_fd_index=0, listen_fds=2)
        try:
            assert was_adopted is True and adopted.fileno() == 3
        finally:
            adopted.close()
    finally:
        if saved is not None:
            os.dup2(saved, 3)
            os.close(saved)
        real.close()


def test_activated_socket_is_not_unlinked_on_close(tmp_path, monkeypatch):
    """A systemd-owned socket must survive daemon close (the manager owns it)."""
    m = _load()
    cmd_path = tmp_path / "cmd.sock"
    ui_path = tmp_path / "ui.sock"
    cmd_real = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    ui_real = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    cmd_real.bind(str(cmd_path))
    cmd_real.listen(4)
    ui_real.bind(str(ui_path))
    ui_real.listen(4)
    saved = []
    for fd in (3, 4):
        try:
            saved.append((fd, os.dup(fd)))
        except OSError:
            pass
    os.dup2(cmd_real.fileno(), 3)
    os.dup2(ui_real.fileno(), 4)
    try:
        d = m.ApprovalBrokerDaemon(
            command_socket=str(cmd_path),
            ui_socket=str(ui_path),
            audit_log=str(tmp_path / "audit.jsonl"),
            actions_module=None,
            expected_uid=os.getuid(),
            ui_secret="s" * 40,
            listen_fds=2,
        )
        d.close()
        assert cmd_path.exists(), "systemd-owned command socket was unlinked"
        assert ui_path.exists(), "systemd-owned ui socket was unlinked"
    finally:
        for fd, dup_fd in saved:
            os.dup2(dup_fd, fd)
            os.close(dup_fd)
        cmd_real.close()
        ui_real.close()


def test_socket_unit_matches_service_paths_and_order():
    units = MACUBUNTU / "system" / "systemd"
    sock = (units / "celina-approval-broker.socket").read_text(encoding="utf-8")
    svc = (units / "celina-approval-broker.service").read_text(encoding="utf-8")
    streams = [ln for ln in sock.splitlines() if ln.startswith("ListenStream=")]
    assert len(streams) == 2
    assert streams[0].endswith("approval-broker-cmd.sock")  # command first
    assert streams[1].endswith("approval-broker-ui.sock")  # ui second
    assert "SocketMode=0600" in sock
    assert "approval-broker-cmd.sock" in svc and "approval-broker-ui.sock" in svc
    # Default-off posture retained: no real [Install] section (the word
    # appears only in the header comment explaining its absence).
    non_comment = [ln for ln in svc.splitlines() if not ln.lstrip().startswith("#")]
    assert "[Install]" not in non_comment


def test_trusted_issuer_stays_fail_closed():
    """W0-03: _trusted_issuer_available() must remain False until G4."""
    approval = (MACUBUNTU / "features" / "celina" / "celina_pkg" / "approval.py").read_text(
        encoding="utf-8"
    )
    body = approval.split("def _trusted_issuer_available()", 1)[1].split("\ndef ", 1)[0]
    assert "return False" in body, body
