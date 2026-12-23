from __future__ import annotations

import sys
import threading
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "features" / "celina"))

from celina_pkg import automation  # noqa: E402


def test_action_wait_wakes_on_automation_stop(monkeypatch, tmp_path: Path) -> None:
    stop_file = tmp_path / "stop"
    monkeypatch.setattr(automation.config, "STOP_AUTOMATION_FILE", stop_file)
    monkeypatch.setattr(
        automation.portal_input,
        "get_portal_client",
        lambda: SimpleNamespace(close=lambda: None),
    )
    automation.clear_stop()
    started = threading.Event()
    outcome: list[bool] = []

    def wait() -> None:
        started.set()
        outcome.append(automation._wait_action_delay(30.0))

    worker = threading.Thread(target=wait, daemon=True)
    worker.start()
    try:
        assert started.wait(timeout=1)
        automation.request_stop()
        worker.join(timeout=1)
        assert not worker.is_alive()
        assert outcome == [False]
    finally:
        automation.clear_stop()


def test_cancelled_ydotool_drag_always_releases_mouse_button(monkeypatch) -> None:
    invocations: list[list[str]] = []
    waits = iter([True, False])
    monkeypatch.setattr(automation, "_broker_owned_input_executor_available", lambda: True)
    monkeypatch.setattr(automation, "_is_wayland", lambda: True)
    monkeypatch.setattr(
        automation.portal_input,
        "get_portal_client",
        lambda: SimpleNamespace(is_available=lambda: False),
    )
    monkeypatch.setattr(automation, "is_experimental_uinput_enabled", lambda: True)
    monkeypatch.setattr(automation.shutil, "which", lambda _name: "/usr/bin/ydotool")
    monkeypatch.setattr(automation, "_ydotool_env", lambda: {})
    monkeypatch.setattr(automation, "_wait_action_delay", lambda _seconds: next(waits))

    def run(args, **_kwargs):
        invocations.append(list(args))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(automation.subprocess, "run", run)
    result = automation._exec_drag(1, 2, 3, 4)
    assert result == "Automation stopped by user."
    assert invocations[-1] == ["ydotool", "click", "0x80"]
