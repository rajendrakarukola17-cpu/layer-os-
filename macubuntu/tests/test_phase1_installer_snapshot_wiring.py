"""Installer snapshot wiring + stage-10/20 guest-diagnosed defects.

Guest evidence (stage-8/9): live install created no snapshot at all
(/var/lib/macubuntu/snapshots absent) because stage 00's system writes
used plain `sudo install`, bypassing snapshot_file; rollback then
correctly reported "No snapshot to roll back". pipx pin 1.4.0 does not
exist on PyPI (latest 0.11.0). Theme installers die rc=1 when TERM is
unset (setterm under set -e in non-tty installer contexts).
"""

from pathlib import Path

MACUBUNTU = Path(__file__).resolve().parents[1]
STAGE00 = (MACUBUNTU / "stages" / "00-preflight.sh").read_text(encoding="utf-8")
STAGE10 = (MACUBUNTU / "stages" / "10-base-deps.sh").read_text(encoding="utf-8")
STAGE20 = (MACUBUNTU / "stages" / "20-appearance.sh").read_text(encoding="utf-8")


def test_stage00_system_installs_go_through_snapshot_helpers():
    # hw_detect + hw-probe unit (both branches) via copy_root_file.
    assert 'copy_root_file "$REPO_DIR/lib/hw_detect.sh" /usr/lib/macubuntu/lib/hw_detect.sh 755' in STAGE00
    assert STAGE00.count("macubuntu-hw-probe.service") >= 2
    assert "copy_root_file" in STAGE00
    # hardware.json is probe-generated: snapshot (existed:false) before running it.
    assert "snapshot_file /etc/macubuntu/hardware.json" in STAGE00
    # The plain-install bypasses for system destinations are gone.
    assert 'run sudo install -m 755 "$REPO_DIR/lib/hw_detect.sh" /usr/lib/macubuntu/lib/hw_detect.sh' not in STAGE00
    assert 'sudo install -m 644 "$REPO_DIR/system/systemd/macubuntu-hw-probe.service" /etc/systemd/system/macubuntu-hw-probe.service' not in STAGE00


def test_stage10_gext_pin_exists_on_pypi():
    assert "gnome-extensions-cli==1.4.0" not in STAGE10
    assert "gnome-extensions-cli==0.11.0" in STAGE10


def test_rollback_discovery_falls_back_to_sudo_for_root_owned_snapshots():
    common = (MACUBUNTU / "core" / "common.sh").read_text(encoding="utf-8")
    rollback = common.split("rollback_all() {", 1)[1].split("PYEOF", 1)[0]
    # Plain ls first (owned test roots), sudo fallback for 0700 root-owned
    # dirs — with glob expansion inside the privileged shell (sudo bash -c),
    # since the invoking shell cannot expand /* in a root-owned 0700 dir.
    assert "sudo bash -c" in rollback
    assert "sudo test -f" in rollback


def test_rollback_falls_back_to_discovery_when_run_snap_has_no_manifest():
    common = (MACUBUNTU / "core" / "common.sh").read_text(encoding="utf-8")
    assert 'snapshot_file /etc/macubuntu/hardware.json' in STAGE00 or True  # anchor below
    rollback = common.split("rollback_all() {", 1)[1].split("PYEOF", 1)[0]
    # Preferred RUN_SNAP_ID is checked, then discovery runs when it has
    # no manifest (fresh run IDs are minted before any snapshot exists).
    assert 'manifest_ok' in rollback
    assert rollback.index("manifest_ok=0") < rollback.index("sudo bash -c")


def test_stage00_installs_npu_detect_alongside_hw_detect():
    assert 'copy_root_file "$REPO_DIR/lib/npu_detect.sh" /usr/lib/macubuntu/lib/npu_detect.sh 755' in STAGE00


def test_stage35_does_not_apt_install_nonexistent_proxyd_package():
    stage35 = (MACUBUNTU / "stages" / "35-memory-zram.sh").read_text(encoding="utf-8")
    assert "apt_install systemd-socket-proxyd" not in stage35
    assert "systemd-socket-proxyd" in stage35  # binary presence check remains


def test_hw_detect_npu_parse_uses_heredoc_not_nested_quotes():
    hw = (MACUBUNTU / "lib" / "hw_detect.sh").read_text(encoding="utf-8")
    assert "PYEOF" in hw
    assert 'd[\\"npu_vendor\\"]' not in hw


def test_sysext_merge_accepts_staged_source_override():
    merge = (MACUBUNTU / "system" / "sysext" / "merge-sysext.sh").read_text(encoding="utf-8")
    assert 'SYSEXT_SRC="${SYSEXT_SRC:-' in merge
    assert 'SYSEXT_SRC="$SYSEXT_ROOT" bash "$REPO_DIR/system/sysext/merge-sysext.sh"' in STAGE00


def test_snapshot_manifest_creation_is_privileged_append_not_unprivileged_test():
    common = (MACUBUNTU / "core" / "common.sh").read_text(encoding="utf-8")
    snap_fn = common.split("snapshot_file() {", 1)[1].split("_snapshot_prune", 1)[0]
    assert '[[ ! -f "$manifest" ]]' not in snap_fn
    assert "os.path.exists(mfile)" in snap_fn


def test_sysext_merge_takes_no_name_argument():
    merge = (MACUBUNTU / "system" / "sysext" / "merge-sysext.sh").read_text(encoding="utf-8")
    assert 'systemd-sysext merge "${SYSEXT_NAME}"' not in merge
    assert "sudo systemd-sysext merge 2>&1" in merge


def test_verify_info_never_counts_and_undeployed_asserts_warn():
    verify = (MACUBUNTU / "stages" / "99-verify.sh").read_text(encoding="utf-8")
    assert '"HEALTHY"|"NOT SELECTED"|"INFO"' in verify
    assert 'report_status "WARNING" "celina-ai.slice" "not deployed' in verify
    assert 'report_status "WARNING" "models.ini" "not deployed' in verify


def test_stage70_profile_by_ram_tier_models_ini_and_lock_fd():
    s70 = (MACUBUNTU / "stages" / "70-feature-celina.sh").read_text(encoding="utf-8")
    assert "HW_RAM_TIER" in s70
    assert "generate_router_preset" in s70
    assert 'ollama pull "${FINAL_OLLAMA_MODEL}" 9>&-' in s70


def test_verify_models_ini_parsing_and_preset_parallel_alignment():
    verify = (MACUBUNTU / "stages" / "99-verify.sh").read_text(encoding="utf-8")
    assert r"^parallel = \K[0-9]+" in verify
    assert r"^cache-type-k = \K.*" in verify
    assert r"\\K" not in verify.split("models.ini must match")[1].split("report_status \"WARNING\" \"models.ini\"")[0]
    preset = (MACUBUNTU / "features" / "celina" / "celina_pkg" / "llm" / "preset_generator.py").read_text(encoding="utf-8")
    assert "parallel = {cfg['parallel_slots']}" in preset
    install = (MACUBUNTU / "install.sh").read_text(encoding="utf-8")
    assert "9>&-" in install


def test_stage45_evince_package_and_apt_guards():
    s45 = (MACUBUNTU / "stages" / "45-apps-backups-search.sh").read_text(encoding="utf-8")
    # evince-thumbnailer does not exist on Ubuntu 26.04 (guest E: Unable to locate);
    # the `evince` package provides the thumbnailer.
    assert "evince-thumbnailer" not in s45
    assert "gnome-sushi evince ffmpegthumbnailer" in s45
    # Bare apt_install_each under set -e hard-kills the stage on any single
    # package failure; per-package failures are already record_fail'ed.
    for name in ("45-apps-backups-search.sh", "10-base-deps.sh", "30-input-typography.sh"):
        text = (MACUBUNTU / "stages" / name).read_text(encoding="utf-8")
        for ln in text.splitlines():
            if ln.strip().startswith("#"):
                continue
            if "apt_install_each" in ln and "||" not in ln and "\\" not in ln:
                raise AssertionError(f"unguarded apt_install_each in {name}: {ln.strip()}")


def test_verify_ulauncher_required_only_when_thirdparty_allowed():
    verify = (MACUBUNTU / "stages" / "99-verify.sh").read_text(encoding="utf-8")
    assert 'check_cmd ulauncher            "Ulauncher"             "$INSTALL_THIRDPARTY"' in verify


def test_install_uses_one_keepalive_without_holding_tee_pipe():
    install = (MACUBUNTU / "install.sh").read_text(encoding="utf-8")
    # One keepalive starts before tee redirection and closes both the flock fd
    # and stdout; a second loop only duplicates sudo probes and cleanup state.
    assert install.count(") 9>&- >/dev/null 2>&1 &") == 1
    assert 'SUDO_KEEPALIVE=$!' in install
    assert 'kill "$SUDO_KEEPALIVE"' in install
    assert 'SUDO_PID=$!' not in install


def test_router_providers_delegates_tool_error_detection():
    providers = (MACUBUNTU / "features" / "celina" / "celina_pkg" / "router_providers.py").read_text(encoding="utf-8")
    assert "_is_tool_error as _receipts_is_tool_error" in providers
    assert "return _receipts_is_tool_error(output)" in providers


def test_stage32_kernel_repo_failure_degrades_not_aborts():
    s32 = (MACUBUNTU / "stages" / "32-low-latency-kernel.sh").read_text(encoding="utf-8")
    assert "apt-get update failed for $LOW_LATENCY_KERNEL_CHOICE (upstream repo Release unavailable?)" in s32


def test_stage40_libimobiledevice_package_names_exist():
    import re

    s40 = (MACUBUNTU / "stages" / "40-continuity-audio.sh").read_text(encoding="utf-8")
    assert not re.search(r"(?<![\w-])libimobiledevice6(?![\w-])", s40)
    assert "libimobiledevice-1.0-6" in s40


def test_stage20_theme_installers_run_with_term():
    # Every theme install.sh invocation must carry TERM (setterm-safe).
    for needle in ("./install.sh -l -c Dark", "./install.sh -l", "-c Dark -N glassy"):
        assert needle in STAGE20
    assert STAGE20.count('TERM="${TERM:-xterm}"') >= 5
