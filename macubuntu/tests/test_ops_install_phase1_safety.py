"""Registry-driven installer tests with synthetic registry and disposable HOME."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

import pytest

MACUBUNTU = Path(__file__).resolve().parents[1]
INSTALL = MACUBUNTU / "ops/bin/install_features.sh"
REGISTRY = MACUBUNTU / "ops/features.registry.json"


@pytest.fixture
def ops_fixture(tmp_path: Path):
    home = tmp_path / "home"
    home.mkdir()
    trace = tmp_path / "trace"
    core = {
        "description": "synthetic core",
        "requires": [], "apt": [], "external": [], "flatpak": [], "pip": [], "units": [],
        "post_install": ['echo core >> "$TRACE"'], "install_check": 'test -f "$HOME/core-ready"',
    }
    dependent = {
        "description": "synthetic dependency", "requires": ["core"], "apt": [], "external": [],
        "flatpak": [], "pip": [], "units": [],
        "post_install": ['echo dependent >> "$TRACE"'], "install_check": "true",
    }
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps({"_schema_version": "1", "core": core, "dependent": dependent}))
    env = dict(os.environ)
    env.pop("SUDO_USER", None)
    env.update(
        HOME=str(home), TRACE=str(trace), OPS_REGISTRY=str(registry),
        OPS_STATE_DIR=str(tmp_path / "state"), OPS_LOG_DIR=str(tmp_path / "logs"),
        XDG_CONFIG_HOME=str(tmp_path / "xdg"), OPS_ALLOW_ANY_OS="1", NO_COLOR="1", DRY_RUN="0",
    )
    return home, trace, registry, env


def run_install(ops_fixture, *args):
    _, _, _, env = ops_fixture
    return subprocess.run(
        ["/bin/bash", str(INSTALL), "--no-preflight", "--no-gate", *args],
        env=env, text=True, capture_output=True, timeout=20,
    )


def test_failed_required_probe_stops_without_marker_or_dependent(ops_fixture):
    home, trace, _, env = ops_fixture
    result = run_install(ops_fixture, "--enable", "dependent")
    assert result.returncode != 0
    assert "core" in result.stdout + result.stderr
    assert trace.read_text().splitlines() == ["core"]
    assert not (Path(env["OPS_STATE_DIR"]) / "core.installed").exists()
    assert not (Path(env["OPS_STATE_DIR"]) / "dependent.installed").exists()
    assert not (home / "core-ready").exists()


def test_stale_marker_does_not_mask_a_failed_required_probe(ops_fixture):
    _, trace, _, env = ops_fixture
    marker = Path(env["OPS_STATE_DIR"]) / "core.installed"
    marker.parent.mkdir(parents=True)
    marker.write_text('{"version":"old"}')
    result = run_install(ops_fixture, "--enable", "dependent")
    assert result.returncode != 0
    assert marker.read_text() == '{"version":"old"}'
    assert not trace.exists()
    assert not (marker.parent / "dependent.installed").exists()


def test_deferred_probe_can_be_explicitly_marked_warning(ops_fixture):
    home, _, registry, env = ops_fixture
    (home / "core-ready").touch()
    data = json.loads(registry.read_text())
    data["dependent"]["install_check"] = "false"
    data["dependent"]["install_check_policy"] = "deferred"
    registry.write_text(json.dumps(data))
    result = run_install(ops_fixture, "--enable", "dependent")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "WARN" in result.stdout
    assert (Path(env["OPS_STATE_DIR"]) / "dependent.installed").exists()


@pytest.mark.parametrize("policy", ["typo", False, None])
def test_unknown_probe_policy_fails_closed(ops_fixture, policy):
    _, trace, registry, env = ops_fixture
    data = json.loads(registry.read_text())
    data["core"]["install_check_policy"] = policy
    registry.write_text(json.dumps(data))
    result = run_install(ops_fixture, "--core-only")
    assert result.returncode != 0
    assert not trace.exists()
    assert not (Path(env["OPS_STATE_DIR"]) / "core.installed").exists()


def test_dependency_cycle_is_an_error_not_success(ops_fixture):
    _, trace, registry, env = ops_fixture
    data = json.loads(registry.read_text())
    data["core"]["requires"] = ["dependent"]
    registry.write_text(json.dumps(data))
    result = run_install(ops_fixture, "--enable", "dependent")
    assert result.returncode != 0
    assert "cycle" in (result.stdout + result.stderr).lower()
    assert not trace.exists()
    assert not (Path(env["OPS_STATE_DIR"]) / "core.installed").exists()


def test_core_probe_matches_files_the_celina_installer_creates(tmp_path):
    core = json.loads(REGISTRY.read_text())["core"]
    home = tmp_path / "home"
    home.mkdir()
    env = dict(os.environ, HOME=str(home))
    venv = home / ".local/share/celina/venv/bin/python"
    package = home / ".local/share/celina/app/celina_pkg/__main__.py"
    wrapper = home / ".local/bin/celina"
    for path in (venv, package, wrapper):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture")
    venv.chmod(0o755)
    wrapper.chmod(0o755)
    result = subprocess.run(["/bin/bash", "-c", core["install_check"]], env=env)
    assert result.returncode == 0
    wrapper.unlink()
    result = subprocess.run(["/bin/bash", "-c", core["install_check"]], env=env)
    assert result.returncode != 0


def test_dry_run_does_not_probe_or_write_markers(ops_fixture):
    _, trace, _, env = ops_fixture
    result = run_install(ops_fixture, "--enable", "dependent", "--dry-run")
    assert result.returncode == 0, result.stdout + result.stderr
    assert not trace.exists()
    assert not Path(env["OPS_STATE_DIR"]).exists()


def test_missing_dependency_is_an_error_before_execution(ops_fixture):
    _, trace, registry, _ = ops_fixture
    data = json.loads(registry.read_text())
    data["dependent"]["requires"] = ["not-present"]
    registry.write_text(json.dumps(data))
    result = run_install(ops_fixture, "--enable", "dependent")
    assert result.returncode != 0
    assert "not-present" in result.stdout + result.stderr
    assert not trace.exists()


@pytest.mark.parametrize(
    ("policy", "expected_return", "expected_list"),
    [("required", 1, "failed"), ("deferred", 0, "warned"), ("invalid", 1, "failed")],
)
def test_health_reports_probe_policy(ops_fixture, policy, expected_return, expected_list):
    _, _, registry, env = ops_fixture
    data = json.loads(registry.read_text())
    data["dependent"]["install_check"] = "false"
    data["dependent"]["install_check_policy"] = policy
    registry.write_text(json.dumps(data))
    marker = Path(env["OPS_STATE_DIR"]) / "dependent.installed"
    marker.parent.mkdir(parents=True)
    marker.write_text('{"units":[]}')
    result = subprocess.run(
        ["/bin/bash", str(MACUBUNTU / "ops/bin/health_check.sh"), "--skip-smoke", "--json"],
        env=env, text=True, capture_output=True, timeout=20,
    )
    assert result.returncode == expected_return, result.stdout + result.stderr
    report = json.loads(result.stdout)
    assert any("dependent:" in item for item in report[expected_list])


def test_marked_deferred_feature_warns_and_does_not_reinstall(ops_fixture):
    home, trace, registry, env = ops_fixture
    (home / "core-ready").touch()
    data = json.loads(registry.read_text())
    data["dependent"].update(install_check="false", install_check_policy="deferred")
    registry.write_text(json.dumps(data))
    state = Path(env["OPS_STATE_DIR"])
    state.mkdir()
    for feature in ("core", "dependent"):
        (state / f"{feature}.installed").write_text('{"version":"old"}')
    result = run_install(ops_fixture, "--enable", "dependent")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "deferred" in result.stdout.lower() and "WARN" in result.stdout
    assert not trace.exists()


def test_marker_publication_failure_stops_dependents_and_cleans_temp(ops_fixture, tmp_path):
    home, trace, _, env = ops_fixture
    (home / "core-ready").touch()
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir()
    mv = bin_dir / "mv"
    mv.write_text("#!/bin/sh\nexit 1\n")
    mv.chmod(0o755)
    env["PATH"] = f'{bin_dir}:{env["PATH"]}'
    result = run_install(ops_fixture, "--enable", "dependent")
    assert result.returncode != 0
    assert "could not write install marker" in result.stdout + result.stderr
    assert trace.read_text().splitlines() == ["core"]
    assert not list(Path(env["OPS_STATE_DIR"]).glob("core.installed*"))
