"""Disposable checks for partial D-Bus daemon writer-gate enrollment.

No other service, CLI, old binary or child process is assumed to cooperate.
This does not establish quiescence or authorize maintenance.
"""

from __future__ import annotations

import sys
import types

import pytest

from celina_pkg import config, dbus_service, writer_gate


@pytest.fixture
def fake_daemon(tmp_path, monkeypatch):
    root = tmp_path / "target home/.local/share/celina"
    root.mkdir(parents=True)
    monkeypatch.setattr(config, "BASE_DIR", root)
    monkeypatch.setattr(config, "set_process_name", lambda _name: None)
    monkeypatch.setattr(dbus_service.signal, "signal", lambda *_a: None)
    calls = []

    class FakeLoop:
        def run(self):
            calls.append("run")
            with pytest.raises(writer_gate.WriterGateBusy):
                with writer_gate.maintenance_lease(root):
                    pass

        def quit(self):
            pass

    class Gio:
        BusType = types.SimpleNamespace(SESSION=1)
        BusNameOwnerFlags = types.SimpleNamespace(NONE=0)
        DBusNodeInfo = types.SimpleNamespace(
            new_for_xml=lambda _xml: types.SimpleNamespace(interfaces=[object(), object()])
        )

        @staticmethod
        def bus_own_name(*_args):
            calls.append("own")
            return 1

        @staticmethod
        def bus_unown_name(_owner):
            calls.append("unown")

    gi = types.ModuleType("gi")
    gi.require_version = lambda *_args: None
    repository = types.ModuleType("gi.repository")
    repository.Gio = Gio
    repository.GLib = types.SimpleNamespace(MainLoop=FakeLoop)
    monkeypatch.setitem(sys.modules, "gi", gi)
    monkeypatch.setitem(sys.modules, "gi.repository", repository)
    return root, calls


def test_dbus_loop_holds_writer_lease_until_shutdown(fake_daemon):
    root, calls = fake_daemon
    assert dbus_service.run_dbus_daemon() == 0
    assert calls == ["own", "run", "unown"]
    with writer_gate.maintenance_lease(root):
        pass


def test_maintenance_gate_refuses_dbus_start_before_bus_ownership(fake_daemon, capsys):
    root, calls = fake_daemon
    with writer_gate.maintenance_lease(root):
        assert dbus_service.run_dbus_daemon() != 0
    assert calls == []
    assert "writer gate" in capsys.readouterr().err.lower()


def test_malformed_gate_refuses_dbus_start(fake_daemon, capsys):
    root, calls = fake_daemon
    target = root / "unrelated"
    target.write_text("keep")
    (root / ".writers.lock").symlink_to(target)
    assert dbus_service.run_dbus_daemon() != 0
    assert calls == []
    assert target.read_text() == "keep"
    assert "writer gate" in capsys.readouterr().err.lower()


def test_dbus_loop_exception_releases_lease(fake_daemon, monkeypatch):
    root, _ = fake_daemon
    repository = sys.modules["gi.repository"]

    class FailingLoop:
        def run(self):
            raise RuntimeError("loop failed")

    monkeypatch.setattr(repository.GLib, "MainLoop", FailingLoop)
    with pytest.raises(RuntimeError, match="loop failed"):
        dbus_service.run_dbus_daemon()
    with writer_gate.maintenance_lease(root):
        pass


def test_daemon_subprocess_holds_gate_and_sigterm_releases_it(fake_daemon, tmp_path):
    import os
    import signal
    import subprocess
    import time

    root, _ = fake_daemon
    ready = tmp_path / "started"
    script = """
import os, sys, time, types
from pathlib import Path
from celina_pkg import config, dbus_service
config.BASE_DIR = Path(os.environ['GATE_TEST_ROOT'])
config.set_process_name = lambda _name: None
class Loop:
    def __init__(self): self.stop = False
    def run(self):
        Path(os.environ['GATE_TEST_READY']).write_text('running')
        while not self.stop: time.sleep(.02)
    def quit(self): self.stop = True
class Gio:
    BusType = types.SimpleNamespace(SESSION=1)
    BusNameOwnerFlags = types.SimpleNamespace(NONE=0)
    DBusNodeInfo = types.SimpleNamespace(new_for_xml=lambda _: types.SimpleNamespace(interfaces=[object(), object()]))
    @staticmethod
    def bus_own_name(*args): return 9
    @staticmethod
    def bus_unown_name(_owner): pass
gi=types.ModuleType('gi'); gi.require_version=lambda *_: None
repo=types.ModuleType('gi.repository'); repo.Gio=Gio; repo.GLib=types.SimpleNamespace(MainLoop=Loop)
sys.modules['gi']=gi; sys.modules['gi.repository']=repo
sys.exit(dbus_service.run_dbus_daemon())
"""
    env = dict(os.environ, GATE_TEST_ROOT=str(root), GATE_TEST_READY=str(ready))
    proc = subprocess.Popen(
        [sys.executable, "-c", script], env=env, stderr=subprocess.PIPE, text=True
    )
    try:
        deadline = time.monotonic() + 10
        while not ready.exists() and proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready.exists(), f"daemon did not start: {proc.poll()}"
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.maintenance_lease(root):
                pass
        proc.send_signal(signal.SIGTERM)
        _, stderr = proc.communicate(timeout=10)
        assert proc.returncode == 0, stderr
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate(timeout=10)
    with writer_gate.maintenance_lease(root):
        pass


def test_writer_gate_is_classified_as_core_daemon_dependency():
    import json
    from pathlib import Path

    manifest = Path(__file__).resolve().parents[1] / "docs/architecture/modules.manifest.json"
    data = json.loads(manifest.read_text())
    assert data["modules"]["celina_pkg.writer_gate"]["class"] == "core"
    assert data["modules"]["celina_pkg.writer_gate"]["inbound"] >= 1
