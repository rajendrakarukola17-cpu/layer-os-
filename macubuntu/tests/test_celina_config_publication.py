"""Installed config defaults must not replace operator-owned paths."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess

import pytest

from test_celina_installer_phase1_safety import simulated_install  # noqa: F401


CONFIGS = ("env", "neural-schema.json", "mcp-servers.json", "iot-allowlist.json")


def templates(source):
    for name in CONFIGS:
        origin = "env.template" if name == "env" else name
        (source / "config" / origin).write_text(f"default for {name}\n")


def install(source, home, env, *args):
    return subprocess.run(["/bin/bash", str(source / "install.sh"), *args],
                          env=env, cwd=home, capture_output=True, text=True, timeout=30)


@pytest.mark.parametrize("name", CONFIGS)
@pytest.mark.parametrize("kind", ["regular", "dangling", "directory", "fifo"])
def test_existing_config_path_is_never_replaced(simulated_install, name, kind):
    source, home, env = simulated_install
    templates(source)
    config = home / ".config/celina"
    config.mkdir()
    dst = config / name
    if kind == "regular":
        dst.write_text("operator contents\n")
    elif kind == "dangling":
        dst.symlink_to("operator-target-missing")
    elif kind == "directory":
        dst.mkdir()
        (dst / "keep").write_text("operator directory\n")
    else:
        os.mkfifo(dst)
    before = dst.lstat()
    result = install(source, home, env)
    if kind == "regular":
        assert result.returncode == 0, result.stdout + result.stderr
    else:
        assert result.returncode != 0 and "preserved for review" in result.stderr
        assert not (home / ".local/share/celina/venv").exists()
    after = dst.lstat()
    assert (before.st_dev, before.st_ino, before.st_mode, before.st_mtime_ns) == (
        after.st_dev, after.st_ino, after.st_mode, after.st_mtime_ns
    )
    if kind == "regular":
        assert dst.read_text() == "operator contents\n"
    elif kind == "dangling":
        assert dst.is_symlink() and os.readlink(dst) == "operator-target-missing"
    elif kind == "directory":
        assert [p.name for p in dst.iterdir()] == ["keep"]
        assert (dst / "keep").read_text() == "operator directory\n"
    assert not list(config.glob(".celina-default.*"))


def test_missing_defaults_are_created_private_without_temps(simulated_install):
    source, home, env = simulated_install
    templates(source)
    result = install(source, home, env)
    assert result.returncode == 0, result.stdout + result.stderr
    config = home / ".config/celina"
    for name in CONFIGS:
        dst = config / name
        assert dst.read_text() == f"default for {name}\n"
        assert dst.stat().st_mode & 0o777 == 0o600
    assert not list(config.glob(".celina-default.*"))


def test_destination_created_during_publication_wins(simulated_install):
    source, home, env = simulated_install
    templates(source)
    fake = Path(env["PATH"].split(":")[0]) / "ln"
    fake.write_text('''#!/bin/sh
case "$4" in
  */.config/celina/env) printf 'concurrent operator file\\n' > "$4";;
esac
exec /bin/ln "$@"
''')
    fake.chmod(0o755)
    result = install(source, home, env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (home / ".config/celina/env").read_text() == "concurrent operator file\n"
    assert not list((home / ".config/celina").glob(".celina-default.*"))


def test_failed_default_staging_is_reported_and_not_published(simulated_install):
    source, home, env = simulated_install
    templates(source)
    fake = Path(env["PATH"].split(":")[0]) / "install"
    fake.write_text('''#!/bin/sh
case "$*" in
  *env.template*.celina-default.*) exit 42;;
esac
exec /usr/bin/install "$@"
''')
    fake.chmod(0o755)
    result = install(source, home, env)
    assert result.returncode != 0
    config = home / ".config/celina"
    assert not os.path.lexists(config / "env")
    assert not list(config.glob(".celina-default.*"))


@pytest.mark.parametrize("kind", ["symlink", "file"])
def test_unsafe_config_directory_refused_before_venv_mutation(simulated_install, tmp_path, kind):
    source, home, env = simulated_install
    config = home / ".config/celina"
    if kind == "symlink":
        target = tmp_path / "external-config"
        target.mkdir()
        (target / "keep").write_text("external unchanged\n")
        config.symlink_to(target, target_is_directory=True)
    else:
        config.write_text("user file\n")
    venv = home / ".local/share/celina/venv"
    venv.mkdir(parents=True)
    (venv / "keep").write_text("venv unchanged\n")
    result = install(source, home, env)
    assert result.returncode != 0
    assert "config" in result.stderr.lower()
    assert (venv / "keep").read_text() == "venv unchanged\n"
    assert not (venv / "bin").exists()
    if kind == "symlink":
        assert config.is_symlink()
        assert (target / "keep").read_text() == "external unchanged\n"
    else:
        assert config.read_text() == "user file\n"
