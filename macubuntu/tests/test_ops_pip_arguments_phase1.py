"""Registry pip entries cannot be interpreted as pip command options."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from test_ops_install_phase1_safety import ops_fixture, run_install  # noqa: F401
from test_ops_pip_lock_phase1 import context, run_pip  # noqa: F401


@pytest.mark.parametrize("entry", ["--target=/tmp/nope", "--prefix=/tmp/nope", "--user", "-r", "-t/tmp/nope", " --target=/tmp/nope", "", "  ", "pkg\n--target=/tmp/nope"])
def test_direct_pip_helper_rejects_option_and_malformed_entries(context, entry):
    home, _, trace, _ = context
    result = run_pip(context, entry, "fixture==1")
    assert result.returncode != 0, result.stdout + result.stderr
    assert "pip" in (result.stdout + result.stderr).lower()
    assert not trace.exists()
    assert not (home / ".local/share/celina/.install.lock").exists()


@pytest.mark.parametrize("value", [["--target=/tmp/nope", "fixture==1"], "--user", [True], [None], ["pkg\n--user"], [""]])
def test_invalid_later_feature_is_rejected_before_any_feature_actions(ops_fixture, value):
    _, trace, registry, env = ops_fixture
    data = json.loads(registry.read_text())
    data["dependent"]["pip"] = value
    registry.write_text(json.dumps(data))
    result = run_install(ops_fixture, "--enable", "dependent")
    assert result.returncode != 0
    assert "pip" in (result.stdout + result.stderr).lower()
    assert not trace.exists()
    assert not Path(env["OPS_STATE_DIR"]).exists()


def test_valid_requirement_strings_are_passed_as_single_arguments(context):
    _, venv, _, env = context
    trace = Path(env["TEST_PIP_TRACE"])
    (venv / "bin/pip").write_text('#!/bin/sh\nprintf "<%s>\\n" "$@" > "$TEST_PIP_TRACE"\n')
    requirement = "example[extra]>=1; python_version < '4'"
    result = run_pip(context, requirement)
    assert result.returncode == 0, result.stdout + result.stderr
    lines = trace.read_text().splitlines()
    assert f"<{requirement}>" in lines
    assert "<-->" in lines
    assert lines.index("<-->") < lines.index(f"<{requirement}>")


def test_dry_run_rejects_options_without_writes(context):
    home, _, trace, _ = context
    result = run_pip(context, "--target=/tmp/nope", env_extra={"DRY_RUN": "1"})
    assert result.returncode != 0
    assert not trace.exists()
    assert not (home / ".local/share/celina").exists()


def test_invalid_registry_pip_dry_run_remains_write_free(ops_fixture):
    home, trace, registry, env = ops_fixture
    data = json.loads(registry.read_text())
    data["dependent"]["pip"] = ["--target=/tmp/nope"]
    registry.write_text(json.dumps(data))
    result = run_install(ops_fixture, "--enable", "dependent", "--dry-run")
    assert result.returncode != 0
    assert not trace.exists() and not Path(env["OPS_STATE_DIR"]).exists()
    assert not Path(env["OPS_LOG_DIR"]).exists()
    assert not list(home.iterdir())


def test_helper_does_not_echo_requirement_values(context):
    requirement = "example @ https://example.invalid/example.whl?token=FIXTURE_ONLY"
    for overrides in ({}, {"DRY_RUN": "1"}):
        result = run_pip(context, requirement, env_extra=overrides)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "FIXTURE_ONLY" not in result.stdout + result.stderr
