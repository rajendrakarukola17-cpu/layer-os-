"""_scx_set must validate the scheduler name before any sudo invocation.

The MCP stdio entry passes RPC-supplied strings straight into
`["sudo", "scxctl", "set", scheduler]`. Validation here is the only
gate on that argv: anything outside `[A-Za-z0-9_][A-Za-z0-9_.+-]{0,63}`
(including leading-dash flag injection) is refused without running
a process. Fake subprocess only.
"""
import types

import pytest

from celina_pkg import mcp_dbus_desktop as mcp


def _completed(stdout="", stderr="", returncode=0):
    return types.SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


@pytest.mark.parametrize(
    "bad", ["", "-rf", "--help", "a b", "a;rm", "a/b", "x" * 65, "scx lavd", None, 123]
)
def test_scx_set_rejects_invalid_scheduler_without_running(monkeypatch, bad):
    monkeypatch.setattr(mcp.shutil, "which", lambda _n: "/usr/bin/scxctl")

    def _boom(*_a, **_k):
        raise AssertionError("subprocess.run must not run for invalid scheduler")

    monkeypatch.setattr(mcp.subprocess, "run", _boom)
    result = mcp._scx_set(bad)  # type: ignore[arg-type]
    assert "error" in result
    assert "invalid scheduler" in result["error"]


def test_scx_set_valid_scheduler_invokes_sudo_scxctl(monkeypatch):
    calls = []
    monkeypatch.setattr(mcp.shutil, "which", lambda _n: "/usr/bin/scxctl")

    def _fake_run(argv, **kwargs):
        calls.append(argv)
        return _completed(stdout="ok")

    monkeypatch.setattr(mcp.subprocess, "run", _fake_run)
    result = mcp._scx_set("scx_bpfland")
    assert calls == [["sudo", "scxctl", "set", "scx_bpfland"]]
    assert result["stdout"] == "ok"
    assert result["returncode"] == 0


def test_scx_set_missing_scxctl_never_runs(monkeypatch):
    monkeypatch.setattr(mcp.shutil, "which", lambda _n: None)

    def _boom(*_a, **_k):
        raise AssertionError("subprocess.run must not run without scxctl")

    monkeypatch.setattr(mcp.subprocess, "run", _boom)
    result = mcp._scx_set("scx_bpfland")
    assert result == {"error": "scxctl not installed"}
