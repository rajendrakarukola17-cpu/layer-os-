"""Installer validates dependency inputs before touching an existing venv."""
from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

from test_celina_installer_phase1_safety import simulated_install  # noqa: F401


@pytest.mark.parametrize("case", ["missing-core", "missing-optional"])
def test_missing_requirements_fail_before_existing_venv_mutation(simulated_install, tmp_path, case):
    source, home, env = simulated_install
    if case == "missing-core":
        (source / "requirements.lock").unlink()
    else:
        env["ENABLE_OPTIONAL_DEPS"] = "true"
    share = home / ".local/share/celina"
    venv = share / "venv"
    venv.mkdir(parents=True)
    marker = venv / "keep"
    marker.write_text("old dependencies\n")
    called = tmp_path / "python-called"
    fake_python = Path(env["PATH"].split(":")[0]) / "python3"
    fake_python.write_text('#!/bin/sh\necho called > "$TEST_CALLED"\nexit 99\n')
    env["TEST_CALLED"] = str(called)
    result = subprocess.run(["/bin/bash", str(source / "install.sh")],
                            env=env, cwd=home, capture_output=True, text=True, timeout=30)
    assert result.returncode != 0
    assert "requirements" in result.stderr.lower()
    assert not called.exists()
    assert marker.read_text() == "old dependencies\n"
    assert not (venv / "bin").exists()
    assert not (share / "app").exists()
    assert (home / ".local/bin/celina").read_text() == "old wrapper\n"
    assert not Path(env["STUB_LOG"]).exists()


def test_optional_requirements_not_required_when_feature_disabled(simulated_install):
    source, home, env = simulated_install
    result = subprocess.run(["/bin/bash", str(source / "install.sh")],
                            env=env, cwd=home, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_check_upgrade_reports_missing_inputs_without_writes(simulated_install):
    source, home, env = simulated_install
    (source / "requirements.lock").unlink()
    before = sorted(str(p.relative_to(home)) for p in home.rglob("*"))
    result = subprocess.run(["/bin/bash", str(source / "install.sh"), "--check-upgrade"],
                            env=env, cwd=home, capture_output=True, text=True, timeout=30)
    assert result.returncode != 0 and "requirements" in result.stderr.lower()
    assert sorted(str(p.relative_to(home)) for p in home.rglob("*")) == before


def test_plain_requirements_fallback_remains_supported(simulated_install):
    source, home, env = simulated_install
    (source / "requirements.lock").unlink()
    (source / "requirements.txt").write_text("# unpinned fixture\n")
    result = subprocess.run(["/bin/bash", str(source / "install.sh")],
                            env=env, cwd=home, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "unpinned" in result.stdout


def test_input_rechecked_under_installer_lock(simulated_install, tmp_path):
    source, home, env = simulated_install
    venv = home / ".local/share/celina/venv"
    venv.mkdir(parents=True)
    (venv / "keep").write_text("unchanged\n")
    fake = Path(env["PATH"].split(":")[0]) / "flock"
    fake.write_text('#!/bin/sh\n/bin/mv "$TEST_REQUIREMENTS" "$TEST_REQUIREMENTS.gone"\nexec /usr/bin/flock "$@"\n')
    fake.chmod(0o755)
    env["TEST_REQUIREMENTS"] = str(source / "requirements.lock")
    called = tmp_path / "python-called"
    fake_python = Path(env["PATH"].split(":")[0]) / "python3"
    fake_python.write_text('#!/bin/sh\necho called > "$TEST_CALLED"\nexit 99\n')
    env["TEST_CALLED"] = str(called)
    result = subprocess.run(["/bin/bash", str(source / "install.sh")],
                            env=env, cwd=home, capture_output=True, text=True, timeout=30)
    assert result.returncode != 0 and "requirements" in result.stderr.lower()
    assert not called.exists()
    assert (venv / "keep").read_text() == "unchanged\n"
    assert not (venv / "bin").exists()
