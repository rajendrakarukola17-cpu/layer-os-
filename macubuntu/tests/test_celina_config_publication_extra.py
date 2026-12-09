"""Additional failure and preflight cases for config preservation."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess

from test_celina_config_publication import install, templates
from test_celina_installer_phase1_safety import simulated_install  # noqa: F401


def test_existing_symlink_to_regular_config_is_preserved(simulated_install, tmp_path):
    source, home, env = simulated_install
    templates(source)
    target = tmp_path / "operator-config"
    target.write_text("operator settings\n")
    config = home / ".config/celina"
    config.mkdir()
    dst = config / "env"
    dst.symlink_to(target)
    result = install(source, home, env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert dst.is_symlink() and dst.resolve() == target
    assert target.read_text() == "operator settings\n"


def test_concurrent_dangling_symlink_is_preserved_and_failure_reported(simulated_install):
    source, home, env = simulated_install
    templates(source)
    fake = Path(env["PATH"].split(":")[0]) / "ln"
    fake.write_text('''#!/bin/sh
case "$4" in */.config/celina/env) /bin/ln -s missing "$4";; esac
exec /bin/ln "$@"
''')
    fake.chmod(0o755)
    result = install(source, home, env)
    assert result.returncode != 0
    config = home / ".config/celina"
    assert (config / "env").is_symlink() and os.readlink(config / "env") == "missing"
    assert not list(config.glob(".celina-default.*"))


def test_link_failure_without_competing_path_fails_without_publishing(simulated_install):
    source, home, env = simulated_install
    templates(source)
    fake = Path(env["PATH"].split(":")[0]) / "ln"
    fake.write_text('''#!/bin/sh
case "$4" in */.config/celina/env) exit 42;; esac
exec /bin/ln "$@"
''')
    fake.chmod(0o755)
    result = install(source, home, env)
    assert result.returncode != 0
    assert "Failed to publish default config env" in result.stderr
    config = home / ".config/celina"
    assert not os.path.lexists(config / "env")
    assert not list(config.glob(".celina-default.*"))


def test_config_root_rechecked_under_lock_before_venv(simulated_install, tmp_path):
    source, home, env = simulated_install
    target = tmp_path / "external"
    target.mkdir()
    config = home / ".config/celina"
    fake = Path(env["PATH"].split(":")[0]) / "flock"
    fake.write_text('''#!/bin/sh
/bin/ln -s "$TEST_EXTERNAL" "$TEST_CONFIG"
exec /usr/bin/flock "$@"
''')
    fake.chmod(0o755)
    env.update(TEST_EXTERNAL=str(target), TEST_CONFIG=str(config))
    venv = home / ".local/share/celina/venv"
    venv.mkdir(parents=True)
    (venv / "keep").write_text("untouched")
    result = install(source, home, env)
    assert result.returncode != 0 and "config root" in result.stderr.lower()
    assert config.is_symlink() and not list(target.iterdir())
    assert (venv / "keep").read_text() == "untouched"
    assert not (venv / "bin").exists()


def test_check_upgrade_refuses_symlink_config_root_without_writes(simulated_install, tmp_path):
    source, home, env = simulated_install
    target = tmp_path / "external"
    target.mkdir()
    config = home / ".config/celina"
    config.symlink_to(target)
    before = sorted(str(p.relative_to(home)) for p in home.rglob("*"))
    result = install(source, home, env, "--check-upgrade")
    assert result.returncode != 0 and "config root" in result.stderr.lower()
    assert sorted(str(p.relative_to(home)) for p in home.rglob("*")) == before
    assert not list(target.iterdir())
