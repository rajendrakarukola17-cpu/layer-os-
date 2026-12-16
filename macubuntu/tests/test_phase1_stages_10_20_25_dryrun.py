"""Stages 10/20/25 fixture dry-run proof — bash required.

Runs the real stage scripts under DRY_RUN=1 with every mutating
command stubbed to log invocations (apt/sudo/flatpak/pipx/git/
gsettings/dconf/gnome-extensions/…) and a sandboxed HOME hashed
before/after. Asserts exit 0, ZERO stub invocations, HOME
byte-identical, and that the key dry-run echoes actually happened
(so the proof cannot pass by the stage silently doing nothing).

Stage 25's fractional-scaling branch previously ran a real
`gsettings get` via command substitution before run_as_user's
dry-run check; it now echoes-only under dry-run and this suite
pins that (gsettings is stubbed — any firing fails the test).
Read-only version probes that dry-run legitimately performs
(gnome-shell --version via lookup helpers) are not stubbed.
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
         "fc-cache", "gtk-update-icon-cache", "update-desktop-database",
         "glib-compile-schemas", "xdpyinfo", "add-apt-repository"]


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
    # run_as_user resolves the target user before its dry-run check;
    # give it a resolvable name when the host provides one.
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


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage10_dry_run_all_toggles_on(stage_env):
    home, stub_log, env = stage_env
    env["ENABLE_EXPERIMENTAL_UINPUT"] = "true"
    env["ENABLE_SCREEN_RECORDER"] = "true"
    before = _snapshot_tree(home)
    result = _run("10-base-deps.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] sudo apt-get update" in result.stdout
    assert "[dry-run] sudo apt-get install -y git" in result.stdout
    assert "[dry-run] sudo apt-get install -y ydotool" in result.stdout
    assert "[dry-run] flatpak remote-add --user --if-not-exists flathub" in result.stdout
    assert "[dry-run] pipx ensurepath" in result.stdout
    assert "flameshot will be installed by Stage 60" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage20_dry_run_defaults(stage_env):
    home, stub_log, env = stage_env
    before = _snapshot_tree(home)
    result = _run("20-appearance.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] mkdir -p" in result.stdout
    assert "macubuntu_themes" in result.stdout
    assert "[dry-run] clone_pinned_repo mactahoe-gtk-theme" in result.stdout
    assert "./install.sh -l -c Dark" in result.stdout
    assert ("install pinned extension user-theme@" in result.stdout
            or "install & enable extension user-theme@" in result.stdout)
    assert "[dry-run] apply gtk-theme (MacTahoe-Dark)" in result.stdout
    assert "[dry-run] copy " in result.stdout and "celina-island@macubuntu.org" in result.stdout
    assert "Native Wayland Blur skipped (ENABLE_NATIVE_WAYLAND_BLUR=false)" in result.stdout
    assert "Retina font rendering skipped (ENABLE_HIDPI_FONTS=false)" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage20_dry_run_hidpi_opted_in(stage_env):
    home, stub_log, env = stage_env
    env["ENABLE_HIDPI_FONTS"] = "true"
    before = _snapshot_tree(home)
    result = _run("20-appearance.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] detect display DPI; deploy 10-macubuntu-hidpi.conf" in result.stdout
    assert "[dry-run] run fc-cache -fv" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage25_dry_run_defaults_easyeffects_on(stage_env):
    home, stub_log, env = stage_env
    env["ENABLE_EASYEFFECTS"] = "true"
    env["ENABLE_WAYLAND_FRACTIONAL_SCALING"] = "true"  # off by default (Ubuntu Settings-native)
    before = _snapshot_tree(home)
    result = _run("25-desktop-dock.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    # Line 17's `run … >/dev/null` swallows even its dry-run echo by
    # design; the install_ext echoes are the observable dry-run proof.
    assert "[dry-run] install" in result.stdout and "blur-my-shell@aunetx" in result.stdout
    assert "extension user-theme@" not in result.stdout  # sanity: not stage 20
    assert "[dry-run] (user:" in result.stdout and "gsettings set org.gnome.shell.extensions.dash-to-dock dock-position" in result.stdout
    assert "gsettings set org.gnome.desktop.interface accent-color" in result.stdout
    assert "[dry-run] (user:" in result.stdout and "bind shortcut" in result.stdout
    assert "[dry-run] (user:" in result.stdout and "gsettings set org.gnome.mutter experimental-features" in result.stdout
    assert "[dry-run] would install" in result.stdout and "celina-visual-intelligence" in result.stdout
    assert "[dry-run] apt install easyeffects" in result.stdout
    assert "[dry-run] install iio-sensor-proxy" in result.stdout
    _assert_clean(home, stub_log, before)
