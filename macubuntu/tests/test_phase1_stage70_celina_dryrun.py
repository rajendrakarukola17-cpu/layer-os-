"""Stage 70 (built-in Celina feature) fixture dry-run proof — bash required.

Stage 70 delegates to the standalone installer: it runs
`features/celina/install.sh --check-upgrade` unconditionally (a
read-only layout/dependency check that exits before staging), then
`install.sh --dry-run` under DRY_RUN. This suite runs the real stage
with mutation commands stubbed (sudo/apt/systemctl/flatpak/pip/
ollama/curl/flock/…) and asserts exit 0, ZERO stub firings and a
byte-identical sandboxed HOME — the snapshot is the primary guard,
since plumbing commands (mkdir/cp/rm) are left real for the
standalone installer's own dry-run temp staging. Covers: defaults,
voice-pipeline opt-in, OLLAMA_MODEL override, and the
ENABLE_CELINA=false top gate (exits before even --check-upgrade,
with no runtime state initialized).
"""
import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent  # macubuntu/
STAGE = "70-feature-celina.sh"
STUBS = ["sudo", "apt-get", "apt", "apt-cache", "dpkg", "flatpak",
         "systemctl", "install", "touch", "curl", "gpg", "git",
         "pip", "pip3", "ollama", "flock", "add-apt-repository"]
DANGEROUS = ("apt-get", "apt ", "dpkg", "flatpak", "sudo", "systemctl",
             "install", "curl", "gpg", "pip", "ollama", "flock",
             "add-apt-repository")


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
    for name in STUBS:
        stub = fake_bin / name
        stub.write_text(f'#!/bin/sh\necho "{name} $@" >> "$STUB_LOG"\nexit 0\n')
        stub.chmod(0o755)
    env = {
        **os.environ,
        "HOME": str(home),
        "TARGET_HOME": str(home),
        "DRY_RUN": "1",
        "PATH": f"{fake_bin}:/usr/bin:/bin",
        "STUB_LOG": str(stub_log),
    }
    try:
        import pwd
        env["TARGET_USER"] = pwd.getpwuid(os.getuid()).pw_name
    except Exception:
        env.setdefault("TARGET_USER", os.environ.get("USER", ""))
    return home, stub_log, env


def _run(env) -> subprocess.CompletedProcess:
    return subprocess.run(
        [shutil.which("bash"), str(REPO_ROOT / "stages" / STAGE)],
        cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, timeout=300,
    )


def _stub_lines(stub_log) -> list[str]:
    if not stub_log.exists():
        return []
    return [ln for ln in stub_log.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _assert_clean(home, stub_log, before):
    assert not _stub_lines(stub_log), f"stubbed commands fired: {_stub_lines(stub_log)[:5]}"
    assert _snapshot_tree(home) == before


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage70_dry_run_defaults(stage_env):
    home, stub_log, env = stage_env
    before = _snapshot_tree(home)
    result = _run(env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] would write ~/.config/systemd/user/celina-ai.slice" in result.stdout
    assert "[dry-run] would create 9 private XDG directories (0700)" in result.stdout
    assert "[celina-install]" in result.stdout  # standalone installer --dry-run really ran
    assert "[dry-run]" in result.stdout
    assert re.search(r"\[dry-run\] ollama pull \S+", result.stdout)
    assert "Voice pipeline upgrade skipped (ENABLE_VOICE_PIPELINE_UPGRADE=false)" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage70_dry_run_voice_opt_in_and_model_override(stage_env):
    home, stub_log, env = stage_env
    env["ENABLE_VOICE_PIPELINE_UPGRADE"] = "true"
    env["OLLAMA_MODEL"] = "custom:1b"
    before = _snapshot_tree(home)
    result = _run(env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] pip install into Celina venv: kokoro-onnx openwakeword parakeet-rs silero-vad onnxruntime" in result.stdout
    assert "[dry-run] check for local Kokoro model files; no model is downloaded here" in result.stdout
    assert "[dry-run] ollama pull custom:1b" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage70_celina_disabled_exits_before_anything(stage_env):
    home, stub_log, env = stage_env
    env["ENABLE_CELINA"] = "false"
    env.pop("DRY_RUN", None)  # gate must protect even without dry-run
    before = _snapshot_tree(home)
    result = _run(env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Skipping built-in Celina feature (ENABLE_CELINA=false)." in result.stdout
    assert "[celina-install]" not in result.stdout  # --check-upgrade never ran
    for line in _stub_lines(stub_log):
        assert not line.startswith(DANGEROUS), f"dangerous stub fired: {line}"
    assert _snapshot_tree(home) == before
