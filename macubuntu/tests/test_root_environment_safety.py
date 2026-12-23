from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

MACUBUNTU_DIR = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(os.geteuid() != 0, reason="validates the installer's root-only rejection")
def test_installer_explicitly_refuses_root() -> None:
    result = subprocess.run(
        ["bash", str(MACUBUNTU_DIR / "install.sh"), "--dry-run"],
        cwd=MACUBUNTU_DIR,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 1
    assert "Do NOT run as root" in result.stderr


@pytest.mark.skipif(os.geteuid() != 0, reason="validates InputBroker's privileged-session guard")
def test_input_broker_explicitly_refuses_root(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    sys.path.insert(0, str(MACUBUNTU_DIR / "features" / "celina"))
    from celina_pkg import automation

    monkeypatch.setattr(automation, "is_stop_requested", lambda: False)
    allowed, reason = automation.InputBroker().check_allowed(password_focused=False)
    assert not allowed
    assert "privileged" in reason.lower()
