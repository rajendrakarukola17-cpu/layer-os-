"""Temporary-home checks for config import-time dry-run permission safety."""
from pathlib import Path
import os
import stat
import subprocess
import sys

import pytest


CONFIG_NAMES = ("env", "neural-schema.json", "mcp-servers.json", "iot-allowlist.json")


def run_config(home, dry_run):
    env = {
        "HOME": str(home),
        "TARGET_HOME": str(home),
        "XDG_RUNTIME_DIR": str(home / "nonexistent-runtime"),
        "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "features" / "celina"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
    }
    if dry_run:
        env["DRY_RUN"] = "1" if dry_run is True else dry_run
    return subprocess.run(
        [sys.executable, "-c", "from celina_pkg import config; print(config.BASE_DIR)"],
        env=env, text=True, capture_output=True, timeout=15, check=True,
    )


@pytest.mark.parametrize("name", CONFIG_NAMES)
def test_dry_run_import_does_not_chmod_existing_config(tmp_path, name):
    home = tmp_path / "home"
    directory = home / ".config" / "celina"
    directory.mkdir(parents=True)
    target = directory / name
    target.write_text("{}\n" if name.endswith(".json") else "# fixture\n", encoding="utf-8")
    target.chmod(0o644)
    content = target.read_bytes()
    run_config(home, dry_run=True)
    assert stat.S_IMODE(target.stat().st_mode) == 0o644
    assert target.read_bytes() == content
    assert not (home / ".local").exists()


@pytest.mark.parametrize("name", CONFIG_NAMES)
def test_dry_run_import_does_not_chmod_symlink_target(tmp_path, name):
    home = tmp_path / "home"
    directory = home / ".config" / "celina"
    directory.mkdir(parents=True)
    target = tmp_path / "fixture-target"
    target.write_text("{}\n" if name.endswith(".json") else "# fixture\n", encoding="utf-8")
    target.chmod(0o644)
    (directory / name).symlink_to(target)
    run_config(home, dry_run=True)
    assert stat.S_IMODE(target.stat().st_mode) == 0o644
    assert (directory / name).is_symlink()
    assert not (home / ".local").exists()


@pytest.mark.parametrize("name", CONFIG_NAMES)
def test_non_dry_run_retains_existing_file_hardening(tmp_path, name):
    home = tmp_path / "home"
    directory = home / ".config" / "celina"
    directory.mkdir(parents=True)
    target = directory / name
    target.write_text("{}\n" if name.endswith(".json") else "# fixture\n", encoding="utf-8")
    target.chmod(0o644)
    run_config(home, dry_run=False)
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert (home / ".local/share/celina").is_dir()


def test_dry_run_empty_home_does_not_create_runtime_directories(tmp_path):
    home = tmp_path / "empty-home"
    home.mkdir()
    run_config(home, dry_run=True)
    assert not list(home.iterdir())


@pytest.mark.parametrize("value", ["0", "true"])
def test_only_exact_one_selects_config_dry_run(tmp_path, value):
    home = tmp_path / "home"
    directory = home / ".config" / "celina"
    directory.mkdir(parents=True)
    target = directory / "env"
    target.write_text("# fixture\n", encoding="utf-8")
    target.chmod(0o644)
    run_config(home, dry_run=value)
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
