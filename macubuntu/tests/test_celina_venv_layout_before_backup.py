"""Unsafe existing venv internals must be refused before backup or mutation."""
from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

from test_celina_installer_phase1_safety import simulated_install  # noqa: F401


@pytest.mark.parametrize("kind", ["bin-symlink", "bin-file", "config-symlink", "config-directory"])
def test_installer_refuses_unsafe_venv_internals_before_backup_or_python(simulated_install, tmp_path, kind):
    source, home, env = simulated_install
    root = home / ".local/share/celina"
    venv = root / "venv"
    venv.mkdir(parents=True)
    (venv / "keep").write_text("preserve")
    outside = tmp_path / "outside"
    if kind == "bin-symlink":
        outside.mkdir()
        (outside / "keep").write_text("external")
        (venv / "bin").symlink_to(outside, target_is_directory=True)
    elif kind == "bin-file":
        (venv / "bin").write_text("operator file")
    elif kind == "config-symlink":
        outside.write_text("external")
        (venv / "pyvenv.cfg").symlink_to(outside)
    else:
        (venv / "pyvenv.cfg").mkdir()
    called = tmp_path / "python-called"
    fake = Path(env["PATH"].split(":")[0]) / "python3"
    fake.write_text(fake.read_text().replace("#!/bin/sh\n", '#!/bin/sh\ntouch "$CALLED"\n', 1))
    env["CALLED"] = str(called)
    result = subprocess.run(["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode != 0
    assert "venv" in result.stderr.lower()
    assert not called.exists()
    assert (venv / "keep").read_text() == "preserve"
    assert not list(root.glob(".venv-backup.*"))
    if kind == "bin-symlink":
        assert (venv / "bin").is_symlink() and (outside / "keep").read_text() == "external"
    if kind == "config-symlink":
        assert (venv / "pyvenv.cfg").is_symlink() and outside.read_text() == "external"
