"""Disposable experiments only: not an admission barrier or production bootstrap.

Each subprocess acquires the existing incomplete writer gate before importing
config. It cannot stop old/direct/nonparticipating writers, handle all process
lifetimes, or prove quiescence. Never use this test script as an operational tool.
"""
from __future__ import annotations

import os
from pathlib import Path
import selectors
import stat
import subprocess
import sys

import pytest

from celina_pkg import writer_gate


SOURCE = str(Path(__file__).resolve().parents[1] / "features" / "celina")
PREIMPORT_SCRIPT = r"""
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from celina_pkg import writer_gate
assert 'celina_pkg.config' not in sys.modules
try:
    with writer_gate.writer_lease(Path(os.environ['TEST_GATE_ROOT'])):
        from celina_pkg import config
        print('imported:' + str(config.BASE_DIR), flush=True)
        sys.stdin.readline()
except (writer_gate.WriterGateBusy, ValueError, OSError) as exc:
    print('refused:' + type(exc).__name__, flush=True)
    sys.exit(23)
"""


def make_home(path):
    root = path / ".local/share/celina"
    cfg = path / ".config/celina"
    runtime = path / "runtime"
    root.mkdir(parents=True)
    cfg.mkdir(parents=True)
    runtime.mkdir()
    target = cfg / "env"
    target.write_text("# temporary fixture\n", encoding="utf-8")
    target.chmod(0o644)
    return root, target, runtime


def env_for(home, target_home, root, runtime):
    # Do not pass inherited user paths or Python configuration to the child.
    return {
        "HOME": str(home), "TARGET_HOME": str(target_home),
        "XDG_RUNTIME_DIR": str(runtime), "TEST_GATE_ROOT": str(root),
        "DRY_RUN": "0", "LANG": "C.UTF-8", "PATH": os.defpath,
    }


def run_script(script, env, input_text="\n"):
    return subprocess.run(
        [sys.executable, "-I", "-S", "-B", "-c", script, SOURCE],
        env=env, input=input_text, capture_output=True, text=True, timeout=15,
    )


def ready_line(proc):
    assert proc.stdout is not None
    with selectors.DefaultSelector() as selector:
        selector.register(proc.stdout, selectors.EVENT_READ)
        assert selector.select(timeout=15), "fixture subprocess did not report readiness"
    return proc.stdout.readline().strip()


def test_preimport_lease_refuses_before_fixture_config_chmod(tmp_path):
    home = tmp_path / "home"
    root, cfg, runtime = make_home(home)
    with writer_gate.maintenance_lease(root):
        result = run_script(PREIMPORT_SCRIPT, env_for(home, home, root, runtime))
    assert result.returncode == 23, result.stderr
    assert result.stdout.strip() == "refused:WriterGateBusy"
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o644
    assert cfg.read_text(encoding="utf-8") == "# temporary fixture\n"


def test_preimport_lease_remains_held_during_config_import(tmp_path):
    home = tmp_path / "home"
    root, cfg, runtime = make_home(home)
    env = env_for(home, home, root, runtime)
    proc = subprocess.Popen(
        [sys.executable, "-I", "-S", "-B", "-c", PREIMPORT_SCRIPT, SOURCE],
        env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        assert ready_line(proc) == "imported:" + str(root)
        assert stat.S_IMODE(cfg.stat().st_mode) == 0o600
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.maintenance_lease(root):
                pass
        _, err = proc.communicate(input="\n", timeout=15)
        assert proc.returncode == 0, err
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate(timeout=15)
    with writer_gate.maintenance_lease(root):
        pass


def test_wrong_root_does_not_protect_target_home_config(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    wrong_root, _, _ = make_home(first)
    actual_root, actual_cfg, runtime = make_home(second)
    env = env_for(first, second, wrong_root, runtime)
    with writer_gate.maintenance_lease(actual_root):
        result = run_script(PREIMPORT_SCRIPT, env)
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == "imported:" + str(actual_root)
        assert stat.S_IMODE(actual_cfg.stat().st_mode) == 0o600
    # The example intentionally demonstrates bypass, not protection.


def test_missing_gate_root_refuses_without_initializing_home(tmp_path):
    home = tmp_path / "home"
    cfgdir = home / ".config/celina"
    cfgdir.mkdir(parents=True)
    cfg = cfgdir / "env"
    cfg.write_text("# temporary fixture\n", encoding="utf-8")
    cfg.chmod(0o644)
    runtime = home / "runtime"
    runtime.mkdir()
    missing = home / ".local/share/celina"
    result = run_script(PREIMPORT_SCRIPT, env_for(home, home, missing, runtime))
    assert result.returncode == 23, result.stderr
    assert result.stdout.strip() == "refused:ValueError"
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o644
    assert not (home / ".local").exists()


def test_preimport_lease_is_lost_across_exec_without_explicit_transfer(tmp_path):
    home = tmp_path / "home"
    root, _, runtime = make_home(home)
    script = r"""
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from celina_pkg import writer_gate
next_program = "import sys; print('after-exec', flush=True); sys.stdin.readline()"
with writer_gate.writer_lease(Path(os.environ['TEST_GATE_ROOT'])):
    os.execve(sys.executable, [sys.executable, '-I', '-S', '-B', '-c', next_program], os.environ)
"""
    proc = subprocess.Popen(
        [sys.executable, "-I", "-S", "-B", "-c", script, SOURCE],
        env=env_for(home, home, root, runtime), stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        assert ready_line(proc) == "after-exec"
        # An exclusive lease succeeds while the exec'd process is alive: the
        # original writer gate descriptor is close-on-exec, so it is gone.
        with writer_gate.maintenance_lease(root):
            assert proc.poll() is None
        _, err = proc.communicate(input="\n", timeout=15)
        assert proc.returncode == 0, err
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate(timeout=15)


@pytest.mark.parametrize("kind", ["symlink", "fifo", "directory", "hardlink", "unsafe-mode"])
def test_bad_gate_refused_before_config_import(tmp_path, kind):
    home = tmp_path / "home"
    root, cfg, runtime = make_home(home)
    lock = root / ".writers.lock"
    unrelated = tmp_path / "unrelated"
    unrelated.write_text("untouched", encoding="utf-8")
    unrelated.chmod(0o600)
    if kind == "symlink":
        lock.symlink_to(unrelated)
    elif kind == "fifo":
        os.mkfifo(lock)
    elif kind == "directory":
        lock.mkdir()
    elif kind == "hardlink":
        os.link(unrelated, lock)
    else:
        lock.write_text("existing", encoding="utf-8")
        lock.chmod(0o666)
    result = run_script(PREIMPORT_SCRIPT, env_for(home, home, root, runtime))
    assert result.returncode == 23, result.stderr
    assert result.stdout.startswith("refused:")
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o644
    assert unrelated.read_text(encoding="utf-8") == "untouched"
