"""Real installer app-publication tests with disposable homes and stubbed pip."""
from pathlib import Path
import subprocess

import pytest

from test_celina_installer_phase1_safety import simulated_install  # noqa: F401


def test_upgrade_replaces_complete_app_without_stale_files_and_retains_old_tree(simulated_install):
    source, home, env = simulated_install
    app = home / ".local/share/celina/app"
    (app / "celina_pkg").mkdir(parents=True)
    (app / "celina_pkg/obsolete.py").write_text("legacy-only")
    (app / "models").mkdir()
    (app / "models/models.yaml").write_text("operator-owned registry")
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert not (app / "celina_pkg/obsolete.py").exists()
    assert (app / "models/models.yaml").read_text() == "operator-owned registry"
    retained = list(app.parent.glob(".app-publication.*"))
    assert len(retained) == 1
    assert (retained[0] / "celina_pkg/obsolete.py").read_text() == "legacy-only"
    assert (retained[0] / "models/models.yaml").read_text() == "operator-owned registry"


def test_installer_refuses_symlinked_app_without_replacing_it(simulated_install):
    source, home, env = simulated_install
    share = home / ".local/share/celina"
    share.mkdir(parents=True)
    real = home / "actual-app"
    real.mkdir()
    (real / "sentinel").write_text("keep")
    (share / "app").symlink_to(real, target_is_directory=True)
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode != 0
    assert (share / "app").is_symlink()
    assert (real / "sentinel").read_text() == "keep"


def test_installer_preserves_both_trees_if_error_occurs_after_exchange(simulated_install):
    source, home, env = simulated_install
    app = home / ".local/share/celina/app"
    app.mkdir(parents=True)
    (app / "old-marker").write_text("old app")
    publisher = source / "atomic_app_publish.py"
    text = publisher.read_text()
    needle = "        _renameat2(fd, stage.name, app.name, flags)\n"
    assert text.count(needle) == 1
    publisher.write_text(text.replace(needle, needle + "        raise RuntimeError('injected after rename')\n"))
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode != 0
    assert "uncertain" in result.stderr
    assert (app / "celina_pkg/router.py").is_file()
    backups = list(app.parent.glob(".app-publication.*"))
    assert len(backups) == 1
    assert (backups[0] / "old-marker").read_text() == "old app"
    assert (home / ".local/bin/celina").read_text() == "old wrapper\n"
    assert not Path(env["STUB_LOG"]).exists()


@pytest.mark.parametrize("kill_after_exchange", [False, True])
def test_publisher_kill_before_or_after_exchange_retains_complete_trees(tmp_path, kill_after_exchange):
    import os
    import sys

    publisher = Path(__file__).resolve().parents[1] / "features/celina/atomic_app_publish.py"
    app = tmp_path / "app"
    stage = tmp_path / ".app-publication.fixture"
    app.mkdir()
    stage.mkdir()
    (app / "marker").write_text("old")
    (stage / "marker").write_text("new")
    script = """
import importlib.util, os, time
from pathlib import Path
spec=importlib.util.spec_from_file_location('publisher',os.environ['PUBLISHER'])
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
original=m._renameat2
def paused(fd, old, new, flags):
    if os.environ['AFTER']=='1': original(fd, old, new, flags)
    print('ready',flush=True)
    time.sleep(30)
    if os.environ['AFTER']=='0': original(fd, old, new, flags)
m._renameat2=paused
m.publish(Path(os.environ['STAGE']),Path(os.environ['APP']))
"""
    env = dict(os.environ, PUBLISHER=str(publisher), STAGE=str(stage), APP=str(app),
               AFTER="1" if kill_after_exchange else "0")
    child = subprocess.Popen([sys.executable, "-c", script], env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline().strip() == "ready"
        child.kill()
        child.wait(timeout=5)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
    assert (app / "marker").read_text() == ("new" if kill_after_exchange else "old")
    assert (stage / "marker").read_text() == ("old" if kill_after_exchange else "new")


def _publisher_module():
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "features/celina/atomic_app_publish.py"
    spec = importlib.util.spec_from_file_location("app_publisher", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_unsupported_atomic_exchange_fails_without_nonatomic_fallback(tmp_path, monkeypatch):
    import errno

    module = _publisher_module()
    app, stage = tmp_path / "app", tmp_path / ".app-publication.fixture"
    app.mkdir()
    stage.mkdir()
    (app / "marker").write_text("old")
    (stage / "marker").write_text("new")

    def unsupported(*_args):
        raise OSError(errno.EOPNOTSUPP, "not supported")

    monkeypatch.setattr(module, "_renameat2", unsupported)
    with pytest.raises(OSError):
        module.publish(stage, app)
    assert (app / "marker").read_text() == "old"
    assert (stage / "marker").read_text() == "new"


def test_unexpected_new_destination_is_never_replaced(tmp_path, monkeypatch):
    module = _publisher_module()
    app, stage = tmp_path / "app", tmp_path / ".app-publication.fixture"
    stage.mkdir()
    (stage / "marker").write_text("new")
    real = module._renameat2

    def another_process_created_destination(fd, old, new, flags):
        app.mkdir()
        (app / "marker").write_text("other")
        real(fd, old, new, flags)

    monkeypatch.setattr(module, "_renameat2", another_process_created_destination)
    with pytest.raises(FileExistsError):
        module.publish(stage, app)
    assert (app / "marker").read_text() == "other"
    assert (stage / "marker").read_text() == "new"


def test_reader_sees_old_or_new_complete_marker_during_exchanges(tmp_path):
    import threading

    module = _publisher_module()
    app, stage = tmp_path / "app", tmp_path / ".app-publication.fixture"
    app.mkdir()
    stage.mkdir()
    (app / "marker").write_text("old")
    (stage / "marker").write_text("new")
    stop = threading.Event()
    started = threading.Event()
    observations = []

    def reader():
        started.set()
        while not stop.is_set():
            try:
                observations.append((app / "marker").read_text())
            except OSError as exc:
                observations.append(type(exc).__name__)

    thread = threading.Thread(target=reader)
    thread.start()
    try:
        assert started.wait(timeout=2)
        for _ in range(30):
            module.publish(stage, app)
    finally:
        stop.set()
        thread.join(timeout=5)
    assert not thread.is_alive()
    assert observations and set(observations) <= {"old", "new"}


def test_directory_fsync_failure_reports_uncertain_and_keeps_both_trees(tmp_path, monkeypatch):
    module = _publisher_module()
    app, stage = tmp_path / "app", tmp_path / ".app-publication.fixture"
    app.mkdir()
    stage.mkdir()
    (app / "marker").write_text("old")
    (stage / "marker").write_text("new")

    def fsync_failure(_fd):
        raise OSError("injected directory fsync failure")

    monkeypatch.setattr(module.os, "fsync", fsync_failure)
    with pytest.raises(RuntimeError, match="changed.*sync failed"):
        module.publish(stage, app)
    assert (app / "marker").read_text() == "new"
    assert (stage / "marker").read_text() == "old"
