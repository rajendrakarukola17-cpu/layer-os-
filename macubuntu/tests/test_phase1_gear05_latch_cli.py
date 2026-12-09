"""Gear 0.5 cleanup-latch persistence + operator CLI checks.

The latch used to be process-lifetime memory only, so no separate
operator process could see or clear it. It now also persists to
gear05_latch.json (atomic replace; corrupt file fails closed with the
"*" sentinel), and ``python -m celina_pkg gear05-latch`` exposes
status/check/recover/reset-corrupt. The CLI deliberately has NO raw
clear: recovery needs --verified-stopped plus a fresh port-silence
check, and it never signals any process.
"""
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from celina_pkg import gear05

MODEL = Path("/fake/fixture.gguf")


@pytest.fixture(autouse=True)
def latch_env(monkeypatch, tmp_path):
    latch_file = tmp_path / "gear05_latch.json"
    monkeypatch.setenv("CELINA_GEAR05_LATCH_FILE", str(latch_file))
    gear05.clear_cleanup_latch()
    yield latch_file
    gear05.clear_cleanup_latch()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _listening_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    # stash on the test via closure alternative: return port + keep socket alive
    _listening_port._sock = sock  # type: ignore[attr-defined]
    return sock.getsockname()[1]


def test_latch_persists_to_disk_and_survives_memory_clear(latch_env):
    gear05._latch_cleanup_uncertain(MODEL)
    data = json.loads(latch_env.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert str(MODEL) in data["latched"]
    assert data["latched"][str(MODEL)]["reason"] == "cleanup_unconfirmed"
    # Simulate a process restart: memory gone, record remains.
    with gear05._CLEANUP_LATCH_LOCK:
        gear05._CLEANUP_UNCERTAIN.clear()
    assert gear05.cleanup_uncertain_models() == [str(MODEL)]
    assert gear05._is_latched(MODEL)


def test_clear_removes_persistent_entry(latch_env):
    gear05._latch_cleanup_uncertain(MODEL)
    gear05.clear_cleanup_latch(MODEL)
    assert gear05.cleanup_uncertain_models() == []
    assert not latch_env.exists()  # empty set deletes the record


def test_corrupt_latch_file_fails_closed(latch_env):
    latch_env.write_text("{not json", encoding="utf-8")
    assert gear05.cleanup_uncertain_models() == ["*"]
    assert gear05._is_latched(MODEL)  # every model blocked
    assert gear05._is_latched(Path("/anything/else.gguf"))
    status = gear05.latch_file_status()
    assert status["corrupt"] is True


def test_cli_status_exit_codes(capsys, latch_env):
    assert gear05.main(["status"]) == 0
    assert json.loads(capsys.readouterr().out)["latched_models"] == []
    gear05._latch_cleanup_uncertain(MODEL)
    assert gear05.main(["status"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["latched_models"] == [str(MODEL)]
    assert out["corrupt"] is False
    latch_env.write_text("garbage", encoding="utf-8")
    assert gear05.main(["status"]) == 2
    assert json.loads(capsys.readouterr().out)["corrupt"] is True


def test_cli_check_reports_port_state_without_mutating(capsys, latch_env):
    gear05._latch_cleanup_uncertain(MODEL)
    port = _free_port()
    assert gear05.main(["check", str(MODEL), "--port", str(port)]) == 0
    assert json.loads(capsys.readouterr().out)["stopped"] is True
    assert gear05.cleanup_uncertain_models() == [str(MODEL)]  # untouched
    live = _listening_port()
    try:
        assert gear05.main(["check", str(MODEL), "--port", str(live)]) == 1
        assert json.loads(capsys.readouterr().out)["stopped"] is False
    finally:
        _listening_port._sock.close()  # type: ignore[attr-defined]


def test_cli_recover_requires_verified_flag_and_silent_port(capsys, latch_env):
    gear05._latch_cleanup_uncertain(MODEL)
    port = _free_port()
    assert gear05.main(["recover", str(MODEL), "--port", str(port)]) == 2
    assert gear05.cleanup_uncertain_models() == [str(MODEL)]
    live = _listening_port()
    try:
        assert gear05.main([
            "recover", str(MODEL), "--verified-stopped", "--port", str(live)]) == 1
        assert gear05.cleanup_uncertain_models() == [str(MODEL)]
    finally:
        _listening_port._sock.close()  # type: ignore[attr-defined]
    assert gear05.main([
        "recover", str(MODEL), "--verified-stopped", "--port", str(port)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["cleared"] is True
    assert gear05.cleanup_uncertain_models() == []
    assert not latch_env.exists()


def test_cli_reset_corrupt_quarantines_backup(capsys, latch_env):
    latch_env.write_text("{broken", encoding="utf-8")
    assert gear05.main(["reset-corrupt"]) == 2  # no inspection assertion
    assert latch_env.read_text(encoding="utf-8") == "{broken"
    assert gear05.main(["reset-corrupt", "--verified-inspection"]) == 0
    result = json.loads(capsys.readouterr().out)
    backup = Path(result["backup"])
    assert backup.exists() and backup.read_text(encoding="utf-8") == "{broken"
    assert gear05.main(["status"]) == 0
    # Refuses when the file is not corrupt.
    assert gear05.main(["reset-corrupt", "--verified-inspection"]) == 1


def test_cli_module_dispatch_subprocess(tmp_path):
    env_file = tmp_path / "gear05_latch.json"
    import os
    env = {**os.environ, "CELINA_GEAR05_LATCH_FILE": str(env_file)}
    proc = subprocess.run(
        [sys.executable, "-m", "celina_pkg", "gear05-latch", "status"],
        capture_output=True, text=True, env=env, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert json.loads(proc.stdout)["latched_models"] == []
