"""Stages 40/45/46 fixture dry-run proof — bash required.

Runs the real stage scripts under DRY_RUN=1 with mutation commands
stubbed to log invocations, asserting exit 0, ZERO stub firings and a
byte-identical sandboxed HOME, plus the key dry-run echoes.

Coverage notes:
  * Stage 40 defaults (AirPlay video / Android mirror / Syncthing /
    Universal Control / Phone HFP all default-off) and an opted-in run.
    Direct-sudo paths (modprobe, ufw status, openssl cert gen) sit in
    non-dry branches; stubbing them proves they stay unreachable.
  * Stage 45 defaults plus an opted-in run (Distrobox, Snapper on a
    non-btrfs root -> warn-only inactive, Ulauncher, gnome-indexer).
  * Stage 46 both branches: no Firefox profile in HOME -> manual
    skip with exit 0 (by design, vendor-flag section unreachable);
    seeded fixture profile -> user.js update + Chromium flags +
    VA-API env all echo-only, and no user.js is actually written.
"""
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent  # macubuntu/
STUBS = ["apt-get", "apt", "apt-cache", "dpkg", "flatpak", "pipx", "sudo",
         "systemctl", "install", "cp", "mv", "chmod", "mkdir", "rm", "touch",
         "curl", "gpg", "git", "gsettings", "dconf", "gnome-extensions",
         "openssl", "modprobe", "modinfo", "ufw", "chattr", "btrfs",
         "timeshift", "snapper", "add-apt-repository"]
DANGEROUS = ("apt-get", "apt ", "dpkg", "flatpak", "sudo", "systemctl",
             "install", "curl", "gpg", "openssl", "modprobe", "ufw",
             "chattr", "timeshift", "add-apt-repository")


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
def test_stage40_dry_run_defaults(stage_env):
    home, stub_log, env = stage_env
    before = _snapshot_tree(home)
    result = _run("40-continuity-audio.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "flatpak install --user -y --noninteractive flathub org.freedesktop.Helvum" in result.stdout
    assert "flatpak install --user -y --noninteractive flathub org.localsend.localsend_app" in result.stdout
    assert "[dry-run] add org.localsend.localsend_app.desktop to ~/.config/autostart/" in result.stdout
    assert "[dry-run] sudo apt-get install -y gnome-shell-extension-gsconnect" in result.stdout
    assert "[dry-run] sudo systemctl disable --now shairport-sync" in result.stdout
    assert "[dry-run] deploy ~/.config/systemd/user/shairport-sync-user.service" in result.stdout
    assert "[dry-run] ensure gnome-remote-desktop, sane-airscan" in result.stdout
    assert "v4l2loopback-load.conf -> /etc/modules-load.d/99-macubuntu-v4l2loopback.conf" in result.stdout
    assert "[dry-run] reload systemd-resolved & ensure avahi-daemon is enabled" in result.stdout
    assert "51-macubuntu-bluetooth.conf" in result.stdout
    assert "[dry-run] if UFW active, allow GSConnect/AirPlay/UxPlay/LocalSend/Syncthing/Deskflow/Weylus strictly from LAN CIDR" in result.stdout
    assert "Phone HFP skipped (ENABLE_PHONE_HFP=false)" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage40_dry_run_opted_in(stage_env):
    home, stub_log, env = stage_env
    for toggle in ("ENABLE_ANDROID_MIRROR", "ENABLE_AIRPLAY_VIDEO",
                   "ENABLE_SYNCTHING", "ENABLE_UNIVERSAL_CONTROL",
                   "ENABLE_PHONE_HFP"):
        env[toggle] = "true"
    before = _snapshot_tree(home)
    result = _run("40-continuity-audio.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] sudo apt-get install -y scrcpy" in result.stdout
    assert "[dry-run] sudo apt-get install -y uxplay" in result.stdout
    assert "uxplay-user.service" in result.stdout
    assert "[dry-run] sudo apt-get install -y syncthing" in result.stdout
    assert "systemctl --user enable --now syncthing.service" in result.stdout
    assert "flatpak install --user -y --noninteractive flathub org.deskflow.deskflow" in result.stdout
    assert "[dry-run] would write " in result.stdout and "deskflow.conf (TLS + libei)" in result.stdout
    assert "[dry-run] would configure BlueZ HFP + PipeWire Bluetooth audio profile" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage45_dry_run_defaults(stage_env):
    home, stub_log, env = stage_env
    before = _snapshot_tree(home)
    result = _run("45-apps-backups-search.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] sudo apt-get install -y gnome-sushi" in result.stdout
    assert "[dry-run] sudo apt-get install -y borgbackup" in result.stdout
    assert "flatpak install --user -y --noninteractive flathub io.missioncenter.MissionCenter" in result.stdout
    assert "flatpak install --user -y --noninteractive flathub com.github.tchx84.Flatseal" in result.stdout
    assert "[dry-run] sudo apt-get install -y keepassxc" in result.stdout
    assert "celina_quick_actions.py" in result.stdout
    assert "[dry-run] write " in result.stdout and "libreoffice-uno.desktop" in result.stdout
    assert "[dry-run] sudo timeshift --check" in result.stdout
    assert "Snapper skipped (ENABLE_BTRFS_SNAPPER=false)" in result.stdout
    assert "[dry-run] clone_pinned_repo gnome-macos-remap-wayland" in result.stdout
    assert "[dry-run] sudo apt-get install -y autokey-gtk" in result.stdout
    assert "[dry-run] mask Tracker3 / LocalSearch indexers" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage45_dry_run_opted_in(stage_env):
    home, stub_log, env = stage_env
    env["ENABLE_DISTROBOX"] = "true"
    env["ENABLE_BTRFS_SNAPPER"] = "true"
    env["LAUNCHER_CHOICE"] = "ulauncher"
    env["SEARCH_BACKEND"] = "gnome-indexer"
    before = _snapshot_tree(home)
    result = _run("45-apps-backups-search.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] sudo apt-get install -y ulauncher" in result.stdout
    assert "[dry-run] sudo apt-get install -y podman" in result.stdout
    assert "[dry-run] sudo apt-get install -y distrobox" in result.stdout
    assert "Snapper inactive" in result.stdout  # non-btrfs root: warn-only
    assert "chattr +C skipped (not on btrfs root)" in result.stdout
    assert "[dry-run] unmask Tracker3 / LocalSearch & install localsearch + recoll" in result.stdout
    assert "[dry-run] sudo apt-get install -y localsearch" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage46_dry_run_no_profile_skips(stage_env):
    home, stub_log, env = stage_env
    env["ENABLE_FIREFOX_TUNING"] = "true"  # off by default (Ubuntu manages Firefox natively)
    before = _snapshot_tree(home)
    result = _run("46-browser-tuning.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "No Firefox profile found" in result.stdout
    assert "Skipping user.js deployment (no profile directory)." in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage46_dry_run_with_profile_echoes_only(stage_env):
    home, stub_log, env = stage_env
    profile = home / ".mozilla" / "firefox" / "abc123.default-release"
    profile.mkdir(parents=True)
    env["ENABLE_FIREFOX_TUNING"] = "true"  # off by default; opt in to exercise the deploy path
    env["ENABLE_CHROME_OZONE_WAYLAND"] = "true"
    before = _snapshot_tree(home)
    result = _run("46-browser-tuning.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] would update delimited MACUBUNTU-PERF block in " in result.stdout
    assert "user.js (low_commit=" in result.stdout
    assert "[dry-run] would verify MOZ_DISABLE_RDD_SANDBOX is NOT in any env/profile file" in result.stdout
    assert "[dry-run] would write " in result.stdout and "chromium-flags.conf" in result.stdout
    assert "99-macubuntu-vaapi.conf" in result.stdout
    assert "Firefox user.js deployed to 1 profile location(s) across 3 root(s)." in result.stdout
    assert not (profile / "user.js").exists()
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage46_opt_out_without_dry_run_skips(stage_env):
    home, stub_log, env = stage_env
    env["ENABLE_FIREFOX_TUNING"] = "false"
    env.pop("DRY_RUN", None)
    before = _snapshot_tree(home)
    result = _run("46-browser-tuning.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Firefox tuning skipped (ENABLE_FIREFOX_TUNING=false)" in result.stdout
    _assert_no_dangerous(stub_log)
    assert _snapshot_tree(home) == before
