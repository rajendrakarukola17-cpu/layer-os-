"""Stage 32 (low-latency kernel + sched_ext) fixture proof — bash required.

Runs the real stage script with every mutating/network command stubbed
(apt/sudo/curl/gpg/install/groupadd/…). Proofs:
  * default posture (kernel off, sched_ext on but sysfs missing) skips
    the kernel and warns-only on sched_ext — no dangerous command fires;
  * opted-in dry-run (xanmod) echoes the keyring download, apt source
    write, kernel install and scx_loader config writes — zero stubs fire;
  * liquorix has NO pinned key SHA-256: real runs fail closed (exit 1,
    FAILED_FILE entry) before any download; dry-run warns and is blocked;
  * unknown kernel choice fails (exit 1) even under dry-run.
Secure Boot detection is pinned to an empty efivars fixture dir so the
host mokutil answer can never leak in. No kernel is ever installed here.
"""
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent  # macubuntu/
STAGE = "32-low-latency-kernel.sh"
STUBS = ["apt-get", "apt", "apt-cache", "dpkg", "flatpak", "sudo", "systemctl",
         "install", "cp", "mv", "chmod", "mkdir", "rm", "touch",
         "curl", "gpg", "sha256sum", "groupadd", "usermod",
         "update-grub", "snap", "sed", "add-apt-repository"]
DANGEROUS = ("apt-get", "apt ", "dpkg", "flatpak", "sudo", "systemctl",
             "install", "curl", "gpg", "groupadd", "usermod",
             "update-grub", "snap", "add-apt-repository")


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
    workdir = tmp_path / "workdir"
    workdir.mkdir()
    efivars = tmp_path / "efivars"
    efivars.mkdir()  # empty fixture: Secure Boot deterministically absent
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
        "WORKDIR": str(workdir),
        "MANUAL_FILE": str(workdir / "manual.list"),
        "FAILED_FILE": str(workdir / "failed.list"),
        "WARN_FILE": str(workdir / "warn.list"),
        "MACUBUNTU_EFIVARS_DIR": str(efivars),
        "PATH": f"{fake_bin}:/usr/bin:/bin",
        "STUB_LOG": str(stub_log),
    }
    return home, workdir, stub_log, env


def _run(env) -> subprocess.CompletedProcess:
    return subprocess.run(
        [shutil.which("bash"), str(REPO_ROOT / "stages" / STAGE)],
        cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, timeout=120,
    )


def _stub_lines(stub_log) -> list[str]:
    if not stub_log.exists():
        return []
    return [ln for ln in stub_log.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _assert_no_dangerous(stub_log):
    """Non-dry runs legitimately touch/chmod the /tmp workdir record
    files via init_runtime_state — only mutation/network commands are
    forbidden in those modes. Dry runs must fire nothing at all."""
    for line in _stub_lines(stub_log):
        assert not line.startswith(DANGEROUS), f"dangerous stub fired: {line}"


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage32_default_posture_skips_kernel_and_sched_ext(stage_env):
    home, workdir, stub_log, env = stage_env
    env.pop("DRY_RUN", None)  # kernel and sched_ext both default false (Ubuntu-native scheduler)
    before = _snapshot_tree(home)
    result = _run(env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Low-latency kernel skipped (ENABLE_LOW_LATENCY_KERNEL=false)" in result.stdout
    assert "sched_ext skipped (ENABLE_SCHED_EXT=false)" in result.stdout
    _assert_no_dangerous(stub_log)
    assert _snapshot_tree(home) == before


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage32_xanmod_dry_run_echoes_everything_fires_nothing(stage_env, tmp_path):
    home, workdir, stub_log, env = stage_env
    fake_sysfs = tmp_path / "fake-sysfs"
    fake_sysfs.mkdir()
    env["DRY_RUN"] = "1"
    env["ENABLE_LOW_LATENCY_KERNEL"] = "true"  # choice defaults to xanmod
    env["ENABLE_SCHED_EXT"] = "true"  # off by default; opt in to exercise scx writes
    env["MACUBUNTU_SCHED_EXT_SYSFS"] = str(fake_sysfs)
    before = _snapshot_tree(home)
    result = _run(env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] would download xanmod-archive-keyring from https://dl.xanmod.org/archive.key" in result.stdout
    assert "[dry-run] would write /etc/apt/sources.list.d/xanmod-release.list" in result.stdout
    assert "[dry-run] would apt update && apt install -y linux-xanmod-x64v3" in result.stdout
    assert "[dry-run] would write /etc/scx_loader/config.toml (sched=" in result.stdout
    assert "[dry-run] would write /etc/dbus-1/system.d/org.scx.Loader.conf (celina group only)" in result.stdout
    # Group/polkit/scxctl writes sit inside the non-dry else block, so a
    # dry run correctly never echoes them (dead inner DRY_RUN checks).
    assert "99-scx-loader.rules" not in result.stdout
    assert not _stub_lines(stub_log)
    assert _snapshot_tree(home) == before


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
@pytest.mark.skipif(not Path("/etc/os-release").exists(), reason="liquorix case sources /etc/os-release")
def test_stage32_liquorix_unpinned_key_fails_closed_without_dry_run(stage_env):
    home, workdir, stub_log, env = stage_env
    env["ENABLE_LOW_LATENCY_KERNEL"] = "true"
    env["LOW_LATENCY_KERNEL_CHOICE"] = "liquorix"  # KEY_SHA256 intentionally unpinned
    env["ENABLE_SCHED_EXT"] = "false"
    env.pop("DRY_RUN", None)
    before = _snapshot_tree(home)
    result = _run(env)
    assert result.returncode == 1, result.stdout + result.stderr
    failed = (workdir / "failed.list").read_text(encoding="utf-8")
    assert "No pinned SHA-256 for liquorix-archive-keyring; refusing installation" in failed
    _assert_no_dangerous(stub_log)
    assert _snapshot_tree(home) == before


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
@pytest.mark.skipif(not Path("/etc/os-release").exists(), reason="liquorix case sources /etc/os-release")
def test_stage32_liquorix_dry_run_warns_blocked(stage_env):
    home, workdir, stub_log, env = stage_env
    env["DRY_RUN"] = "1"
    env["ENABLE_LOW_LATENCY_KERNEL"] = "true"
    env["LOW_LATENCY_KERNEL_CHOICE"] = "liquorix"
    env["ENABLE_SCHED_EXT"] = "false"
    before = _snapshot_tree(home)
    result = _run(env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run][warn] No pinned SHA-256 for liquorix-archive-keyring; a real installation is blocked" in result.stdout
    assert "[dry-run] would apt update && apt install -y linux-image-liquorix-amd64" in result.stdout
    assert "sched_ext skipped (ENABLE_SCHED_EXT=false)" in result.stdout
    assert not _stub_lines(stub_log)
    assert _snapshot_tree(home) == before


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage32_unknown_kernel_choice_fails(stage_env):
    home, workdir, stub_log, env = stage_env
    env["DRY_RUN"] = "1"
    env["ENABLE_LOW_LATENCY_KERNEL"] = "true"
    env["LOW_LATENCY_KERNEL_CHOICE"] = "bogus"
    env["ENABLE_SCHED_EXT"] = "false"
    before = _snapshot_tree(home)
    result = _run(env)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "Unknown LOW_LATENCY_KERNEL_CHOICE=bogus" in result.stdout
    assert not _stub_lines(stub_log)
    assert _snapshot_tree(home) == before
