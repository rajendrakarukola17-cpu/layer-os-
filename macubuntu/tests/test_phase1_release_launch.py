"""Isolated tests for an unintegrated generation-pinned launch primitive."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from celina_pkg import release_launch, release_switch


@pytest.fixture
def release_root(tmp_path):
    root = tmp_path / "home with spaces/celina"
    (root / "releases").mkdir(parents=True)
    for name in ("old", "new"):
        release = root / "releases" / name
        pkg = release / "app/celina_pkg"
        pkg.mkdir(parents=True)
        (pkg / "__init__.py").write_text("")
        (pkg / "__main__.py").write_text(
            "import json, os, sys\n"
            f"print(json.dumps({{'app': {name!r}, 'prefix': sys.prefix, "
            "'path': os.environ.get('PYTHONPATH'), 'args': sys.argv[1:], "
            "'home': os.environ.get('PYTHONHOME'), 'no_user': os.environ.get('PYTHONNOUSERSITE')}))\n"
        )
        (release / "venv/bin").mkdir(parents=True)
        (release / "venv/bin/python").symlink_to(sys.executable)
        (release / "venv/pyvenv.cfg").write_text(
            f"home = {Path(sys.executable).resolve().parent}\ninclude-system-site-packages = false\n"
        )
        (release / "READY.json").write_text(json.dumps({"format": "celina.release.v1", "id": name}))
    return root


def test_missing_pointer_fails_before_exec(release_root, monkeypatch):
    called = []
    monkeypatch.setattr(release_launch.os, "execve", lambda *args: called.append(args))
    with pytest.raises(release_switch.ReleaseLayoutError, match="active"):
        release_launch.launch(release_root, "celina_pkg", [])
    assert called == []


def test_only_known_module_targets_are_accepted(release_root, monkeypatch):
    release_switch.activate(release_root, "old")
    called = []
    monkeypatch.setattr(release_launch.os, "execve", lambda *args: called.append(args))
    for module in ("os", "celina_pkg.router;evil", "-c", "celina_pkg.not_a_wrapper", ""):
        with pytest.raises(ValueError, match="module"):
            release_launch.launch(release_root, module, [])
    assert called == []


def test_exec_arguments_and_environment_are_pinned_to_one_generation(release_root, monkeypatch):
    release_switch.activate(release_root, "old")
    observed = []

    def capture(executable, argv, env):
        release_switch.activate(release_root, "new")
        observed.append((executable, argv, env))
        raise RuntimeError("exec captured")

    monkeypatch.setattr(release_launch.os, "execve", capture)
    monkeypatch.setenv("PYTHONPATH", "/bad/imports")
    monkeypatch.setenv("PYTHONHOME", "/bad/home")
    monkeypatch.setenv("PYTHONUSERBASE", "/bad/user")
    monkeypatch.setenv("OTHER_FIXTURE", "kept")
    with pytest.raises(RuntimeError, match="exec captured"):
        release_launch.launch(release_root, "celina_pkg.router", ["one two", "--flag"])
    executable, argv, env = observed[0]
    old = release_root / "releases/old"
    assert executable == str(old / "venv/bin/python")
    assert argv == [executable, "-P", "-m", "celina_pkg.router", "one two", "--flag"]
    assert env["PYTHONPATH"] == str(old / "app")
    assert "PYTHONHOME" not in env and "PYTHONUSERBASE" not in env
    assert env["PYTHONNOUSERSITE"] == "1" and env["OTHER_FIXTURE"] == "kept"
    assert release_switch.resolve_active(release_root).name == "new"


def test_real_exec_remains_pinned_if_switch_occurs_after_resolution(release_root, tmp_path):
    release_switch.activate(release_root, "old")
    malicious = tmp_path / "cwd/celina_pkg"
    malicious.mkdir(parents=True)
    (malicious / "__main__.py").write_text("raise RuntimeError('cwd import shadowed app')\n")
    (malicious / "__init__.py").write_text("")
    script = """
import os
from pathlib import Path
from celina_pkg import release_launch, release_switch
root = Path(os.environ['ROOT_FIXTURE'])
real_exec = os.execve
def switch_then_exec(path, argv, env):
    release_switch.activate(root, 'new')
    real_exec(path, argv, env)
release_launch.os.execve = switch_then_exec
release_launch.launch(root, 'celina_pkg', ['argument with space', '--flag'])
"""
    env = os.environ.copy()
    env["ROOT_FIXTURE"] = str(release_root)
    # The bootstrap test process needs the prototype package; launch replaces it.
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "features/celina")
    env.pop("PYTHONHOME", None)
    result = subprocess.run(
        [sys.executable, "-P", "-c", script],
        cwd=malicious.parent,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    value = json.loads(result.stdout)
    old = release_root / "releases/old"
    assert value["app"] == "old"
    assert Path(value["prefix"]).samefile(old / "venv")
    assert value["path"] == str(old / "app")
    assert value["args"] == ["argument with space", "--flag"]
    assert value["home"] is None and value["no_user"] == "1"
    assert release_switch.resolve_active(release_root).name == "new"


def test_broken_pointer_and_preparing_generation_refuse_launch(release_root, monkeypatch):
    release_switch.activate(release_root, "old")
    (release_root / "releases/old/.PREPARING").touch()
    called = []
    monkeypatch.setattr(release_launch.os, "execve", lambda *args: called.append(args))
    with pytest.raises(release_switch.ReleaseLayoutError):
        release_launch.launch(release_root, "celina_pkg", [])
    assert called == []


def test_pythonpath_separator_in_root_is_rejected_before_exec(release_root, tmp_path, monkeypatch):
    import shutil

    colon_root = tmp_path / "colon:path/celina"
    colon_root.parent.mkdir()
    shutil.copytree(release_root, colon_root, symlinks=True)
    release_switch.activate(colon_root, "old")
    called = []
    monkeypatch.setattr(release_launch.os, "execve", lambda *args: called.append(args))
    with pytest.raises(ValueError, match="PYTHONPATH"):
        release_launch.launch(colon_root, "celina_pkg", [])
    assert not called


@pytest.mark.parametrize("args", ["one string", b"bytes", ["valid", 7], ["valid", b"bytes"]])
def test_invalid_argument_sequences_do_not_exec(release_root, monkeypatch, args):
    release_switch.activate(release_root, "old")
    called = []
    monkeypatch.setattr(release_launch.os, "execve", lambda *items: called.append(items))
    with pytest.raises(ValueError, match="Arguments"):
        release_launch.launch(release_root, "celina_pkg", args)
    assert called == []


def test_allowed_modules_cover_current_installer_wrapper_targets():
    import re

    installer = Path(__file__).resolve().parents[1] / "features/celina/install.sh"
    targets = set(
        re.findall(r"^make_wrapper\s+\S+\s+(celina_pkg(?:\.[\w]+)*)", installer.read_text(), re.M)
    )
    assert targets
    package_builder = Path(__file__).resolve().parents[1] / "tools/build-deb.sh"
    package_targets = set(re.findall(
        r"^make_system_celina_wrapper\s+\S+\s+(celina_pkg(?:\.[\w]+)*)",
        package_builder.read_text(), re.M,
    ))
    assert package_targets
    assert targets | package_targets == release_launch._WRAPPER_MODULES
