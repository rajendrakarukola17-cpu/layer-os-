"""Partial event-monitor enrollment; not a quiescence or cutover test."""

from __future__ import annotations

import threading
import time

import pytest

from celina_pkg import config, os_events, writer_gate


@pytest.fixture
def event_monitor(tmp_path, monkeypatch):
    root = tmp_path / "target-home/.local/share/celina"
    root.mkdir(parents=True)
    monkeypatch.setattr(config, "BASE_DIR", root)
    monkeypatch.setattr(os_events, "_celina_hardware", None)
    monkeypatch.setattr(os_events, "get_failed_user_services", lambda: [])
    monkeypatch.setattr(os_events, "inspect_secret_service_lock_state", lambda: {})
    monitor = os_events.OSEventMonitor(
        state_file=tmp_path / "events.json",
        enable_dynamic_appearance=False,
        enable_auto_app_nap=False,
    )
    return root, monitor


def test_poll_refuses_before_any_write_when_maintenance_is_held(event_monitor, monkeypatch):
    root, monitor = event_monitor
    called = []
    monkeypatch.setattr(config, "atomic_write_private_text", lambda *_: called.append("write"))
    with writer_gate.maintenance_lease(root):
        with pytest.raises(writer_gate.WriterGateBusy):
            monitor.poll_once()
    assert called == []
    assert not monitor.state_file.exists()


def test_poll_holds_lease_while_writing_and_releases_after(event_monitor, monkeypatch):
    root, monitor = event_monitor
    called = []

    def fake_write(path, value):
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.maintenance_lease(root):
                pass
        path.write_text(value)
        called.append("write")

    monkeypatch.setattr(config, "atomic_write_private_text", fake_write)
    result = monitor.poll_once()
    assert result["appearance_mode"] == "manual"
    assert called == ["write"] and monitor.state_file.is_file()
    with writer_gate.maintenance_lease(root):
        pass


def test_spotlight_refuses_before_creating_index_when_gate_busy(event_monitor, monkeypatch):
    root, monitor = event_monitor
    created = []
    monkeypatch.setattr(os_events.spotlight_index, "SpotlightIndex", lambda: created.append(True))
    with writer_gate.maintenance_lease(root):
        with pytest.raises(writer_gate.WriterGateBusy):
            monitor.maybe_refresh_spotlight(now=1000)
    assert created == []
    assert monitor._last_spotlight_refresh == 0


def test_spotlight_lease_covers_refresh_and_close(event_monitor, monkeypatch):
    root, monitor = event_monitor
    calls = []

    class FakeIndex:
        def refresh(self):
            with pytest.raises(writer_gate.WriterGateBusy):
                with writer_gate.maintenance_lease(root):
                    pass
            calls.append("refresh")
            return 3

        def close(self):
            with pytest.raises(writer_gate.WriterGateBusy):
                with writer_gate.maintenance_lease(root):
                    pass
            calls.append("close")

    monkeypatch.setattr(os_events.spotlight_index, "SpotlightIndex", FakeIndex)
    monkeypatch.setattr(config, "detect_available_ram_mb", lambda: 0)
    assert monitor.maybe_refresh_spotlight(now=1000) == 3
    assert calls == ["refresh", "close"]
    with writer_gate.maintenance_lease(root):
        pass


def test_spotlight_refresh_scheduler_runs_in_background_and_coalesces(event_monitor, monkeypatch):
    _root, monitor = event_monitor
    started = threading.Event()
    finish = threading.Event()
    calls = []

    def slow_refresh():
        started.set()
        finish.wait(timeout=3)
        calls.append("done")
        return 1

    monkeypatch.setattr(monitor, "_refresh_spotlight_with_lease", slow_refresh)
    assert monitor.schedule_spotlight_refresh()
    assert started.wait(timeout=1)
    assert not monitor.schedule_spotlight_refresh()
    finish.set()
    deadline = time.monotonic() + 2
    while monitor._spotlight_refresh_in_progress and time.monotonic() < deadline:
        time.sleep(0.01)
    assert calls == ["done"]
    assert not monitor._spotlight_refresh_in_progress


def test_refresh_exception_releases_lease(event_monitor, monkeypatch):
    root, monitor = event_monitor

    class FailingIndex:
        def __init__(self):
            raise RuntimeError("fixture index failure")

    monkeypatch.setattr(os_events.spotlight_index, "SpotlightIndex", FailingIndex)
    with pytest.raises(RuntimeError, match="fixture index failure"):
        monitor.maybe_refresh_spotlight(now=1000)
    with writer_gate.maintenance_lease(root):
        pass


def test_background_poll_keeps_gate_until_inflight_write_finishes(event_monitor, monkeypatch):
    root, monitor = event_monitor
    started = threading.Event()
    finish = threading.Event()
    errors = []

    def paused_write(path, value):
        started.set()
        assert finish.wait(timeout=10)
        path.write_text(value)

    def worker():
        try:
            monitor.poll_once()
        except BaseException as exc:
            errors.append(exc)

    monkeypatch.setattr(config, "atomic_write_private_text", paused_write)
    thread = threading.Thread(target=worker)
    thread.start()
    try:
        assert started.wait(timeout=10)
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.maintenance_lease(root):
                pass
    finally:
        finish.set()
        thread.join(timeout=10)
    assert not thread.is_alive() and not errors
    with writer_gate.maintenance_lease(root):
        pass


def test_event_poll_blocks_maintenance_across_processes(event_monitor, tmp_path):
    import os
    import subprocess
    import sys
    import time

    root, _ = event_monitor
    ready, release = tmp_path / "ready", tmp_path / "release"
    script = """
import os,time
from pathlib import Path
from celina_pkg import config,os_events
config.BASE_DIR=Path(os.environ['GATE_ROOT'])
os_events._celina_hardware=None
os_events.get_failed_user_services=lambda: []
os_events.inspect_secret_service_lock_state=lambda: {}
os_events.FocusModeManager.get_current=lambda self: 'off'
def write(path,value):
    Path(os.environ['READY_FILE']).write_text('writing')
    end=time.monotonic()+10
    while not Path(os.environ['RELEASE_FILE']).exists() and time.monotonic()<end: time.sleep(.01)
    if not Path(os.environ['RELEASE_FILE']).exists(): raise RuntimeError('fixture timed out')
    path.write_text(value)
config.atomic_write_private_text=write
os_events.OSEventMonitor(state_file=Path(os.environ['STATE_FILE']),enable_dynamic_appearance=False,enable_auto_app_nap=False).poll_once()
"""
    env = dict(
        os.environ,
        GATE_ROOT=str(root),
        READY_FILE=str(ready),
        RELEASE_FILE=str(release),
        STATE_FILE=str(tmp_path / "child-events.json"),
    )
    child = subprocess.Popen(
        [sys.executable, "-c", script], env=env, stderr=subprocess.PIPE, text=True
    )
    try:
        deadline = time.monotonic() + 10
        while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready.exists(), f"writer did not start: {child.poll()}"
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.maintenance_lease(root):
                pass
        release.touch()
        _, stderr = child.communicate(timeout=10)
        assert child.returncode == 0, stderr
    finally:
        if child.poll() is None:
            child.kill()
            child.communicate(timeout=10)
    with writer_gate.maintenance_lease(root):
        pass


def test_event_poll_started_in_other_process_refuses_exclusive_gate(event_monitor, tmp_path):
    import os
    import subprocess
    import sys

    root, _ = event_monitor
    script = """
import os
from pathlib import Path
from celina_pkg import config,os_events,writer_gate
config.BASE_DIR=Path(os.environ['GATE_ROOT'])
m=os_events.OSEventMonitor(state_file=Path(os.environ['STATE_FILE']),enable_dynamic_appearance=False,enable_auto_app_nap=False)
try: m.poll_once()
except writer_gate.WriterGateBusy: print('blocked')
else: raise RuntimeError('unexpected poll')
"""
    state = tmp_path / "blocked-events.json"
    env = dict(os.environ, GATE_ROOT=str(root), STATE_FILE=str(state))
    with writer_gate.maintenance_lease(root):
        proc = subprocess.run(
            [sys.executable, "-c", script], env=env, capture_output=True, text=True, timeout=10
        )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.strip() == "blocked"
    assert not state.exists()


def test_event_daemon_holds_lease_for_idle_loop_and_cleanup(event_monitor, monkeypatch):
    import signal
    import sys

    root, _ = event_monitor
    handlers = {}
    calls = []

    def confirm_locked(label):
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.maintenance_lease(root):
                pass
        calls.append(label)

    class FakeMonitor:
        def __init__(self):
            confirm_locked("construct")
            self.app_nap = type("Nap", (), {"thaw_all": lambda _self: confirm_locked("thaw")})()

        def poll_once(self):
            confirm_locked("poll")

        def schedule_spotlight_refresh(self):
            confirm_locked("refresh")

    monkeypatch.setattr(os_events, "OSEventMonitor", FakeMonitor)
    monkeypatch.setattr(
        os_events, "_start_zero_poll_os_dbus_watchers", lambda _m: confirm_locked("watch")
    )
    monkeypatch.setattr(os_events.ios_ancs, "start_ios_bridge", lambda: confirm_locked("bridge"))
    monkeypatch.setattr(
        os_events.ios_ancs, "stop_ios_bridge", lambda: confirm_locked("stop-bridge")
    )
    monkeypatch.setattr(os_events.atexit, "register", lambda _f: None)
    monkeypatch.setattr(os_events.signal, "signal", lambda sig, func: handlers.update({sig: func}))
    monkeypatch.setattr(os_events.time, "sleep", lambda _seconds: handlers[signal.SIGTERM]())
    monkeypatch.setattr(sys, "argv", ["os_events", "--daemon"])
    os_events.main()
    assert calls == ["construct", "watch", "bridge", "poll", "refresh", "thaw", "stop-bridge"]
    with writer_gate.maintenance_lease(root):
        pass


def test_event_daemon_refuses_busy_gate_before_monitor_construction(
    event_monitor, monkeypatch, capsys
):
    import sys

    root, _ = event_monitor
    constructed = []
    monkeypatch.setattr(os_events, "OSEventMonitor", lambda: constructed.append(True))
    monkeypatch.setattr(sys, "argv", ["os_events", "--daemon"])
    with writer_gate.maintenance_lease(root):
        with pytest.raises(SystemExit) as result:
            os_events.main()
    assert result.value.code != 0
    assert constructed == []
    assert "writer gate" in capsys.readouterr().err.lower()


def test_event_oneshot_holds_lease_until_poll_returns(event_monitor, monkeypatch, capsys):
    import sys

    root, _ = event_monitor

    class FakeMonitor:
        def poll_once(self):
            with pytest.raises(writer_gate.WriterGateBusy):
                with writer_gate.maintenance_lease(root):
                    pass
            return {"fixture": "ok"}

    monkeypatch.setattr(os_events, "OSEventMonitor", FakeMonitor)
    monkeypatch.setattr(sys, "argv", ["os_events"])
    os_events.main()
    assert '"fixture": "ok"' in capsys.readouterr().out
    with writer_gate.maintenance_lease(root):
        pass


def test_event_daemon_poll_exception_is_logged_and_cleanup_releases_gate(
    event_monitor, monkeypatch, caplog
):
    import signal
    import sys

    root, _ = event_monitor
    calls = []

    def check_held(label):
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.maintenance_lease(root):
                pass
        calls.append(label)

    class FakeMonitor:
        def __init__(self):
            self.app_nap = type("Nap", (), {"thaw_all": lambda _self: check_held("thaw")})()

        def poll_once(self):
            raise RuntimeError("poll failed")

    monkeypatch.setattr(os_events, "OSEventMonitor", FakeMonitor)
    monkeypatch.setattr(os_events, "_start_zero_poll_os_dbus_watchers", lambda _m: None)
    monkeypatch.setattr(os_events.ios_ancs, "start_ios_bridge", lambda: None)
    monkeypatch.setattr(os_events.ios_ancs, "stop_ios_bridge", lambda: check_held("bridge-stop"))
    monkeypatch.setattr(os_events.atexit, "register", lambda _f: None)
    monkeypatch.setattr(os_events.atexit, "unregister", lambda _f: calls.append("unregister"))
    handlers = {}
    monkeypatch.setattr(os_events.signal, "signal", lambda sig, fn: handlers.update({sig: fn}))
    monkeypatch.setattr(os_events.time, "sleep", lambda _seconds: handlers[signal.SIGTERM]())
    monkeypatch.setattr(sys, "argv", ["os_events", "--daemon"])
    with caplog.at_level("ERROR", logger=os_events.__name__):
        os_events.main()
    assert "OS event monitor poll failed" in caplog.text
    assert calls == ["thaw", "bridge-stop", "unregister"]
    with writer_gate.maintenance_lease(root):
        pass


def test_event_daemon_subprocess_holds_lease_until_sigterm(event_monitor, tmp_path):
    import os
    import signal
    import subprocess
    import sys
    import time

    root, _ = event_monitor
    ready, cleaned = tmp_path / "daemon-ready", tmp_path / "daemon-cleaned"
    script = """
import os,sys
from pathlib import Path
from celina_pkg import config,os_events
config.BASE_DIR=Path(os.environ['GATE_ROOT'])
class Nap:
    def thaw_all(self): Path(os.environ['CLEANED']).write_text('yes')
class Monitor:
    def __init__(self): self.app_nap=Nap()
    def poll_once(self): Path(os.environ['READY']).write_text('yes')
    def maybe_refresh_spotlight(self): pass
os_events.OSEventMonitor=Monitor
os_events._start_zero_poll_os_dbus_watchers=lambda _m: None
os_events.ios_ancs.start_ios_bridge=lambda: None
os_events.ios_ancs.stop_ios_bridge=lambda: None
sys.argv=['os_events','--daemon','--interval','2']
os_events.main()
"""
    env = dict(os.environ, GATE_ROOT=str(root), READY=str(ready), CLEANED=str(cleaned))
    child = subprocess.Popen(
        [sys.executable, "-c", script], env=env, stderr=subprocess.PIPE, text=True
    )
    try:
        deadline = time.monotonic() + 10
        while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready.exists(), f"event daemon did not start: {child.poll()}"
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.maintenance_lease(root):
                pass
        child.send_signal(signal.SIGTERM)
        _, stderr = child.communicate(timeout=10)
        assert child.returncode == 0, stderr
        assert cleaned.read_text() == "yes"
    finally:
        if child.poll() is None:
            child.kill()
            child.communicate(timeout=10)
    with writer_gate.maintenance_lease(root):
        pass


@pytest.mark.parametrize("problem", ["missing-root", "symlink-lock", "insecure-lock"])
def test_event_daemon_refuses_unusable_gate_before_start(
    event_monitor, monkeypatch, tmp_path, capsys, problem
):
    import sys

    root, _ = event_monitor
    lock = root / ".writers.lock"
    if problem == "missing-root":
        monkeypatch.setattr(config, "BASE_DIR", tmp_path / "missing")
    elif problem == "symlink-lock":
        target = tmp_path / "unrelated"
        target.write_text("keep")
        lock.symlink_to(target)
    else:
        lock.write_text("existing")
        lock.chmod(0o666)
    created = []
    monkeypatch.setattr(os_events, "OSEventMonitor", lambda: created.append(True))
    monkeypatch.setattr(sys, "argv", ["os_events", "--daemon"])
    with pytest.raises(SystemExit) as exc:
        os_events.main()
    assert exc.value.code == 1 and created == []
    assert "writer gate" in capsys.readouterr().err.lower()
    if problem == "symlink-lock":
        assert target.read_text() == "keep"


def test_event_help_does_not_require_gate(event_monitor, monkeypatch, tmp_path, capsys):
    import sys

    monkeypatch.setattr(config, "BASE_DIR", tmp_path / "missing")
    monkeypatch.setattr(sys, "argv", ["os_events", "--help"])
    with pytest.raises(SystemExit) as exc:
        os_events.main()
    assert exc.value.code == 0
    assert "--daemon" in capsys.readouterr().out
