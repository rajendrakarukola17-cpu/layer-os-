"""BD-1 pre-import admission enrollment via config.py (env-gated, default off).

These tests spawn fresh interpreters because enrollment is an import-time
hook: only a new process observes the env gate, the fail-closed import
abort, and the atexit token release. Linux/POSIX only (flock-based gate);
config.py itself already requires fcntl.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="admission gate is POSIX/flock based"
)

CELINA = Path(__file__).resolve().parents[1] / "features" / "celina"
BOOT_ID_PATH = Path("/proc/sys/kernel/random/boot_id")
IMPORT_SCRIPT = """
from celina_pkg import config

enr = getattr(config, "_ADMISSION_ENROLLMENT", None)
print("ENROLLED:" + str(enr is not None))
if enr is not None:
    print("PARTICIPANT:" + enr.participant_id)
    import os as _os

    print("PID:" + str(_os.getpid()))
    print("STATES:" + ",".join(sorted(enr.refresh_states().values())))
print("DBEXISTS:" + str(config.DB_PATH.exists()))
"""
LIVE_SCRIPT = """
import sys

from celina_pkg import config  # noqa: F401

print("READY", flush=True)
sys.stdin.readline()
print("DONE", flush=True)
"""
GATE_FILES = ("record.json", "participants.json", "active.json", ".admission.lock")


def _boot_id() -> str:
    return BOOT_ID_PATH.read_text(encoding="utf-8").strip()


def _home_env(tmp_path: Path, **extra: str) -> tuple[Path, dict[str, str]]:
    home = tmp_path / "home"
    runtime = tmp_path / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update(
        {
            "HOME": str(home),
            "TARGET_HOME": str(home),
            "XDG_RUNTIME_DIR": str(runtime),
            "DRY_RUN": "0",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(CELINA),
        }
    )
    env.pop("SUDO_USER", None)
    env.pop("CELINA_ADMISSION_ENROLL", None)
    env.update(extra)
    root = home / ".local" / "share" / "celina"
    return root, env


def _run_import(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", IMPORT_SCRIPT],
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )


def _kv(stdout: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in stdout.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            out[key] = value
    return out


def _participants(root: Path) -> list[str]:
    data = json.loads((root / "participants.json").read_text(encoding="utf-8"))
    return list(data["participants"])


def _active_tokens(root: Path) -> dict:
    data = json.loads((root / "active.json").read_text(encoding="utf-8"))
    return dict(data["tokens"])


@pytest.mark.parametrize("value", ["0", "true", "yes", ""])
def test_enrollment_only_enabled_by_exact_one(tmp_path, value):
    root, env = _home_env(tmp_path, CELINA_ADMISSION_ENROLL=value)
    result = _run_import(env)
    assert result.returncode == 0, result.stderr
    assert _kv(result.stdout)["ENROLLED"] == "False"
    for name in GATE_FILES:
        assert not (root / name).exists(), f"disabled import created gate file {name}"


def test_enrollment_unset_by_default_creates_no_gate_files(tmp_path):
    root, env = _home_env(tmp_path)
    result = _run_import(env)
    assert result.returncode == 0, result.stderr
    assert _kv(result.stdout)["ENROLLED"] == "False"
    for name in GATE_FILES:
        assert not (root / name).exists()


def test_enrollment_enabled_registers_admits_and_releases_at_exit(tmp_path):
    root, env = _home_env(tmp_path, CELINA_ADMISSION_ENROLL="1")
    result = _run_import(env)
    assert result.returncode == 0, result.stderr
    out = _kv(result.stdout)
    assert out["ENROLLED"] == "True"
    assert out["PARTICIPANT"] in _participants(root)
    assert out["PARTICIPANT"].startswith(out["PID"] + ":")
    assert out["STATES"] == "open"
    # The short-lived importer exited cleanly: atexit released its token,
    # while the participant registration remains as the audit trail.
    assert _active_tokens(root) == {}


def test_unsetting_env_is_verified_rollback_for_new_processes(tmp_path):
    root, env_on = _home_env(tmp_path, CELINA_ADMISSION_ENROLL="1")
    first = _run_import(env_on)
    assert first.returncode == 0, first.stderr
    assert len(_participants(root)) == 1

    _, env_off = _home_env(tmp_path)  # same HOME; CELINA_ADMISSION_ENROLL removed
    second = _run_import(env_off)
    assert second.returncode == 0, second.stderr
    assert _kv(second.stdout)["ENROLLED"] == "False"
    # Rollback verified: no new participant, no new token, import succeeds
    # against the gate files the enabled run left behind.
    assert len(_participants(root)) == 1
    assert _active_tokens(root) == {}

    third = _run_import(env_on)
    assert third.returncode == 0, third.stderr
    assert _kv(third.stdout)["ENROLLED"] == "True"
    assert len(_participants(root)) == 2


def test_dry_run_skips_enrollment_even_when_enabled(tmp_path):
    root, env = _home_env(tmp_path, CELINA_ADMISSION_ENROLL="1", DRY_RUN="1")
    result = _run_import(env)
    assert result.returncode == 0, result.stderr
    assert _kv(result.stdout)["ENROLLED"] == "False"
    for name in GATE_FILES:
        assert not (root / name).exists()


def test_corrupt_gate_root_fails_closed_before_db_creation(tmp_path):
    root, env = _home_env(tmp_path, CELINA_ADMISSION_ENROLL="1")
    root.mkdir(parents=True)
    (root / "record.json").write_text("not-json\n", encoding="utf-8")
    result = _run_import(env)
    assert result.returncode != 0
    assert "AdmissionEnrollmentError" in result.stderr
    assert not (root / "memory.db").exists()


def test_closing_gate_refuses_new_admission_and_fails_closed(tmp_path):
    from celina_pkg.admission_gate_xproc import SharedAdmissionGate

    root, env = _home_env(tmp_path, CELINA_ADMISSION_ENROLL="1")
    gate = SharedAdmissionGate(root, boot_id=_boot_id())
    gate.claim_controller("enrollment-test-controller")
    gate.begin_close("enrollment-test-controller")

    result = _run_import(env)
    assert result.returncode != 0
    assert "AdmissionEnrollmentError" in result.stderr
    assert not (root / "memory.db").exists()


def test_active_enrollment_blocks_exclusion_until_process_exits(tmp_path):
    from celina_pkg import writer_gate
    from celina_pkg.admission_gate_xproc import SharedAdmissionGate

    root, env = _home_env(tmp_path, CELINA_ADMISSION_ENROLL="1")
    proc = subprocess.Popen(
        [sys.executable, "-c", LIVE_SCRIPT],
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        ready = proc.stdout.readline().strip()
        assert ready == "READY", "enrolled subprocess did not start"

        gate = SharedAdmissionGate(root, boot_id=_boot_id())
        gate.claim_controller("enrollment-test-controller")
        gate.begin_close("enrollment-test-controller")
        # The live enrolled participant has not drained: exclusion denied,
        # and the shared writer lease conflicts are reported by writer_gate.
        assert gate.acquire_exclusion("enrollment-test-controller") is False

        assert proc.stdin is not None and proc.stdout is not None
        proc.stdin.write("go\n")
        proc.stdin.flush()
        proc.wait(timeout=15)
        assert "DONE" in proc.stdout.read()

        assert gate.acquire_exclusion("enrollment-test-controller") is True
        # State alone is not the enforcement layer: only the maintenance
        # exclusion context holds the real writer flock exclusively.
        with gate.maintenance_exclusion("enrollment-test-controller"):
            with pytest.raises(writer_gate.WriterGateBusy):
                with writer_gate.writer_lease(root):
                    pass
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=15)


def test_enroll_from_config_covers_each_effective_root_and_releases(tmp_path):
    from celina_pkg.admission_enrollment import enroll_from_config

    root_a = tmp_path / "root-a"
    root_b = tmp_path / "root-b"
    fake_config = types.SimpleNamespace(
        SHARED_STORAGE_DIR=root_a,
        DB_PATH=root_a / "memory.db",
        CACHE_DB_PATH=root_b / "cache.db",
    )
    enrollment = enroll_from_config(fake_config)
    try:
        assert set(enrollment.roots) == {root_a, root_b}
        assert enrollment.participant_id in _participants(root_a)
        assert enrollment.participant_id in _participants(root_b)
        assert len(_active_tokens(root_a)) == 1
        assert len(_active_tokens(root_b)) == 1
        assert set(enrollment.refresh_states().values()) == {"open"}
    finally:
        enrollment.release()
    assert _active_tokens(root_a) == {}
    assert _active_tokens(root_b) == {}
    enrollment.release()  # idempotent best-effort release
