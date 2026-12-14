"""Stages 00/99 gate & verification fixture proof — bash required.

Stage 00 is a gate script, not a mutation stage: hard gates run BEFORE
init_runtime_state (read-only probes only) and a failed gate aborts
with exit 1 before anything else; MACUBUNTU_SKIP_GATES overrides are
announced on stderr, never silent. Fixtures: a non-logging `uname`
stub (i386) to force the ARCH gate deterministically, all other
host-dependent gates skipped via the stage's own logged override
mechanism, and a fake python3 (3.11) for the PYTHON gate. The pass
case runs the real 7-way parity heredoc (own temp HOME, bytecode off).

Stage 99 is verification-only: command/service/file probes report
statuses; under DRY_RUN it prints state.json would-write and exits 0
with the preview banner even when required checks fail (the failure
banner + exit 1 exist only in non-dry mode, which this suite never
runs). systemctl is a non-logging failing stub (read-only probes);
the .mubundle self-test writes only to its own /tmp sandbox.
"""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent  # macubuntu/
LOG_STUBS = [
    "sudo",
    "apt-get",
    "apt",
    "apt-cache",
    "dpkg",
    "flatpak",
    "systemctl",
    "install",
    "touch",
    "curl",
    "gpg",
    "git",
    "udevadm",
    "add-apt-repository",
]
# mkdir/chmod/cp/mv deliberately unstubbed: Stage 99's .mubundle
# self-test (scripts/pack-update.sh) legitimately uses them inside its
# own /tmp sandbox, and the sandboxed-HOME snapshot catches any
# user-dir effect regardless. Stage 99 itself never calls cp/mv.


def _snapshot_tree(root: Path) -> dict[str, str]:
    snap: dict[str, str] = {}
    if not root.exists():
        return snap
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_dir() and not path.is_symlink():
            snap[rel + "/"] = "dir"
        elif path.is_file():
            snap[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            snap[rel] = "other"
    return snap


@pytest.fixture()
def stage_env(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    stub_log = tmp_path / "stub.log"
    for name in LOG_STUBS:
        stub = fake_bin / name
        stub.write_text(f'#!/bin/sh\necho "{name} $@" >> "$STUB_LOG"\nexit 0\n')
        stub.chmod(0o755)
    # PATH = stub dir first (so the logging stubs win), then the interpreter
    # that is actually running this test, then the system paths.
    #
    # This used to be `{fake_bin}:/usr/bin:/bin`. That dropped the CI
    # interpreter from PATH, so stage 00's parity gate -- which runs `python3`
    # -- resolved to the system /usr/bin/python3 with none of the project's
    # dependencies installed, and aborted with
    # "ModuleNotFoundError: No module named 'defusedxml'". The test then failed
    # for a reason that had nothing to do with the installer, and the failure
    # was invisible: GitHub truncates assertion messages, and the first line
    # was the SecureBoot report line.
    interpreter_dir = str(Path(sys.executable).parent)
    env = {
        **os.environ,
        "HOME": str(home),
        "TARGET_HOME": str(home),
        "PATH": f"{fake_bin}:{interpreter_dir}:/usr/bin:/bin",
        "STUB_LOG": str(stub_log),
    }
    try:
        import pwd

        env["TARGET_USER"] = pwd.getpwuid(os.getuid()).pw_name
    except Exception:
        env.setdefault("TARGET_USER", os.environ.get("USER", ""))
    return home, stub_log, env, fake_bin


def _run(stage: str, env) -> subprocess.CompletedProcess:
    return subprocess.run(
        [shutil.which("bash"), str(REPO_ROOT / "stages" / stage)],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )


def _stub_lines(stub_log) -> list[str]:
    if not stub_log.exists():
        return []
    return [ln for ln in stub_log.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _assert_clean(home, stub_log, before):
    assert not _stub_lines(stub_log), f"stubbed commands fired: {_stub_lines(stub_log)[:5]}"
    assert _snapshot_tree(home) == before


def _fake_old_python(fake_bin):
    stub = fake_bin / "python3"
    stub.write_text(
        "#!/bin/sh\n"
        'case "$*" in\n'
        '*"%d.%d"*) echo 3.11 ;;\n'
        '*"1 if sys.version_info"*) echo 0 ;;\n'
        "esac\n"
        "exit 0\n"
    )
    stub.chmod(0o755)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage00_arch_gate_failure_aborts_before_anything(stage_env):
    home, stub_log, env, fake_bin = stage_env
    uname = fake_bin / "uname"
    uname.write_text(
        '#!/bin/sh\ncase "$*" in\n*-m*) echo i386 ;;\n*) exec /usr/bin/uname "$@" ;;\nesac\n'
    )
    uname.chmod(0o755)
    env["DRY_RUN"] = "1"
    env["MACUBUNTU_SKIP_GATES"] = "ROOT OS RAM DISK FSTYPE"  # ARCH enforced
    before = _snapshot_tree(home)
    result = _run("00-preflight.sh", env)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "unsupported architecture: i386" in result.stderr
    assert "preflight gate(s) failed. Aborting before any change." in result.stderr
    assert "[00] Pre-flight" not in result.stdout
    assert "parity gate" not in result.stdout.lower()
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage00_gates_pass_with_logged_overrides_and_parity(stage_env):
    home, stub_log, env, _bin = stage_env
    env["DRY_RUN"] = "1"
    env["MACUBUNTU_SKIP_GATES"] = "ROOT OS ARCH RAM DISK FSTYPE"
    before = _snapshot_tree(home)
    result = _run("00-preflight.sh", env)
    # Report the TAIL, not the head. The preflight prints ~60 lines of hardware
    # report before it reaches whatever actually fails, and a pytest assertion
    # message is truncated in the GitHub Actions annotation. On a 3.12 runner
    # that truncation made a red run look like "the SecureBoot line is the
    # cause", which it is not -- that line is a report, printed on every run.
    # The tail is where a failing stage explains itself.
    # GitHub keeps only the FIRST LINE of an assertion message in the annotation.
    # Put the diagnosis there: the last stderr line a failing gate emitted is the
    # sentence that says why, while the first line of stdout is just the banner.
    stderr_tail = [ln.strip() for ln in result.stderr.splitlines() if ln.strip()]
    diagnosis = stderr_tail[-1] if stderr_tail else "<no stderr>"
    assert result.returncode == 0, (
        f"preflight exited {result.returncode}: {diagnosis}\n"
        + "\n".join(
            ["--- stdout (tail 40) ---"]
            + result.stdout.splitlines()[-40:]
            + ["--- stderr (tail 40) ---"]
            + result.stderr.splitlines()[-40:]
        )
    )
    assert "All hard preflight gates passed." in result.stdout
    assert "GATE OVERRIDE: 'ARCH' is being skipped" in result.stderr
    assert "Hard 7-way parity gate PASSED" in result.stdout
    assert "[dry-run] would install lib/hw_detect.sh" in result.stdout
    assert (
        "[dry-run] would run: systemd-sysext merge macubuntu" in result.stdout
        or "systemd-sysext not available" in result.stdout
    )
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage00_old_python_fails_without_override(stage_env):
    home, stub_log, env, fake_bin = stage_env
    _fake_old_python(fake_bin)
    env["DRY_RUN"] = "1"
    env["MACUBUNTU_SKIP_GATES"] = "ROOT OS ARCH RAM DISK FSTYPE"  # PYTHON enforced
    before = _snapshot_tree(home)
    result = _run("00-preflight.sh", env)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "Celina requires Python >= 3.12; found 3.11" in result.stderr
    assert "would install lib/hw_detect.sh" not in result.stdout  # aborted pre-probe
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage00_old_python_override_is_logged_and_continues(stage_env):
    home, stub_log, env, fake_bin = stage_env
    _fake_old_python(fake_bin)
    env["DRY_RUN"] = "1"
    env["MACUBUNTU_SKIP_GATES"] = "ROOT OS ARCH RAM DISK FSTYPE PYTHON"
    before = _snapshot_tree(home)
    result = _run("00-preflight.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "GATE OVERRIDE: 'PYTHON' is being skipped" in result.stderr
    assert "[dry-run] would install lib/hw_detect.sh" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage99_dry_run_preview_exit0_despite_missing_components(stage_env):
    home, stub_log, env, fake_bin = stage_env
    # check_service probes systemctl read-only; failing stub = every
    # unit NOT INSTALLED deterministically, without logging a "mutation".
    (fake_bin / "systemctl").write_text("#!/bin/sh\nexit 1\n")
    (fake_bin / "systemctl").chmod(0o755)
    env["DRY_RUN"] = "1"
    env.pop("VERIFY_MODELS", None)
    before = _snapshot_tree(home)
    result = _run("99-verify.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[99] Strict Security, OS & Built-In Feature Verification" in result.stdout
    assert "Supply-Chain Lockfile" in result.stdout and "[HEALTHY]" in result.stdout
    assert "OS Password Fallback" in result.stdout
    assert "[NOT INSTALLED]" in result.stdout  # checks really ran (empty sandbox)
    assert "simulated profiles (3/3)" in result.stdout
    assert "[dry-run] would write /etc/macubuntu/state.json" in result.stdout
    assert "VERIFICATION FAILED" not in result.stdout  # failure banner is non-dry only
    assert "[DRY-RUN PREVIEW COMPLETE]" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage99_verify_models_missing_lock_still_preview_exit0(stage_env):
    home, stub_log, env, fake_bin = stage_env
    (fake_bin / "systemctl").write_text("#!/bin/sh\nexit 1\n")
    (fake_bin / "systemctl").chmod(0o755)
    env["DRY_RUN"] = "1"
    env["VERIFY_MODELS"] = "1"
    before = _snapshot_tree(home)
    result = _run("99-verify.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Ollama Model Digest Lock" in result.stdout  # required check reported...
    assert "[DRY-RUN PREVIEW COMPLETE]" in result.stdout  # ...but dry-run still exits 0
    assert "VERIFICATION FAILED" not in result.stdout
    _assert_clean(home, stub_log, before)
