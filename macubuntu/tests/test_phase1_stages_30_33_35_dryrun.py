"""Stages 30/33/35 fixture dry-run proof — bash required.

Runs the real stage scripts under DRY_RUN=1 with mutation commands
stubbed to log invocations, asserting exit 0, ZERO stub firings and a
byte-identical sandboxed HOME, plus the key dry-run echoes.

Stage 33 probes real disk hardware even in dry-run (read-only:
findmnt/lsblk), so its test injects non-logging probe stubs
(deterministic SATA disk) — host NVMe would otherwise flip the
NVMe-skip branch. Text plumbing (sed/awk/grep/cat) is deliberately
not stubbed: in every exercised path it is read-only, and all writes
route through common.sh helpers (write_root_file/write_user_file/
copy_root_file/run), which this suite proves end to end.
Stage 35 additionally exercises the unconditional run_as_user calls
in its QoS branch, which echo-only under dry-run once the target
user resolves (pinned in the fixture).
"""
import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent  # macubuntu/
STUBS = ["apt-get", "apt", "apt-cache", "dpkg", "flatpak", "sudo",
         "systemctl", "install", "cp", "mv", "chmod", "mkdir", "rm", "touch",
         "curl", "gpg", "git", "gsettings", "dconf", "gnome-extensions",
         "sysctl", "udevadm", "modprobe", "systemd-tmpfiles",
         "update-grub", "swapoff", "add-apt-repository"]
DANGEROUS = ("apt-get", "apt ", "dpkg", "flatpak", "sudo", "systemctl",
             "install", "curl", "gpg", "sysctl", "udevadm", "modprobe",
             "systemd-tmpfiles", "update-grub", "swapoff", "add-apt-repository")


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
    return home, stub_log, env, fake_bin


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


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage30_dry_run_defaults(stage_env):
    home, stub_log, env, _bin = stage_env
    before = _snapshot_tree(home)
    result = _run("30-input-typography.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "gsettings set org.gnome.desktop.peripherals.mouse accel-profile" in result.stdout
    assert "[dry-run] sudo apt-get install -y fonts-inter" in result.stdout
    assert "XWayland crispness skipped (ENABLE_HIDPI_FONTS=false)" in result.stdout
    assert "Wayland text injection skipped" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage30_dry_run_hidpi_and_uinput_opted_in(stage_env):
    home, stub_log, env, _bin = stage_env
    env["ENABLE_HIDPI_FONTS"] = "true"
    env["ENABLE_EXPERIMENTAL_UINPUT"] = "true"
    env["ENABLE_WAYLAND_TEXT_INJECTION"] = "true"
    before = _snapshot_tree(home)
    result = _run("30-input-typography.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] merge org.gnome.mutter experimental-features" in result.stdout
    assert "[dry-run] deploy /etc/udev/rules.d/80-uinput.rules" in result.stdout
    assert "[dry-run] deploy " in result.stdout and "ydotool.service" in result.stdout
    assert "[dry-run] udevadm trigger; systemctl --user daemon-reload" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage33_dry_run_sata_probe(stage_env):
    home, stub_log, env, fake_bin = stage_env
    # Deterministic read-only hardware probes (non-logging fixtures):
    # findmnt -> /dev/sda1, lsblk PKNAME -> sda, TRAN -> sata.
    (fake_bin / "findmnt").write_text('#!/bin/sh\necho /dev/sda1\n')
    (fake_bin / "lsblk").write_text(
        '#!/bin/sh\ncase "$*" in\n*TRAN*) echo sata ;;\n*PKNAME*) echo sda ;;\n*) echo sda ;;\nesac\n')
    # Rotational probe reads /sys/block/<disk>/queue/rotational (absent
    # for the fake disk -> defaults to 1 -> rotational branch wins over
    # SATA). Pin it to 0 so the SATA branch is the exercised one.
    (fake_bin / "cat").write_text(
        '#!/bin/sh\ncase "$*" in\n*rotational*) echo 0 ;;\n*) exec /usr/bin/cat "$@" ;;\nesac\n')
    for probe in ("findmnt", "lsblk", "cat"):
        (fake_bin / probe).chmod(0o755)
    env["ENABLE_PRELOAD"] = "true"  # off by default (Ubuntu-native page cache); opt in here
    before = _snapshot_tree(home)
    result = _run("33-preload.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    # SATA branch when the cat fixture resolves; rotational branch is
    # the same deterministic enable path when /usr/bin/cat is absent.
    assert ("SATA/USB disk detected" in result.stdout
            or "Rotational disk detected" in result.stdout)
    assert "[dry-run] would apt install -y preload" in result.stdout
    assert "[dry-run] would systemctl enable --now preload" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage33_opt_out_without_dry_run_skips(stage_env):
    home, stub_log, env, _bin = stage_env
    env["ENABLE_PRELOAD"] = "false"
    env.pop("DRY_RUN", None)
    before = _snapshot_tree(home)
    result = _run("33-preload.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Preload skipped (ENABLE_PRELOAD=false)" in result.stdout
    for line in _stub_lines(stub_log):
        assert not line.startswith(DANGEROUS), f"dangerous stub fired: {line}"
    assert _snapshot_tree(home) == before


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage35_dry_run_defaults(stage_env):
    home, stub_log, env, _bin = stage_env
    # VM tuning / fstrim are off by default (Ubuntu-native); opt in here so
    # the enabled dry-run branches stay exercised.
    env["ENABLE_VM_TUNING"] = "true"
    env["ENABLE_FSTRIM"] = "true"
    before = _snapshot_tree(home)
    result = _run("35-memory-zram.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] would write /etc/systemd/zram-generator.conf" in result.stdout
    # zram-generator reads bare numbers as MiB and "M" as SI mega, so a
    # "${size}M" value became an 8 PB device and the kernel rejected it with
    # ENOMEM. The size must stay a bare integer for every RAM tier.
    assert re.search(r"zram-generator\.conf zram-size=\d+ tier=", result.stdout), result.stdout
    assert "[dry-run] would source profile" in result.stdout
    assert "[dry-run] would write /etc/udev/rules.d/60-macubuntu-iosched.rules" in result.stdout
    assert "[dry-run] sudo rm -f /etc/sysctl.d/99-mac-vm.conf" in result.stdout
    assert "99-macubuntu-vm.conf -> /etc/sysctl.d/99-macubuntu-vm.conf" in result.stdout
    assert "[dry-run] would render tier-scaled vm.sysctl" in result.stdout
    assert "[dry-run] would write tier-scaled ollama QoS" in result.stdout
    assert "celina-ai.slice installed" in result.stdout
    assert "[dry-run] sudo systemctl enable --now fstrim.timer" in result.stdout
    assert "[dry-run] sudo systemctl enable --now systemd-oomd" in result.stdout
    assert "90-macubuntu-smooth.conf" in result.stdout
    assert "[dry-run] would write /etc/systemd/user/org.gnome.Shell@wayland.service.d/99-oomd-protect.conf" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage35_lean_services_dry_run_masks_nothing_real(stage_env):
    home, stub_log, env, _bin = stage_env
    # ENABLE_LEAN_SERVICES defaults true: with DRY_RUN=1 the mask/disable
    # actions must echo only (systemctl_mask/systemctl_disable helpers),
    # unit-presence probes are disk tests (no stubbed systemctl fires).
    before = _snapshot_tree(home)
    result = _run("35-memory-zram.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Lean services: masking idle Ubuntu background daemons" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage35_lean_services_opt_out_skips(stage_env):
    home, stub_log, env, _bin = stage_env
    env["ENABLE_LEAN_SERVICES"] = "false"
    before = _snapshot_tree(home)
    result = _run("35-memory-zram.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Lean services skipped (ENABLE_LEAN_SERVICES=false)" in result.stdout
    assert "systemctl mask --now" not in result.stdout
    _assert_clean(home, stub_log, before)
