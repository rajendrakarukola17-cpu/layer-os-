"""Real installed launcher/installer lock coordination in disposable homes."""
from __future__ import annotations

import fcntl
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from test_celina_installer_phase1_safety import simulated_install  # noqa: F401
from test_ops_pip_lock_phase1 import context, run_pip  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "features/celina/runtime_launcher.py"


def make_legacy(root: Path) -> None:
    package = root / "app/celina_pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "__main__.py").write_text(
        "import os,time\n"
        "from pathlib import Path\n"
        "Path(os.environ['STARTED']).touch()\n"
        "deadline=time.monotonic()+12\n"
        "while not Path(os.environ['RELEASE']).exists() and time.monotonic()<deadline:\n"
        "    time.sleep(0.02)\n"
    )
    venv = root / "venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin/python").symlink_to(sys.executable)
    (venv / "pyvenv.cfg").write_text(f"home = {Path(sys.executable).resolve().parent}\n")


def start_launcher(root: Path, tmp_path: Path, name: str = "child"):
    started, release = tmp_path / f"{name}-started", tmp_path / f"{name}-release"
    env = dict(os.environ, STARTED=str(started), RELEASE=str(release))
    process = subprocess.Popen([sys.executable, "-I", str(LAUNCHER), str(root), "celina_pkg"],
                               env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    deadline = time.monotonic() + 8
    while not started.exists() and process.poll() is None and time.monotonic() < deadline:
        time.sleep(0.02)
    if not started.exists():
        process.terminate()
        process.wait(timeout=10)
        pytest.fail("fixture launcher did not start: " + process.stderr.read())
    return process, release


def stop_child(process, release):
    release.touch()
    process.wait(timeout=15)
    assert process.returncode == 0, process.stderr.read()


def test_running_launcher_holds_shared_lock_until_exit(tmp_path):
    root = tmp_path / "celina"
    root.mkdir()
    make_legacy(root)
    process, release = start_launcher(root, tmp_path)
    try:
        lock = root / ".install.lock"
        assert lock.exists()
        with lock.open("a") as handle:
            with pytest.raises(BlockingIOError):
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        stop_child(process, release)
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_exclusive_installer_lock_refuses_new_launch(tmp_path):
    root = tmp_path / "celina"
    root.mkdir()
    make_legacy(root)
    lock = root / ".install.lock"
    lock.touch(mode=0o600)
    started, release = tmp_path / "started", tmp_path / "release"
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = subprocess.run([sys.executable, "-I", str(LAUNCHER), str(root), "celina_pkg"],
                                env=dict(os.environ, STARTED=str(started), RELEASE=str(release)),
                                capture_output=True, text=True, timeout=3)
    assert result.returncode != 0
    assert "lock" in result.stderr.lower()
    assert not started.exists()


def test_two_launched_processes_can_share_lease(tmp_path):
    root = tmp_path / "celina"
    root.mkdir()
    make_legacy(root)
    one, release1 = start_launcher(root, tmp_path, "one")
    two = release2 = None
    try:
        two, release2 = start_launcher(root, tmp_path, "two")
        with (root / ".install.lock").open("a") as handle:
            with pytest.raises(BlockingIOError):
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        if two is not None:
            stop_child(two, release2)
        stop_child(one, release1)


def test_ops_pip_refuses_while_launcher_process_runs(context, tmp_path):
    home, _, trace, _ = context
    root = home / ".local/share/celina"
    root.mkdir(parents=True)
    make_legacy(root)
    process, release = start_launcher(root, tmp_path)
    try:
        result = run_pip(context, "fixture==1")
        assert result.returncode != 0 and "lock is busy" in result.stderr.lower()
        assert not trace.exists()
    finally:
        stop_child(process, release)
    assert run_pip(context, "fixture==1").returncode == 0


def test_real_installer_refuses_while_installed_wrapper_runs(simulated_install, tmp_path):
    source, home, env = simulated_install
    install = ["/bin/bash", str(source / "install.sh")]
    first = subprocess.run(install, env=env, cwd=home, capture_output=True, text=True, timeout=30)
    assert first.returncode == 0, first.stdout + first.stderr
    root = home / ".local/share/celina"
    package = root / "app/celina_pkg/__main__.py"
    package.write_text(
        "import os,time\nfrom pathlib import Path\n"
        "Path(os.environ['STARTED']).touch()\n"
        "deadline=time.monotonic()+12\n"
        "while not Path(os.environ['RELEASE']).exists() and time.monotonic()<deadline: time.sleep(.02)\n"
    )
    started, release = tmp_path / "installed-started", tmp_path / "installed-release"
    child_env = dict(env, STARTED=str(started), RELEASE=str(release))
    process = subprocess.Popen([str(home / ".local/bin/celina")], env=child_env, cwd=home,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        deadline = time.monotonic() + 8
        while not started.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert started.exists()
        result = subprocess.run(install, env=env, cwd=home, capture_output=True, text=True, timeout=20)
        assert result.returncode != 0
        assert "Installer lock is busy or unavailable" in result.stderr
        assert "deadline=time.monotonic()+12" in package.read_text()
    finally:
        stop_child(process, release)
    retry = subprocess.run(install, env=env, cwd=home, capture_output=True, text=True, timeout=30)
    assert retry.returncode == 0, retry.stdout + retry.stderr


def test_crashed_process_releases_lease_without_children(tmp_path):
    root = tmp_path / "celina"
    root.mkdir()
    make_legacy(root)
    process, _ = start_launcher(root, tmp_path)
    try:
        process.kill()
        process.wait(timeout=10)
        with (root / ".install.lock").open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)


def test_symlinked_lock_refused_without_writing_target(tmp_path):
    root = tmp_path / "celina"
    root.mkdir()
    make_legacy(root)
    target = tmp_path / "outside"
    target.write_text("untouched")
    (root / ".install.lock").symlink_to(target)
    started = tmp_path / "started"
    result = subprocess.run([sys.executable, "-I", str(LAUNCHER), str(root), "celina_pkg"],
                            env=dict(os.environ, STARTED=str(started), RELEASE=str(tmp_path / "release")),
                            capture_output=True, text=True, timeout=3)
    assert result.returncode != 0
    assert not started.exists() and target.read_text() == "untouched"
