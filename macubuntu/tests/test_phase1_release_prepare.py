"""Experimental generation preparation with fake Python and pip, never real installs."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

import pytest

from celina_pkg import release_prepare, release_switch


@pytest.fixture
def prepare_fixture(tmp_path: Path, monkeypatch):
    root = tmp_path / "home with spaces/.local/share/celina"
    (root / "releases").mkdir(parents=True)
    source = tmp_path / "fixture source"
    for part in ("celina_pkg", "celina_hardware", "config", "models"):
        (source / part).mkdir(parents=True)
    (source / "celina_pkg/__main__.py").write_text("print('fixture')\n")
    (source / "celina_pkg/router.py").write_text("fixture = True\n")
    (source / "celina_pkg/gear0_5_smolLM.py").write_text("gear0_5_smolLM_available = True\n")
    (source / "models/models.yaml").write_text("default: fixture\n")
    (source / "requirements.lock").write_text("# fixture lock\n")
    log = tmp_path / "commands.log"
    monkeypatch.setenv("FAKE_LOG", str(log))
    python = tmp_path / "fake-python"
    python.write_text("""#!/bin/sh
if [ "$1" = -m ] && [ "$2" = venv ]; then
  echo venv >> "$FAKE_LOG"
  [ "${FAIL_STEP:-}" = venv ] && exit 19
  /bin/mkdir -p "$4/bin"
  [ "${NO_CFG:-0}" = 1 ] || echo "home = fixture" > "$4/pyvenv.cfg"
  cat > "$4/bin/python" <<'STUB'
#!/bin/sh
if [ "$1" = -m ] && [ "$2" = pip ]; then
  echo "pip $*" >> "$FAKE_LOG"
  [ "${FAIL_STEP:-}" = pip ] && exit 20
  exit 0
fi
if [ "$1" = -P ] && [ "$2" = -c ]; then
  echo "import $3" >> "$FAKE_LOG"
  case "$3" in
    *gear0_5_smolLM*) [ "${FAIL_STEP:-}" = secondary ] && exit 22;;
    *) [ "${FAIL_STEP:-}" = router ] && exit 21;;
  esac
  exit 0
fi
exit 90
STUB
  /bin/chmod 755 "$4/bin/python"
  exit 0
fi
exit 91
""")
    python.chmod(0o755)
    return root, source, python, log


def test_builds_at_final_path_and_does_not_activate(prepare_fixture):
    root, source, python, log = prepare_fixture
    release = release_prepare.prepare(root, "release-1", source, python_executable=python)
    assert release.path == root / "releases/release-1"
    assert release.app == release.path / "app"
    assert release.venv == release.path / "venv"
    assert (release.app / "models/models.yaml").read_text() == "default: fixture\n"
    assert json.loads((release.path / "READY.json").read_text())["id"] == "release-1"
    assert not os.path.lexists(root / "current")
    lines = log.read_text().splitlines()
    assert lines[0] == "venv"
    pip_line = next(line for line in lines if line.startswith("pip "))
    assert "--require-hashes" in pip_line and "requirements.lock" in pip_line
    assert any("celina_pkg.router" in line for line in lines)
    assert any("gear0_5_smolLM" in line for line in lines)
    assert release_switch.activate(root, "release-1").current == release


@pytest.mark.parametrize("failure", ["venv", "pip", "router", "secondary"])
def test_failed_build_remains_incomplete_and_preserves_active_release(
    prepare_fixture, monkeypatch, failure
):
    root, source, python, _ = prepare_fixture
    old = release_prepare.prepare(root, "old", source, python_executable=python)
    release_switch.activate(root, "old")
    before = (old.app / "celina_pkg/__main__.py").read_bytes()
    monkeypatch.setenv("FAIL_STEP", failure)
    with pytest.raises(subprocess.CalledProcessError):
        release_prepare.prepare(root, "new", source, python_executable=python)
    assert release_switch.resolve_active(root).name == "old"
    assert (old.app / "celina_pkg/__main__.py").read_bytes() == before
    assert (root / "releases/new").is_dir()
    assert not (root / "releases/new/READY.json").exists()
    with pytest.raises(release_switch.ReleaseLayoutError):
        release_switch.activate(root, "new")


def test_existing_generation_is_not_overwritten(prepare_fixture):
    root, source, python, _ = prepare_fixture
    existing = root / "releases/existing"
    existing.mkdir()
    (existing / "important").write_text("keep")
    with pytest.raises(FileExistsError):
        release_prepare.prepare(root, "existing", source, python_executable=python)
    assert (existing / "important").read_text() == "keep"
    assert not os.path.lexists(root / "current")


def test_explicit_operator_registry_is_copied_without_overwrite(prepare_fixture, tmp_path):
    root, source, python, _ = prepare_fixture
    registry = tmp_path / "operator-models.yaml"
    registry.write_text("operator: preserved\n")
    release = release_prepare.prepare(
        root, "one", source, python_executable=python, registry_path=registry
    )
    assert registry.read_text() == "operator: preserved\n"
    assert (release.app / "models/models.yaml").read_text() == "operator: preserved\n"


def test_missing_lockfile_refuses_before_creating_generation(prepare_fixture):
    root, source, python, _ = prepare_fixture
    (source / "requirements.lock").unlink()
    with pytest.raises(ValueError, match="requirements.lock"):
        release_prepare.prepare(root, "one", source, python_executable=python)
    assert not (root / "releases/one").exists()


def test_source_tree_symlink_is_rejected_before_copy(prepare_fixture, tmp_path):
    root, source, python, _ = prepare_fixture
    private = tmp_path / "private"
    private.write_text("untouched")
    (source / "celina_pkg/link").symlink_to(private)
    with pytest.raises(ValueError, match="symlink"):
        release_prepare.prepare(root, "one", source, python_executable=python)
    assert private.read_text() == "untouched"
    assert not os.path.lexists(root / "current")


def test_source_bytecode_is_not_copied(prepare_fixture):
    root, source, python, _ = prepare_fixture
    cache = source / "celina_pkg/__pycache__"
    cache.mkdir()
    (cache / "fixture.pyc").write_bytes(b"old bytecode")
    release = release_prepare.prepare(root, "one", source, python_executable=python)
    assert not (release.app / "celina_pkg/__pycache__").exists()


def test_missing_venv_configuration_stops_before_pip(prepare_fixture, monkeypatch):
    root, source, python, log = prepare_fixture
    monkeypatch.setenv("NO_CFG", "1")
    with pytest.raises(ValueError, match="venv"):
        release_prepare.prepare(root, "one", source, python_executable=python)
    assert log.read_text().splitlines() == ["venv"]
    assert not (root / "releases/one/READY.json").exists()
    assert (root / "releases/one/.PREPARING").exists()
    assert not os.path.lexists(root / "current")


def test_preparer_clears_inherited_pip_redirects(prepare_fixture, monkeypatch):
    root, source, python, _ = prepare_fixture
    monkeypatch.setenv("PIP_TARGET", "/unwanted-target")
    monkeypatch.setenv("PIP_PREFIX", "/unwanted-prefix")
    monkeypatch.setenv("PIP_CONFIG_FILE", "/unwanted-config")
    real_run = release_prepare.subprocess.run
    seen = []

    def inspect_env(args, **kwargs):
        env = kwargs["env"]
        if len(args) >= 3 and args[1:3] == ["-m", "pip"]:
            seen.append(dict(env))
        return real_run(args, **kwargs)

    monkeypatch.setattr(release_prepare.subprocess, "run", inspect_env)
    release_prepare.prepare(root, "one", source, python_executable=python)
    assert len(seen) == 1
    assert "PIP_TARGET" not in seen[0] and "PIP_PREFIX" not in seen[0]
    assert seen[0]["PIP_CONFIG_FILE"] == os.devnull


def test_preparing_sentinel_blocks_switch_even_with_ready_marker(prepare_fixture):
    root, source, python, _ = prepare_fixture
    release = release_prepare.prepare(root, "one", source, python_executable=python)
    (release.path / ".PREPARING").touch()
    with pytest.raises(release_switch.ReleaseLayoutError, match="incomplete"):
        release_switch.activate(root, "one")
    assert not os.path.lexists(root / "current")


def test_venv_prefix_is_checked_before_pip(prepare_fixture, monkeypatch):
    root, source, python, _ = prepare_fixture
    real_run = release_prepare.subprocess.run
    commands = []

    def record(args, **kwargs):
        commands.append(args)
        return real_run(args, **kwargs)

    monkeypatch.setattr(release_prepare.subprocess, "run", record)
    release_prepare.prepare(root, "one", source, python_executable=python)
    pip_index = next(i for i, args in enumerate(commands) if args[1:3] == ["-m", "pip"])
    checks = [args for args in commands[:pip_index] if "sys.prefix" in " ".join(args)]
    assert checks and str(root / "releases/one/venv") in checks[0]


def test_builds_actual_venv_from_empty_locked_fixture_offline(prepare_fixture):
    import sys

    root, source, _, _ = prepare_fixture
    release = release_prepare.prepare(
        root, "actual", source, python_executable=Path(sys.executable)
    )
    assert (release.venv / "pyvenv.cfg").is_file()
    result = subprocess.run(
        [str(release.venv / "bin/python"), "-P", "-c", "import sys; print(sys.prefix)"],
        env={"PATH": "/usr/bin:/bin", "HOME": str(root)},
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert Path(result.stdout.strip()).samefile(release.venv)
    assert not os.path.lexists(root / "current")


def test_colon_in_release_path_refused_before_venv_or_pip(prepare_fixture, tmp_path):
    root, source, python, log = prepare_fixture
    root = tmp_path / "colon:path/celina"
    (root / "releases").mkdir(parents=True)
    with pytest.raises(ValueError, match="PYTHONPATH"):
        release_prepare.prepare(root, "one", source, python_executable=python)
    assert not (root / "releases/one").exists()
    assert not log.exists()
