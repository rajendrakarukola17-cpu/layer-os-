"""Optional pip paths must not be redirected away from their intended venv."""
from __future__ import annotations

from pathlib import Path
import sys

import pytest

from test_ops_pip_lock_phase1 import context, run_pip  # noqa: F401
from test_celina_stage70_phase1 import run_stage, stage_fixture  # noqa: F401


@pytest.mark.parametrize("variable", ["PIP_TARGET", "PIP_PREFIX", "PIP_USER", "PIP_INDEX_URL"])
def test_ops_pip_does_not_inherit_redirects(context, tmp_path, variable):
    _, venv, _, env = context
    trace = tmp_path / "observed"
    pip = venv / "bin/pip"
    pip.write_text('#!/bin/sh\nprintf "%s|%s|%s|%s|%s\\n" "${PIP_TARGET:-}" "${PIP_PREFIX:-}" "${PIP_USER:-}" "${PIP_INDEX_URL:-}" "${PIP_CONFIG_FILE:-}" > "$TEST_OBSERVED"\n')
    env.update(TEST_OBSERVED=str(trace), **{variable: str(tmp_path / "redirect")})
    result = run_pip(context, "fixture==1")
    assert result.returncode == 0, result.stdout + result.stderr
    assert trace.read_text().strip() == "||||/dev/null"


def test_ops_rejects_wrong_interpreter_prefix_before_pip(context, tmp_path):
    _, venv, trace, _ = context
    python = venv / "bin/python"
    import shlex

    python.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} "$@"\n')
    (venv / "pyvenv.cfg").write_text("home = /nonexistent\n")
    result = run_pip(context, "fixture==1")
    assert result.returncode != 0
    assert not trace.exists()


def test_ops_rejects_symlinked_venv_before_pip(context, tmp_path):
    _, venv, trace, env = context
    link = tmp_path / "symlink-venv"
    link.symlink_to(venv, target_is_directory=True)
    result = run_pip(context, "fixture==1", env_extra={"CELINA_VENV": str(link)})
    assert result.returncode != 0
    assert not trace.exists()


def test_stage_voice_does_not_inherit_pip_redirects(stage_fixture, tmp_path):
    _, _, env = stage_fixture
    trace = tmp_path / "observed"
    env.update(TEST_OBSERVED=str(trace), PIP_TARGET=str(tmp_path / "wrong"),
               PIP_PREFIX=str(tmp_path / "prefix"), PYTHONHOME=str(tmp_path / "python-home"))
    result, calls = run_stage(stage_fixture)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "voice" in calls
    assert trace.read_text().strip() == "|||/dev/null"


def test_stage_voice_rejects_symlinked_venv(stage_fixture, tmp_path):
    root, home, env = stage_fixture
    external = tmp_path / "external"
    (external / "bin").mkdir(parents=True)
    (external / "pyvenv.cfg").write_text("fixture\n")
    (external / "bin/python").write_text('#!/bin/sh\necho voice >> "$CALL_LOG"\nexit 0\n')
    (external / "bin/python").chmod(0o755)
    installer = root / "features/celina/install.sh"
    installer.write_text('''#!/bin/bash
if [ "${1:-}" = --check-upgrade ]; then echo preflight >> "$CALL_LOG"; exit 0; fi
echo installer >> "$CALL_LOG"
mkdir -p "$HOME/.local/share/celina"
ln -s "$TEST_EXTERNAL" "$HOME/.local/share/celina/venv"
''')
    env["TEST_EXTERNAL"] = str(external)
    result, calls = run_stage(stage_fixture)
    assert result.returncode == 0
    assert "voice" not in calls
    assert "WARN" in result.stderr
    assert list((external / "bin").iterdir()) == [external / "bin/python"]


def test_ops_uses_interpreter_module_not_pip_executable(context, tmp_path):
    _, venv, _, env = context
    observed = tmp_path / "interpreter"
    bad = tmp_path / "unexpected-pip-script"
    (venv / "bin/python").write_text(
        '#!/bin/sh\nif [ "$1" = -I ]; then exit 0; fi\n'
        'printf "%s\\n" "$*" > "$TEST_INTERPRETER"\nexit 0\n'
    )
    (venv / "bin/pip").write_text('#!/bin/sh\ntouch "$TEST_UNEXPECTED"\nexit 99\n')
    env.update(TEST_INTERPRETER=str(observed), TEST_UNEXPECTED=str(bad))
    result = run_pip(context, "fixture==1")
    assert result.returncode == 0, result.stderr
    assert observed.read_text().startswith("-m pip install ")
    assert not bad.exists()


def test_ops_refuses_managed_layout_before_pip(context):
    home, _, trace, _ = context
    root = home / ".local/share/celina"
    root.mkdir(parents=True)
    (root / "current").symlink_to("releases/old")
    result = run_pip(context, "fixture==1")
    assert result.returncode != 0 and "managed" in result.stderr.lower()
    assert not trace.exists()


def test_stage_refuses_managed_layout_before_pip(stage_fixture):
    root, _, env = stage_fixture
    installer = root / "features/celina/install.sh"
    text = installer.read_text()
    text += 'ln -s releases/fixture "$HOME/.local/share/celina/current"\n'
    installer.write_text(text)
    result, calls = run_stage(stage_fixture)
    assert result.returncode == 0
    assert "voice" not in calls and "managed" in result.stderr.lower()


def test_stage_refuses_wrong_interpreter_prefix(stage_fixture):
    stage_fixture[2]["TEST_PREFIX_RESULT"] = "42"
    result, calls = run_stage(stage_fixture)
    assert result.returncode == 0
    assert "voice" not in calls and "prefix" in result.stderr.lower()


def test_ops_real_venv_real_pip_already_satisfied(context, tmp_path):
    import os
    import subprocess

    home, _, _, _ = context
    real_venv = tmp_path / "actual-venv"
    result = subprocess.run([sys.executable, "-m", "venv", str(real_venv)],
                            env={"HOME": str(home), "PATH": os.environ["PATH"]},
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    result = run_pip(context, "pip", env_extra={"CELINA_VENV": str(real_venv)})
    assert result.returncode == 0, result.stdout + result.stderr
    assert (real_venv / "pyvenv.cfg").is_file()
    assert "pip: 1 requirement(s)" in result.stdout


def test_ops_rejects_symlinked_venv_configuration(context, tmp_path):
    _, venv, trace, _ = context
    cfg = venv / "pyvenv.cfg"
    cfg.unlink()
    outside = tmp_path / "outside-config"
    outside.write_text("fixture\n")
    cfg.symlink_to(outside)
    result = run_pip(context, "fixture==1")
    assert result.returncode != 0 and "unsafe" in result.stderr.lower()
    assert not trace.exists() and outside.read_text() == "fixture\n"


def test_ops_clears_python_overrides(context, tmp_path):
    _, venv, _, env = context
    trace = tmp_path / "python-variables"
    pip = venv / "bin/pip"
    pip.write_text(
        '#!/bin/sh\nprintf "%s|%s|%s|%s|%s\\n" "${PYTHONHOME:-}" '
        '"${PYTHONPATH:-}" "${PYTHONUSERBASE:-}" "${VIRTUAL_ENV:-}" '
        '"${PYTHONNOUSERSITE:-}" > "$TEST_OBSERVED"\n'
    )
    env.update(TEST_OBSERVED=str(trace), PYTHONHOME=str(tmp_path / "wrong-home"),
               PYTHONPATH=str(tmp_path / "wrong-path"), PYTHONUSERBASE=str(tmp_path / "wrong-base"),
               VIRTUAL_ENV=str(tmp_path / "wrong-venv"))
    result = run_pip(context, "fixture==1")
    assert result.returncode == 0, result.stdout + result.stderr
    assert trace.read_text().strip() == "||||1"
