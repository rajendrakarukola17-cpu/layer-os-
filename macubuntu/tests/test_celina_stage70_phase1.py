"""Stage 70 sequencing tests: disposable files and stubbed dependencies only."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import pytest

STAGE = Path(__file__).resolve().parents[1] / "stages/70-feature-celina.sh"


@pytest.fixture
def stage_fixture(tmp_path: Path):
    root, home = tmp_path / "repo", tmp_path / "home"
    (root / "stages").mkdir(parents=True)
    (root / "core").mkdir()
    (root / "features/celina").mkdir(parents=True)
    home.mkdir()
    shutil.copy2(STAGE, root / "stages/70-feature-celina.sh")
    (root / "core/common.sh").write_text(
        """#!/bin/bash
init_defaults() { ENABLE_CELINA=true; CELINA_NAME=Celina; CELINA_NICKNAME=Celly; DRY_RUN="${DRY_RUN:-0}"; ENABLE_VOICE_PIPELINE_UPGRADE=true; OLLAMA_MODEL="${OLLAMA_MODEL:-auto}"; }
is_true() { [[ "$1" == true ]]; }
section() { :; }
step() { :; }
init_runtime_state() { :; }
detect_ram_total_mb() { echo 8192; }
load_hardware_profile() { :; }
write_user_file() { mkdir -p "$(dirname "$1")"; cat > "$1"; }
run_as_user() { return 0; }
record_warn() { echo "WARN: $*" >&2; }
ensure_private_dir() { mkdir -p "$1"; }
"""
    )
    (root / "features/celina/install.sh").write_text(
        """#!/bin/bash
if [ "${1:-}" = --check-upgrade ]; then echo preflight >> "$CALL_LOG"; exit 0; fi
if [ "${1:-}" = --dry-run ]; then echo installer-dry-run >> "$CALL_LOG"; exit 0; fi
echo installer >> "$CALL_LOG"
[ "${INSTALL_FAIL:-0}" = 1 ] && exit 22
mkdir -p "$HOME/.local/share/celina/venv/bin"
printf 'fixture\\n' > "$HOME/.local/share/celina/venv/pyvenv.cfg"
cat > "$HOME/.local/share/celina/venv/bin/python" <<'STUB'
#!/bin/sh
if [ "$1" = -I ] && [ "$2" = -c ]; then exit "${TEST_PREFIX_RESULT:-0}"; fi
if [ "$1" = -m ] && [ "$2" = pip ]; then
  echo voice >> "$CALL_LOG"
  if [ -n "${TEST_OBSERVED:-}" ]; then
    printf '%s|%s|%s|%s\\n' "${PIP_TARGET:-}" "${PIP_PREFIX:-}" "${PYTHONHOME:-}" "${PIP_CONFIG_FILE:-}" > "$TEST_OBSERVED"
  fi
  if [ -n "${TEST_VOICE_WAIT:-}" ]; then
    touch "$STARTED"
    while [ ! -f "$RELEASE" ]; do /bin/sleep 0.02; done
  fi
  exit "${VOICE_FAIL:-0}"
fi
exit 1
STUB
/bin/chmod 755 "$HOME/.local/share/celina/venv/bin/python"
"""
    )
    fake = tmp_path / "fake-bin"
    fake.mkdir()
    (fake / "ollama").write_text(
        '#!/bin/sh\necho "ollama $*" >> "$CALL_LOG"\n'
        '[ "$1" = pull ] && exit "${PULL_FAIL:-0}"\n'
        '[ "$1" = show ] && echo "digest: test-digest"\nexit 0\n'
    )
    (fake / "chattr").write_text("#!/bin/sh\nexit 0\n")
    (fake / "jq").write_text('#!/bin/sh\ncase "$2" in *tier*) echo balanced;; *) echo 0;; esac\n')
    for path in fake.iterdir():
        path.chmod(0o755)
    env = {
        "HOME": str(home),
        "PATH": f"{fake}:/usr/bin:/bin",
        "REPO_DIR": str(root),
        "CALL_LOG": str(tmp_path / "calls.log"),
        "XDG_RUNTIME_DIR": str(tmp_path / "not-present"),
    }
    return root, home, env


def run_stage(stage_fixture):
    root, home, env = stage_fixture
    result = subprocess.run(
        ["/bin/bash", str(root / "stages/70-feature-celina.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
    )
    log = Path(env["CALL_LOG"])
    if not log.exists():
        raise AssertionError(
            f"no calls recorded.\nstdout={result.stdout}\nstderr={result.stderr}"
        )
    return result, log.read_text().splitlines()


def test_installer_precedes_voice_and_single_model_pull(stage_fixture):
    result, calls = run_stage(stage_fixture)
    assert result.returncode == 0, result.stdout + result.stderr
    assert calls.index("installer") < calls.index("voice")
    pulls = [c for c in calls if c.startswith("ollama pull ")]
    assert pulls == ["ollama pull qwen3:4b"]
    assert calls.index("installer") < calls.index(pulls[0])


def test_install_failure_stops_before_voice_and_model_download(stage_fixture):
    stage_fixture[2]["INSTALL_FAIL"] = "1"
    result, calls = run_stage(stage_fixture)
    assert result.returncode != 0
    assert "installer" in calls
    assert "voice" not in calls
    assert not any(c.startswith("ollama ") for c in calls)


def test_failed_optional_voice_setup_does_not_claim_configured(stage_fixture):
    stage_fixture[2]["VOICE_FAIL"] = "1"
    result, calls = run_stage(stage_fixture)
    assert result.returncode == 0
    assert "voice" in calls
    assert "Voice pipeline configured" not in result.stdout
    assert "voice" in result.stderr.lower()


def test_failed_model_pull_not_recorded_as_success(stage_fixture):
    stage_fixture[2]["PULL_FAIL"] = "1"
    result, calls = run_stage(stage_fixture)
    assert result.returncode == 0
    assert len([c for c in calls if c.startswith("ollama pull ")]) == 1
    assert not any(c.startswith("ollama show ") for c in calls)
    assert not (stage_fixture[1] / ".config/celina/model-digests.sha256").exists()
    assert "WARN" in result.stderr


def test_explicit_model_override_is_pulled_only_once(stage_fixture):
    stage_fixture[2]["OLLAMA_MODEL"] = "gemma4:26b"
    result, calls = run_stage(stage_fixture)
    assert result.returncode == 0, result.stdout + result.stderr
    assert [c for c in calls if c.startswith("ollama pull ")] == ["ollama pull gemma4:26b"]


def test_dry_run_does_not_invoke_voice_pip_or_model_pull(stage_fixture):
    stage_fixture[2]["DRY_RUN"] = "1"
    result, calls = run_stage(stage_fixture)
    assert result.returncode == 0, result.stdout + result.stderr
    assert calls == ["preflight", "installer-dry-run"]
    assert not list(stage_fixture[1].iterdir())
    assert "[dry-run] ollama pull" in result.stdout


def test_voice_pip_is_skipped_if_install_lock_is_held(stage_fixture):
    import fcntl

    _, home, _ = stage_fixture
    lock = home / ".local/share/celina/.install.lock"
    lock.parent.mkdir(parents=True)
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result, calls = run_stage(stage_fixture)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "installer" in calls
    assert "voice" not in calls
    assert "lock" in (result.stdout + result.stderr).lower()
    assert "WARN" in result.stderr


def test_stage_holds_install_lock_during_voice_pip(stage_fixture, tmp_path):
    import fcntl
    import time

    root, home, env = stage_fixture
    started, release = tmp_path / "started", tmp_path / "release"
    env.update(STARTED=str(started), RELEASE=str(release), TEST_VOICE_WAIT="1")
    process = subprocess.Popen(
        ["/bin/bash", str(root / "stages/70-feature-celina.sh")],
        env=env,
        cwd=home,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 8
        while not started.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert started.exists(), "stage did not reach voice installation"
        lock = home / ".local/share/celina/.install.lock"
        assert lock.is_file()
        with lock.open("a") as held:
            with pytest.raises(BlockingIOError):
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)

        # Exercise the actual standalone installer against the stage-held lock.
        other = tmp_path / "other-repo"
        source = other / "features/celina"
        units = other / "system/systemd"
        source.mkdir(parents=True)
        units.mkdir(parents=True)
        real_installer = Path(__file__).resolve().parents[1] / "features/celina/install.sh"
        shutil.copy2(real_installer, source / "install.sh")
        (source / "requirements.lock").write_text("# fixture only\n")
        for unit in ("celina", "celina-eventd", "celina-daemon", "celina-voice"):
            (units / f"{unit}.service").write_text("[Service]\nExecStart=%h/fixture\n")
        unexpected = tmp_path / "unexpected-venv"
        fake_python = Path(env["PATH"].split(":")[0]) / "python3"
        fake_python.write_text('#!/bin/sh\ntouch "$UNEXPECTED_VENV"\nexit 1\n')
        fake_python.chmod(0o755)
        other_env = dict(env, UNEXPECTED_VENV=str(unexpected))
        competing = subprocess.run(
            ["/bin/bash", str(source / "install.sh")],
            env=other_env,
            cwd=home,
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert competing.returncode != 0
        assert "Installer lock is busy or unavailable" in competing.stderr
        assert not unexpected.exists()
    finally:
        release.touch()
        process.wait(timeout=10)
    assert process.returncode == 0


def test_voice_pip_rejects_symlink_lock_path(stage_fixture, tmp_path):
    _, home, _ = stage_fixture
    target = tmp_path / "protected"
    target.write_text("leave unchanged\n")
    lock = home / ".local/share/celina/.install.lock"
    lock.parent.mkdir(parents=True)
    lock.symlink_to(target)
    result, calls = run_stage(stage_fixture)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "voice" not in calls
    assert "lock" in (result.stdout + result.stderr).lower()
    assert target.read_text() == "leave unchanged\n"


def test_voice_pip_flock_error_warns_without_running_pip(stage_fixture):
    _, _, env = stage_fixture
    fake = Path(env["PATH"].split(":")[0]) / "flock"
    fake.write_text("#!/bin/sh\nexit 1\n")
    fake.chmod(0o755)
    result, calls = run_stage(stage_fixture)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "voice" not in calls
    assert "lock" in (result.stdout + result.stderr).lower()
    assert "WARN" in result.stderr


def test_voice_lock_released_after_failed_pip(stage_fixture):
    import fcntl

    _, home, env = stage_fixture
    env["VOICE_FAIL"] = "1"
    result, calls = run_stage(stage_fixture)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "voice" in calls and "WARN" in result.stderr
    lock = home / ".local/share/celina/.install.lock"
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_real_dependency_preflight_stops_stage_before_provisioning(stage_fixture):
    root, home, env = stage_fixture
    installer = Path(__file__).resolve().parents[1] / "features/celina/install.sh"
    shutil.copy2(installer, root / "features/celina/install.sh")
    result = subprocess.run(["/bin/bash", str(root / "stages/70-feature-celina.sh")],
                            env=env, cwd=home, capture_output=True, text=True, timeout=30)
    assert result.returncode != 0
    assert "requirements" in result.stderr.lower()
    assert not list(home.iterdir())
    assert not Path(env["CALL_LOG"]).exists()


def test_voice_subprocess_holds_lock_during_interpreter_pip(stage_fixture, tmp_path):
    import fcntl
    import time

    root, home, env = stage_fixture
    started, release = tmp_path / "started", tmp_path / "release"
    env.update(STARTED=str(started), RELEASE=str(release), TEST_VOICE_WAIT="1")
    process = subprocess.Popen(["/bin/bash", str(root / "stages/70-feature-celina.sh")],
                               env=env, cwd=home, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 8
        while not started.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert started.exists()
        with (home / ".local/share/celina/.install.lock").open("a") as lock:
            with pytest.raises(BlockingIOError):
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        release.touch()
        process.wait(timeout=10)
    assert process.returncode == 0
