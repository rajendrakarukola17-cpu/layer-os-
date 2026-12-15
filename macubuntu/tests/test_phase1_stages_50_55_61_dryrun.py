"""Stages 50/55/61 fixture dry-run proof — bash required.

Runs the real stage scripts under DRY_RUN=1 with mutation commands
stubbed to log invocations, asserting exit 0, ZERO stub firings and a
byte-identical sandboxed HOME, plus the key dry-run echoes.

Hardware probes that run read-only even in dry-run (battery sysfs,
LUKS/hibernate detection, root fstype, TPM/LUKS advisor shortcuts)
are left real; assertions accept either traced branch where the
outcome is hardware-dependent (e.g. desktop vs battery profile),
while every mutation-bearing branch is pinned exactly. Stage 55's
invariants are asserted positively: TPM/LUKS is advise-only, and
biometric opt-in only echoes the pam_unix.so fallback verification.
"""
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent  # macubuntu/
STUBS = ["apt-get", "apt", "apt-cache", "dpkg", "sudo", "systemctl",
         "install", "cp", "mv", "chmod", "mkdir", "rm", "touch",
         "curl", "gpg", "git", "udevadm", "powerprofilesctl", "cpupower",
         "lspci", "vainfo", "fwupdmgr", "update-grub", "systemd-sysext",
         "apparmor_parser", "fc-cache", "ldconfig", "update-desktop-database",
         "add-apt-repository"]
DANGEROUS = ("apt-get", "apt ", "dpkg", "sudo", "systemctl", "install",
             "curl", "gpg", "udevadm", "update-grub", "apparmor_parser")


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


def _run(stage: str, env) -> subprocess.CompletedProcess:
    return subprocess.run(
        [shutil.which("bash"), str(REPO_ROOT / "stages" / stage)],
        cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, timeout=180,
    )


def _stub_lines(stub_log) -> list[str]:
    if not stub_log.exists():
        return []
    return [ln for ln in stub_log.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _assert_clean(home, stub_log, before):
    assert not _stub_lines(stub_log), f"stubbed commands fired: {_stub_lines(stub_log)[:5]}"
    assert _snapshot_tree(home) == before


def _assert_no_dangerous(stub_log):
    for line in _stub_lines(stub_log):
        assert not line.startswith(DANGEROUS), f"dangerous stub fired: {line}"


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage50_dry_run_defaults_ppd(stage_env):
    home, stub_log, env = stage_env
    # Battery limit / Safe Sleep are off by default (firmware + systemd-native);
    # opt in here so their dry-run branches stay exercised.
    env["ENABLE_BATTERY_CHARGE_LIMIT"] = "true"
    env["ENABLE_SAFE_SLEEP"] = "true"
    env["ENABLE_VAAPI_GPU_DECODE"] = "true"  # off by default (Mesa/Ubuntu-native)
    before = _snapshot_tree(home)
    result = _run("50-power.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] sudo apt-get install -y powertop" in result.stdout
    assert "[dry-run] sudo apt-get install -y power-profiles-daemon" in result.stdout
    assert "[dry-run] sudo systemctl disable --now tlp" in result.stdout
    assert "[dry-run] sudo systemctl unmask power-profiles-daemon" in result.stdout
    assert "[dry-run] sudo systemctl enable --now power-profiles-daemon" in result.stdout
    assert "[dry-run] if /sys/class/power_supply/BAT*/charge_control_end_threshold exists, install /etc/udev/rules.d/90-battery-charge-limit.rules" in result.stdout
    # Hardware-dependent branch: desktop (no battery) or AC/Battery profile.
    assert ("manages desktop CPU profile" in result.stdout
            or "manages AC/Battery transitions" in result.stdout)
    assert "[dry-run] sudo apt-get install -y vainfo" in result.stdout
    assert "[dry-run] detect Intel/AMD GPU and install vendor acceleration drivers when present" in result.stdout
    assert "[dry-run] deploy /etc/systemd/sleep.conf.d/99-macubuntu-safesleep.conf" in result.stdout
    assert "S0ix suspend-then-hibernate skipped (ENABLE_S0IX_SLEEP=false)" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage50_dry_run_tlp_and_s0ix_silent_boot(stage_env):
    home, stub_log, env = stage_env
    env["POWER_BACKEND"] = "tlp"
    env["ENABLE_S0IX_SLEEP"] = "true"
    env["ENABLE_SILENT_BOOT"] = "true"
    before = _snapshot_tree(home)
    result = _run("50-power.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] sudo apt-get install -y tlp" in result.stdout
    assert "[dry-run] sudo systemctl mask --now power-profiles-daemon" in result.stdout
    assert "[dry-run] sudo systemctl enable --now tlp" in result.stdout
    assert "[dry-run] deploy /etc/systemd/sleep.conf.d/99-macubuntu-safesleep.conf (HibernateDelaySec=90min" in result.stdout
    assert "[dry-run] deploy /etc/systemd/logind.conf.d/99-macubuntu-lid.conf" in result.stdout
    assert "[dry-run] render /etc/default/grub.d/99-macubuntu-boot.cfg" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage50_unknown_backend_fails_recorded(stage_env):
    home, stub_log, env = stage_env
    env["POWER_BACKEND"] = "bogus"
    before = _snapshot_tree(home)
    result = _run("50-power.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr  # recorded, pipeline decides
    assert "Unknown POWER_BACKEND=bogus" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage55_dry_run_defaults(stage_env):
    home, stub_log, env = stage_env
    before = _snapshot_tree(home)
    result = _run("55-security-biometrics.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] inspect /dev/tpmrm0 & LUKS2; never modifies disk encryption automatically" in result.stdout
    assert "Biometric PAM setup not selected" in result.stdout
    assert "[dry-run] check if root filesystem is btrfs" in result.stdout
    assert "Parental controls skipped (ENABLE_PARENTAL_CONTROLS=false)" in result.stdout
    assert "DNS filtering skipped (ENABLE_DNS_FILTER=false)" in result.stdout
    assert "vault_audit skipped (ENABLE_VAULT_AUDIT=false)" in result.stdout
    assert "[dry-run] would deploy AppArmor bwrap profile" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage55_dry_run_all_opt_ins(stage_env):
    home, stub_log, env = stage_env
    for toggle in ("ENABLE_BIOMETRICS", "ENABLE_PARENTAL_CONTROLS",
                   "ENABLE_DNS_FILTER", "ENABLE_VAULT_AUDIT"):
        env[toggle] = "true"
    before = _snapshot_tree(home)
    result = _run("55-security-biometrics.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] sudo apt-get install -y fprintd" in result.stdout
    assert "[dry-run] sudo apt-get install -y libpam-u2f" in result.stdout
    assert "[dry-run] verify /etc/pam.d/common-auth preserves pam_unix.so password fallback" in result.stdout
    assert "[dry-run] apt install malcontent-client flatpak-xdg-utils" in result.stdout
    assert "[dry-run] configure per-user app allowlists & session time limits via gsettings" in result.stdout
    assert "[dry-run] download AdGuard Home binary, create systemd service, configure DNS on port 53" in result.stdout
    assert "[dry-run] install vault_audit.py to " in result.stdout and "vault/vault_audit.py" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage61_dry_run_defaults(stage_env):
    home, stub_log, env = stage_env
    before = _snapshot_tree(home)
    result = _run("61-recovery-polish.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "timeshift skipped (ENABLE_TIMESNAP=false; opt-in)" in result.stdout
    assert "Snapper verification skipped (ENABLE_BTRFS_SNAPPER=false)" in result.stdout
    assert "macubuntu sysext not merged" in result.stdout  # stubbed sysext: deterministic
    assert "self_heal skipped (ENABLE_SELF_HEAL=false)" in result.stdout
    assert "Recovery & polish stage complete." in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage61_dry_run_timesnap_self_heal_on(stage_env):
    home, stub_log, env = stage_env
    env["ENABLE_TIMESNAP"] = "true"
    env["ENABLE_SELF_HEAL"] = "true"
    before = _snapshot_tree(home)
    result = _run("61-recovery-polish.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    # Non-btrfs test root: timeshift installs nothing (btrfs-only invariant).
    assert "timeshift skipped: root filesystem is" in result.stdout
    assert "rsync mode is intentionally" in result.stdout
    assert "[dry-run] would run: PYTHONPATH=" in result.stdout and "celina_pkg.self_heal --once" in result.stdout
    assert "[dry-run] would create ~/.config/systemd/user/celina-self-heal.service" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage61_dry_run_snapper_owns_timeshift(stage_env):
    home, stub_log, env = stage_env
    env["ENABLE_TIMESNAP"] = "true"
    env["ENABLE_BTRFS_SNAPPER"] = "true"
    before = _snapshot_tree(home)
    result = _run("61-recovery-polish.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "timeshift skipped: ENABLE_BTRFS_SNAPPER=true (Snapper owns Btrfs snapshots" in result.stdout
    assert "Snapper verification skipped: root filesystem is" in result.stdout
    _assert_clean(home, stub_log, before)
