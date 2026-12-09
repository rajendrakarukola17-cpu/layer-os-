"""Production wrapper/bootstrap integration in disposable installations."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from test_celina_installer_phase1_safety import simulated_install  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "features/celina/runtime_launcher.py"


def make_release(root, name):
    release = root / "releases" / name
    pkg = release / "app/celina_pkg"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "__main__.py").write_text(
        "import json,os,sys\n"
        f"print(json.dumps({{'release':{name!r},'prefix':sys.prefix,'args':sys.argv[1:],"
        "'pythonpath':os.environ.get('PYTHONPATH'),'home':os.environ.get('PYTHONHOME')}))\n"
    )
    (release / "venv/bin").mkdir(parents=True)
    (release / "venv/bin/python").symlink_to(sys.executable)
    (release / "venv/pyvenv.cfg").write_text(f"home = {Path(sys.executable).resolve().parent}\n")
    (release / "READY.json").write_text(json.dumps({"format": "celina.release.v1", "id": name}))
    return release


def test_real_installer_publishes_and_uses_independent_legacy_bootstrap(simulated_install):
    source, home, env = simulated_install
    result = subprocess.run(["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    share = home / ".local/share/celina"
    launcher = share / "runtime_launcher.py"
    wrapper = home / ".local/bin/celina"
    assert launcher.is_file()
    assert "runtime_launcher.py" in wrapper.read_text()
    result = subprocess.run([str(wrapper)], env=env, cwd=home, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "fixture celina" in result.stdout


@pytest.mark.parametrize("flags", [[], ["--check-upgrade"], ["--dry-run"]])
def test_installer_refuses_to_overlay_a_managed_current_pointer(simulated_install, flags):
    source, home, env = simulated_install
    share = home / ".local/share/celina"
    share.mkdir(parents=True)
    (share / "current").symlink_to("releases/release-1")
    result = subprocess.run(["/bin/bash", str(source / "install.sh"), *flags], env=env, cwd=home,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode != 0
    assert (share / "current").is_symlink()
    assert not (share / "venv").exists() and not (share / "app").exists()


def test_standalone_launcher_uses_one_managed_pair(tmp_path):
    root = tmp_path / "home with spaces/celina"
    root.mkdir(parents=True)
    old = make_release(root, "old")
    (root / "current").symlink_to("releases/old")
    env = dict(os.environ, PYTHONPATH="/hostile/path", PYTHONHOME="/hostile/home")
    # -I protects the bootstrap from inherited Python configuration.
    env.pop("PYTHONHOME")
    result = subprocess.run([sys.executable, "-I", str(LAUNCHER), str(root), "celina_pkg", "argument with space"],
                            env=env, cwd=tmp_path, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["release"] == "old"
    assert Path(payload["prefix"]).samefile(old / "venv")
    assert payload["pythonpath"] == str(old / "app")
    assert payload["args"] == ["argument with space"]
    assert payload["home"] is None


def test_launcher_refuses_managed_pointer_plus_legacy_layout(tmp_path):
    root = tmp_path / "celina"
    root.mkdir()
    make_release(root, "old")
    (root / "current").symlink_to("releases/old")
    (root / "app").mkdir()
    result = subprocess.run([sys.executable, "-I", str(LAUNCHER), str(root), "celina_pkg"],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode != 0
    assert "legacy" in result.stderr.lower()


def test_installed_wrapper_executes_managed_generation_in_disposable_layout(simulated_install):
    import shutil

    source, home, env = simulated_install
    result = subprocess.run(["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    share = home / ".local/share/celina"
    # Model a separate already-prepared fixture; this is not a legacy migration.
    shutil.rmtree(share / "app")
    shutil.rmtree(share / "venv")
    release = make_release(share, "managed")
    (share / "current").symlink_to("releases/managed")
    result = subprocess.run([str(home / ".local/bin/celina"), "foo bar"], env=env, cwd=home,
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
    value = json.loads(result.stdout)
    assert value["release"] == "managed"
    assert Path(value["prefix"]).samefile(release / "venv")
    assert value["args"] == ["foo bar"]


def test_real_exec_remains_pinned_when_pointer_switches_after_resolution(tmp_path):
    root = tmp_path / "celina"
    root.mkdir()
    old = make_release(root, "old")
    make_release(root, "new")
    (root / "current").symlink_to("releases/old")
    script = """
import importlib.util, os
from pathlib import Path
spec=importlib.util.spec_from_file_location('launcher',os.environ['LAUNCHER_FIXTURE'])
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
root=Path(os.environ['ROOT_FIXTURE'])
real_exec=os.execve
def switch_then_exec(path, argv, env):
    link=root/'switch.tmp'; link.symlink_to('releases/new'); os.replace(link,root/'current')
    real_exec(path,argv,env)
m.os.execve=switch_then_exec
m.launch(root,'celina_pkg',['space argument'])
"""
    env = dict(os.environ, ROOT_FIXTURE=str(root), LAUNCHER_FIXTURE=str(LAUNCHER),
               PYTHONHOME="/hostile/pythonhome", PYTHONPATH="/hostile/pythonpath")
    result = subprocess.run([sys.executable, "-I", "-c", script], env=env, cwd=tmp_path,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
    value = json.loads(result.stdout)
    assert value["release"] == "old"
    assert Path(value["prefix"]).samefile(old / "venv")
    assert value["args"] == ["space argument"] and value["home"] is None
    assert os.readlink(root / "current") == "releases/new"


@pytest.mark.parametrize("problem", ["bad-pointer", "preparing", "bad-marker", "marker-symlink", "unknown-module"])
def test_launcher_refuses_unvalidated_release_or_module(tmp_path, problem):
    root = tmp_path / "celina"
    root.mkdir()
    release = make_release(root, "one")
    (root / "current").symlink_to("../escape" if problem == "bad-pointer" else "releases/one")
    if problem == "preparing":
        (release / ".PREPARING").touch()
    if problem == "bad-marker":
        (release / "READY.json").write_text('{"format":"celina.release.v1","id":"other"}')
    if problem == "marker-symlink":
        (release / "READY.json").unlink()
        (release / "READY.json").symlink_to(tmp_path / "outside")
        (tmp_path / "outside").write_text("{}")
    module = "os" if problem == "unknown-module" else "celina_pkg"
    result = subprocess.run([sys.executable, "-I", str(LAUNCHER), str(root), module],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode != 0
    assert "refused" in result.stderr.lower()


def test_launcher_refuses_path_list_separator(tmp_path):
    root = tmp_path / "colon:root"
    root.mkdir()
    result = subprocess.run([sys.executable, "-I", str(LAUNCHER), str(root), "celina_pkg"],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode != 0
    assert "invalid" in result.stderr.lower()


def test_failed_bootstrap_staging_preserves_old_bootstrap_and_wrappers(simulated_install):
    source, home, env = simulated_install
    share = home / ".local/share/celina"
    share.mkdir(parents=True)
    previous = share / "runtime_launcher.py"
    previous.write_text("previous bootstrap")
    fake = Path(env["PATH"].split(":")[0]) / "install"
    fake.write_text(
        '#!/bin/sh\n'
        'for arg in "$@"; do case "$arg" in */.runtime-launcher.*) exit 33;; esac; done\n'
        'exec /usr/bin/install "$@"\n'
    )
    fake.chmod(0o755)
    result = subprocess.run(["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode != 0
    assert previous.read_text() == "previous bootstrap"
    assert (home / ".local/bin/celina").read_text() == "old wrapper\n"
    assert not list(share.glob(".runtime-launcher.*"))


def test_missing_bootstrap_stops_before_venv_setup(simulated_install):
    source, home, env = simulated_install
    (source / "runtime_launcher.py").unlink()
    result = subprocess.run(["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode != 0
    assert "launcher" in (result.stdout + result.stderr).lower()
    assert not (home / ".local/share/celina/venv").exists()


def test_bootstrap_module_allowlist_matches_installed_wrappers():
    import importlib.util
    import re

    spec = importlib.util.spec_from_file_location("runtime_launcher", LAUNCHER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    installer = (ROOT / "features/celina/install.sh").read_text()
    targets = set(re.findall(r"^make_wrapper\s+\S+\s+(celina_pkg(?:\.[\w]+)*)", installer, re.M))
    builder = (ROOT / "tools/build-deb.sh").read_text()
    package_targets = set(re.findall(
        r"^make_system_celina_wrapper\s+\S+\s+(celina_pkg(?:\.[\w]+)*)", builder, re.M,
    ))
    assert package_targets
    assert targets | package_targets == module._MODULES
