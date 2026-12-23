# RayanOS production feature matrix (initial traced inventory, v1)

**Status: initial inventory — not a promotion decision and not release
evidence.** Overall release verdict remains **NO-GO**
([readiness tracker](../PRODUCTION_READINESS.md)); candidate SHA and
owners are unassigned. Every row's runtime availability is **NOT VERIFIED**
on real hardware unless its evidence cell says otherwise (fixture evidence
is labeled as such). Per `AGENTS.md`, a registry entry, manifest, or this
matrix never implies production readiness.

**Method / coverage limits:** the initial inventory was traced on 2026-12-09
from an earlier dirty tree (base `cbcac83`, not a candidate). A targeted
recheck was performed on 2026-12-16 in the active checkout at
`c08a08b27a525bfbc83afb410022fa986d442ec9` plus uncommitted changes; it covered
Gear 0 status, router escalation, specialist dispatch, cognition reachability,
and the tests named below, not every feature row. The matrix covers the Celina
runtime + ops features below; it does **not** audit every installer stage,
GNOME extension, or desktop tweak individually. This working tree and its test
results are not a candidate or release evidence.

**Date integrity:** the repository contains reports and evidence claims dated
2026-12-17, which is later than this 2026-12-16 recheck. Those claims are
retained as repository records but are excluded from this review's verified
evidence until their dates and provenance can be reconciled.
Dimensions follow the backlog: importance (CORE/optional), maturity
(GA/BETA/EXPERIMENTAL/DEFERRED/UNAVAILABLE/DEPRECATED), runtime
availability, and NOT VERIFIED are recorded separately.

| Feature | Importance / maturity | Entry point & config authority | Default | Failure / degraded behavior (traced) | Evidence | Next evidence needed |
|---|---|---|---|---|---|---|
| Celina core package (`core` ops feature) | CORE / maturity NOT VERIFIED | Ops registry `core`; installer stages under `macubuntu/stages/`; venv under `~/.local/share/celina/app` | Installed by installer (no `default_enabled` flag) | Installer partial; legacy updater disabled fail-closed; no transactional upgrade | Fixture tests only (installer safety suite, Linux, earlier increments) | Clean-install + interrupt/rollback runs in disposable VMs on a candidate |
| Celina AI services (`celina-ai`) | CORE / NOT VERIFIED | Registry `celina-ai` (`default_enabled: true`, `enable_flag: ENABLE_CELINA`); units `celina.service`, `celina-eventd` rendered by installer | **On** (registry default; not a release promotion) | Broker/approval seams fail closed when trusted issuer unavailable | Fixture tests (broker fail-closed, launch wrappers); repository contains a WSL2 install claim dated 2026-12-17, future-dated relative to this review and excluded from evidence; graphical-login autostart NOT VERIFIED | Reconcile future-dated logs, then verify live desktop clean-install/restart on a real GNOME session |
| Gear 0 decision layer (embed/rerank/route/extract) | CORE / degraded-by-design | `celina_pkg/gear0.py`; `CELINA_MODELS_DIR`, `CELINA_L1_THRESHOLD` | Always active (fallbacks) | Embed/rerank: deterministic lexical/hash fallbacks; ONNX neural paths disabled (unverified token contracts). L1 cache versioned by `EMBEDDER_ID` (`l1_cache_v2`; legacy rows ignored/untouched). Route: GGUF if present else heuristic. Extract: regex (ONNX path unverified). User-facing Gear 0 status now reports backend selection as not health, residency as not measured, and explicitly disclaims model health/inference checks. | Fixture tests incl. hash-seed determinism + L1 versioning; current targeted status tests pass; neural quality NOT VERIFIED | Verified tokenizer/reference vectors (separate approval); opt-in legacy-table retirement prototype exists (fixture-only, `PHASE1_L1_RETIREMENT.md`) — admission-coordinated enablement per `PHASE1_GEAR0_VECTOR_REBUILD_PLAN.md` still pending |
| Gear 0.5 short-task worker | CORE-adjacent / BETA-candidate | `celina_pkg/gear05.py` via `router.execute_gear05`/`escalate`; worker files in `MODELS_DIR` (manifest `WORKER_MODELS`) | Active when a worker file is present; else honest `model_unavailable` | Owned-per-request llama-server; identity-checked; confirmed cleanup or latched refusal (`cleanup_uncertain_models` in `gear05_status`) | Fake-server fixture tests (326/331-pass combined runs, Windows); real server/GPU NOT VERIFIED | Pinned llama-server runs on authorized hardware (load/chat/cleanup, memory measured) |
| Main Brain + specialists + dispatch | CORE / NOT VERIFIED | `main_brain.py`, `dispatch.py`, `specialist_registry.py`, `meta_orchestrator.py`; RAM measured via OS callback | Active | RAM inputs validated fail-closed; unknown post-sleep RAM not counted as reclaimed; cleanup-uncertain blocks same-turn retry | Fixture tests (dispatch RAM, routing); real model/GPU NOT VERIFIED | Real pinned-model load/switch measurements on 8/16/32 GB tiers |
| Cognition specialists (9 entries) | EXPERIMENTAL / NOT VERIFIED — re-traced 2026-12-16 | Registry entries have `status="execution"`, triggers/shapes, and `model_path=""`; `dispatch.select_specialist()` excludes empty paths from its default model pool. `candidates_for()` is not the production dispatch selector. Router `CELINA_ESCALATION` defaults to `none`; `orchestrator` is an implemented opt-in after Tier 1–3 decline and directly invokes several cognition modules, but does not make the empty-path registry entries standalone models. | **Escalation off by default**; opt-in orchestrator path only after higher tiers decline | Ordinary opt-in failures degrade to no-match; per-module real-model quality and hardware behavior NOT VERIFIED | Current targeted router/cognition/orchestrator suite: 105 passed, 1 skipped on local Python 3.11 working tree; one skipped real-model test is not evidence of model execution | Verify each module's intended role and fallback; pinned-model/hardware evidence; consider whether registry should distinguish code-level cognition components from model-dispatched specialists |
| Voice (ASR/TTS) | OPTIONAL / UNAVAILABLE-until-verified | `voice_backends.py` factory via router; Stage 70 optional pip (unpinned) | Mock fallbacks must never be presented as real speech (normal transcription rejects mock backend) | Degraded/unavailable status required; real mic/models NOT VERIFIED | Mock/security fixture tests only | Real microphone + real ASR/TTS model validation, permissions, hardware |
| Approval broker / trusted execution | CORE security boundary / fail-closed | `approval.py` (protected), broker units/socket; `_trusted_issuer_available()` | **Fail-closed by default**; no trusted path enabled | Denied/unconfirmed actions do not execute; legacy in-process seams opt-in for tests only | Security fixture tests; independent review NOT VERIFIED | Trusted issuer integration + independent security review (G06) |
| LocalSend transfer (`airdrop` registry) | OPTIONAL_GA-candidate / NOT VERIFIED | Registry `airdrop` (no `enable_flag`/`default_enabled` — selection-driven); Flatpak `org.localsend.localsend_app` | Not default-on via flag; installed only if selected | Transfer automation NOT VERIFIED; no programmable-interface claim | Registry/install-check trace only | Verified LocalSend interface + transfer tests on real devices (Connect backlog) |
| AirPlay receiver (`airplay`) | OPTIONAL / EXPERIMENTAL | Registry `airplay` (`default_enabled: false`, `ENABLE_AIRPLAY_VIDEO`); `shairport-sync-user` (enable) + `uxplay-user` (disabled in registry units) | **Off** | Missing binaries fail install check | Registry trace only | Real display/audio device validation before any default change |
| Device mirroring (`iphone-mirror`) | OPTIONAL / EXPERIMENTAL | Registry `iphone-mirror` (`default_enabled: false`, `ENABLE_ANDROID_MIRROR`); scrcpy/libimobiledevice/v4l2loopback; check `/dev/video10` | **Off** | Fails closed when device/kernel pieces missing | Registry trace only | Real-device validation; keep off until promoted |
| Installer stages & desktop customization | CORE / NOT VERIFIED | `macubuntu/install.sh`, `stages/00..70`, `features/celina/install.sh` (journal, venv copy, atomic app publish) | Tier A baseline intended; exact defaults per stage NOT VERIFIED | Partial failure recovery; publishing-phase states require manual review; legacy update path disabled | Extensive Linux fixture evidence (earlier increments); repository contains full-install/rollback/uninstall claims dated 2026-12-17, future-dated relative to this review and excluded from evidence; GNOME desktop/hardware NOT VERIFIED | Reconcile future-dated logs; then disposable-VM install/upgrade/rollback with GNOME on candidate (G03/G05/G11) |
| Tier B Apple protocol research | EXPERIMENTAL (research) | `macubuntu/tools/experimental-deep-stack.sh` (self-labeled opt-in) | **Opt-in only; must stay out of normal install** | Isolation **machine-checked** 2026-12-09: no reference from installers/stages/registry/units/launcher, packaging deletes it, CI references are `--dry-run` only, script self-guards pinned | `test_phase1_tierb_isolation.py` (6 tests) + existing dry-run suite | Keep isolated, no Apple capability claims; never wire into install paths |
| n8n MCP unit | OPTIONAL / EXPERIMENTAL | `system/systemd/celina-mcp-n8n.service` (default-off per earlier review) | Off (to re-verify on candidate) | Version-pinned to `npx -y n8n@2.50.14` (tarball SHA-256 in `download-locks.sha256`, Sustainable Use License, Node >= 24); `npx` does not verify tarball integrity at runtime and live execution is **NOT VERIFIED** | Source trace | Keep disabled until integrity-verified install, license check, and independent review |
| Models (all shipped/enabled artifacts) | CORE dependency / PINNED-CLAIM; runtime NOT VERIFIED | `download_models.py` `MANIFEST`; `models/pins.proposed.json`; `populate_models.sh` | The manifest is intended to resolve immutable revisions; restricted licences recorded | Download behavior not exercised in this review | Local `check_pins_file.py` passed **32/32 structural rows** on 2026-12-16; this validates shape/completeness against `MANIFEST`, not remote provenance or actual artifacts. Repository live-API resolution and SmolLM2-135M hash-match claims are dated 2026-12-17 and excluded as future-dated evidence. Per-model runtime compatibility NOT VERIFIED. | Reconcile evidence provenance, review restrictive licences, verify artifact bytes/provenance, and validate load/inference on supported hardware |
| External Web Comms (`web_comms.enabled`) | STABLE / off-by-default | `config.py` `WEB_COMMS_CFG` (`enabled: False`, `allowed_hosts: []`); env override `CELINA_WEB_COMMS_ENABLED`; tools in `celina-capabilities.json` (fetch_url_text, fetch_webpage, get_weather, get_news_headlines, get_current_time_zone, web_search, compose_message); `net_policy.py` HTTPS-only, SSRF/metadata/private-IP blocking | **Off** (`enabled: False`, `allowed_hosts: []`) | Fixture-tested: disabled blocks HTTP even if online; enabled+offline raises OfflineError; non-web_comms tools never blocked | 10 test files passed (test_offline_guard, test_pass2b_hardening, test_mcp_redteam_hardening, test_mcp_perception_actuation, mcp loader/registry/dbus/task_graph/media) | G4 live HTTPS egress test + allowed_hosts population review before any default change |
| MCP Servers (`mcp-servers.json`) | STABLE / off-by-default | `features/celina/config/mcp-servers.json` (20 servers, all `enabled: false`, SHA-256 integrity pins, bwrap/docker sandboxes); `mcp_loader.py` policy validation | **Off** (all 20 servers `enabled: false`) | Fixture-tested: validate_server_policy enforces web_comms gating for n8n; loopback-only sandboxes; SHA-256 integrity checks | 10 test files passed (mcp_loader, mcp_registry_provenance, mcp_dbus_scx_validation, mcp_task_graph, mcp_media_ondemand, mcp_media_validation, mcp_redteam_hardening, mcp_perception_actuation) | Real server binary + sandbox escape test before any default change; n8n requires web_comms=true + net allowlist |
| Tier-2 Actuation (file writes, shell/sandbox, messaging, webhooks, GUI clicks) | STABLE / off-by-default (fail-closed) | `approval.py` (`_trusted_issuer_available()` → False); `approval_broker_daemon.py` (default-off, no `[Install]` section, `--expected-uid` required, socket mode 0600); `router.py` tier2 map; `celina-capabilities.json` tier2 tools | **Off** (trusted issuer unavailable; fail closed) | Fixture-tested 37/37 in prior scoped reports; not rerun in this review | Repository contains a live socket-activation claim dated 2026-12-17; future-dated relative to this review and excluded from evidence. Exact current issuer/broker wiring remains to be confirmed. | Reconcile logs and trace broker client/issuer path; trusted issuer integration + independent security review before any default change |
| Autonomy / Proactive Daemon / Main Brain Escalation | STABLE / off-by-default (observe_only) | `config.py` `AUTONOMY_CFG` (`observe_only: True`); env `CELINA_ESCALATION=none`; `CELINA_EMBODIED` unset; `main_brain.py`, `dispatch.py`, `meta_orchestrator.py` | **Off** (observe_only=True, escalation=none) | Fixture-tested: lifecycle guarantees, fail-closed on worker crash, checkpoint recovery | 10 test files passed (autonomy engine/lifecycle/MCP fail-closed/sandbox, gate47 autonomy dispatch/world gate) | Round 2 P1s from `PHASE1_RUNTIME_COORDINATION_BACKLOG.md` + G4 hardware verification before any default change |

## Installer stages (Tier A baseline) — v2 audit (2026-12-09)

Orchestration (`macubuntu/install.sh`): stages run in glob order from
`stages/*.sh`; `--from/--only/--skip` select by prefix/name;
`PROFILE` defaults to `default-8gb` (`macos-only`/`power-user` also
accepted); `DRY_RUN=1` is exported to stages; **Stage 00 failure always
hard-aborts**; every other stage failure continues when
`CONTINUE_ON_ERROR=true` (the default) and the pipeline exits 1 at the
end listing failed stages with a `--only <nums>` retry hint, or aborts
immediately under `--fail-fast`. Per-toggle defaults live in each stage
and `core/common.sh` `init_defaults` — only the orchestration defaults
above were traced in this pass; individual toggle defaults are
**NOT VERIFIED** here. Runtime availability for every stage remains
NOT VERIFIED (no clean-install evidence on a candidate).

| Stage | Purpose (from stage header) | Notable toggles | Failure behavior |
|---|---|---|---|
| `00-preflight.sh` | Pre-flight introspection & safety gates | `MACUBUNTU_SKIP_GATES` (logged override) | **Hard abort on any failure**, even under `--continue-on-error`; also serves `--locale` audit mode. **Fixture-verified** (`test_phase1_stages_00_99_gates_verify.py`): gates run before `init_runtime_state` (read-only probes only); forced ARCH failure exits 1 before the section/parity/probe blocks with zero mutations; all-gates-skipped pass run shows every override announced on stderr and the real 7-way parity gate passing; fake Python 3.11 fails the PYTHON gate exit 1, and `PYTHON` in `MACUBUNTU_SKIP_GATES` is a logged override that continues |
| `10-base-deps.sh` | Base dependencies, Flathub, extension CLI | `ENABLE_EXPERIMENTAL_UINPUT`, `ENABLE_SCREEN_RECORDER` | Continue-on-error default; exit 1 at end. **Dry-run verified** (`test_phase1_stages_10_20_25_dryrun.py`): apt/flatpak/pipx all echo-only, zero stubs fire, HOME unchanged |
| `20-appearance.sh` | macOS appearance (theme/fonts/blur) | `DISABLE_PER_FRAME_BLUR`, `ENABLE_HIDPI_FONTS`, `ENABLE_SAFARI_FIREFOX`, … | Continue-on-error default. **Dry-run verified**: pinned-repo clones, theme installs, island copy, HiDPI branch all echo-only with zero stubs firing and HOME unchanged (incl. opt-in HiDPI run) |
| `25-desktop-dock.sh` | Desktop extensions, floating dock | `ENABLE_CLIPBOARD_HISTORY`, `ENABLE_DYNAMIC_ISLAND_EXT`, `ENABLE_DESKTOP_ICONS`, … | Continue-on-error default. **Dry-run verified**: extension installs, all `gset` settings, shortcuts, EasyEffects branch echo-only, zero stubs fire, HOME unchanged. Includes a fix: fractional-scaling branch previously ran a real `gsettings get` under dry-run via command substitution — now echo-only |
| `30-input-typography.sh` | Input physics & typography | `ENABLE_EXPERIMENTAL_UINPUT` (experimental gate), `ENABLE_WAYLAND_TEXT_INJECTION` | Continue-on-error default. **Dry-run verified** (`test_phase1_stages_30_33_35_dryrun.py`): gsettings/fonts echo-only; HiDPI merge and uinput/ydotool deploys echo-only when opted in; both gates refuse by default |
| `32-low-latency-kernel.sh` | Low-latency kernel (XanMod/Liquorix) | `ENABLE_LOW_LATENCY_KERNEL` (default **false**, choice `xanmod`), `ENABLE_SCHED_EXT` (default **false** — Ubuntu ships its own scheduler) | Continue-on-error default; kernel/bootloader-class change takes effect only after reboot (stage records a manual reboot step). **Fixture-verified** (`test_phase1_stage32_kernel_dryrun.py`): default posture skips kernel + warns-only on missing sched_ext sysfs; opted-in xanmod dry-run echoes keyring/apt/kernel + scx config writes with zero stubs firing; **liquorix fails closed without dry-run** (no pinned key SHA-256 — exit 1 before any download) and warns-blocked under dry-run; unknown choice exits 1. Secure Boot MOK re-enrollment warning traced. Real kernel install/reboot/VM evidence still NOT VERIFIED — never exercised here |
| `33-preload.sh` | Predictive app preloading | `ENABLE_PRELOAD`, `SKIP_PRELOAD` (incl. known NVMe-transport skip) | Continue-on-error default. **Dry-run verified**: SATA-probe fixture echoes apt+systemctl enable plan with zero stubs firing; opt-out without dry-run skips cleanly. NVMe skip branch is host-probe dependent (probes are read-only) |
| `34-snap-removal.sh` | Replace snaps with native packages | `ENABLE_SNAP_REMOVAL` (default **false** — snapd is Ubuntu's native package format) | Continue-on-error default; destructive-class stage. **Dry-run verified**: fixture dry-run with toggle explicitly opted in fires no mutating stub, HOME byte-identical; opt-out without dry-run also fires no dangerous stub (`test_phase1_destructive_stages_dryrun.py`) |
| `35-memory-zram.sh` | ZRAM swap & VM sysctl tuning | Many (zram, MGLRU, sched-ext, BBR, noatime, fstrim, …) | Continue-on-error default. **Dry-run verified**: zram config, profile sizing, udev rules, authoritative sysctl copy, VM-tuning render, QoS/slice writes, fstrim/systemd-oomd enables, user drop-ins all echo-only with zero stubs firing and HOME unchanged. Noatime/S2IDLE remain default-off (untested real effects, VM-only) |
| `40-continuity-audio.sh` | Continuity & audio hub | `ENABLE_AIRPLAY_VIDEO`/`ENABLE_ANDROID_MIRROR` (default-off per registry), syncthing, universal-control, … | Continue-on-error default. **Dry-run verified** (`test_phase1_stages_40_45_46_dryrun.py`): flatpak/apt installs, autostart, shairport/GSConnect, remote-desktop package set, v4l2loopback copies, mDNS/WirePlumber, UFW LAN rules all echo-only (defaults + all-continuity-toggles-on); zero stubs fire, HOME unchanged. openssl cert-gen/modprobe/ufw-apply paths proven unreachable under dry-run |
| `45-apps-backups-search.sh` | Launcher/Finder tools, backups | `ENABLE_BTRFS_SNAPPER`, `ENABLE_KEEPASSXC`, `ENABLE_DISTROBOX`, … | Continue-on-error default. **Dry-run verified**: launcher/quicklook/backup flatpaks+debs, KeePassXC, Nautilus actions, UNO autostart write, timeshift check, pinned remap clone, search-backend branches all echo-only; Snapper on non-btrfs root is warn-only inactive; zero stubs fire, HOME unchanged |
| `46-browser-tuning.sh` | Firefox performance tuning | `ENABLE_FIREFOX_TUNING`, `ENABLE_CHROME_OZONE_WAYLAND` | Continue-on-error default. **Dry-run verified**: no-profile case skips cleanly (exit 0, manual note); seeded-profile case echoes user.js MACUBUNTU-PERF update, RDD-sandbox guardrail check, Chromium Ozone + VA-API env writes with zero stubs firing and no user.js written; opt-out refuses cleanly |
| `49-cpu-mitigations-off.sh` | Disable Spectre/Meltdown mitigations for speed | `ENABLE_CPU_MITIGATIONS_OFF` (default **false**, opt-in) | Continue-on-error default; security-relevant opt-in. **Dry-run verified**: opted-in dry-run echoes mitigations + update-grub and fires no mutating stub; default-off without dry-run refuses cleanly (`test_phase1_destructive_stages_dryrun.py`). Reversal/reboot semantics still NOT VERIFIED |
| `50-power.sh` | Power management, battery charge limits | `ENABLE_BATTERY_CHARGE_LIMIT`, `ENABLE_SAFE_SLEEP`, `ENABLE_S0IX_SLEEP`, … | Continue-on-error default. **Dry-run verified** (`test_phase1_stages_50_55_61_dryrun.py`): PPD/TLP exclusivity branches, powertop, charge-limit probe echo, VA-API apt+probe echoes, Safe Sleep deploy echo, S0ix + silent-boot opt-ins all echo-only; unknown backend recorded as fail; zero stubs fire, HOME unchanged |
| `55-security-biometrics.sh` | Hardware security, TPM 2.0 advisory | `ENABLE_BIOMETRICS`, `ENABLE_DNS_FILTER`, `ENABLE_PARENTAL_CONTROLS` | Continue-on-error default. **Dry-run verified**: TPM/LUKS advisor inspect-only (never modifies encryption), biometric PAM opt-in echoes apt + pam_unix.so fallback verification, parental/DNS-filter/vault-audit opt-in echoes, AppArmor bwrap deploy echo — all default-off gates refuse cleanly; zero stubs fire |
| `60-extras.sh` | Extras (tiling, flameshot, screen recorder) | `ENABLE_TILING`, `ENABLE_FLAMESHOT`, `ENABLE_MACOS_CMD_KEYS`, … | Continue-on-error default; stage file delegates every mutation to dry-run-aware `common.sh` helpers — **verified**: fixture dry-run with all toggles on fires no stubbed mutating command and leaves HOME byte-identical (`test_phase1_stage60_dryrun.py`) |
| `61-recovery-polish.sh` | Recovery & polish (timeshift, btrfs-only) | `ENABLE_TIMESNAP`, `ENABLE_BTRFS_SNAPPER`, `ENABLE_SELF_HEAL` | Continue-on-error default. **Dry-run verified**: timeshift opt-in skips on non-btrfs root (rsync mode intentionally never enabled) and yields to Snapper when both on; Snapper verification warn-only off-btrfs; sysext status read-only; self-heal opt-in echoes; final polish (fc-cache/desktop-db/ldconfig) proven unreachable under dry-run; zero stubs fire |
| `70-feature-celina.sh` | Built-in Celina AI feature | `ENABLE_CELINA`, `ENABLE_VOICE_PIPELINE_UPGRADE` | Continue-on-error default. **Dry-run verified** (`test_phase1_stage70_celina_dryrun.py`): unconditional `--check-upgrade` proven read-only (exits before staging), slice/XDG-dir/ollama-pull echoes, voice opt-in echoes, standalone installer `--dry-run` really executed with zero stubs firing and HOME byte-identical; `ENABLE_CELINA=false` exits at the top before even the check-upgrade (no runtime state, no installer invocation). Runtime evidence for Celina itself: see Celina rows above |
| `99-verify.sh` | Strict post-install security/OS verification | Mirrors the `ENABLE_*` toggles it verifies | Failure surfaces in pipeline summary/exit 1 under default policy. **Fixture-verified** (non-dry never run in tests): read-only probes only (command/service/file/permission checks, sysctl reads, python unit blocks, /tmp .mubundle self-test); under dry-run it echoes the state.json would-write, suppresses the failure banner, and exits 0 with `[DRY-RUN PREVIEW COMPLETE]` even with required components missing; nonzero exit + `VERIFICATION FAILED` banner exist only in non-dry mode |

Evidence: header/toggle trace of all 19 stage files plus
`install.sh` orchestration (2026-12-09); existing fixture suites
(dry-run zero-side-effects, installer journal, ops safety — Linux
whole-suite runs). Guard: `test_phase1_stage_matrix.py` fails if a
stage file exists that this matrix does not name. Next evidence:
per-toggle defaults audit inside `init_defaults` (now done, below),
clean-install and interrupted-run VM evidence per stage class
(dry-run paths for all 19 stages are
fixture-verified, see their rows; real
kernel/bootloader/hardware effects remain VM-only).

### Toggle defaults (traced 2026-12-09, machine-checked)

Canonical defaults live in `core/common.sh` `init_defaults`
(`${VAR:-default}` idiom) plus `profiles/{8gb,16gb,32gb}.env` for four
profile-dependent toggles. Orchestration defaults:
`PROFILE=default-8gb`, `CONTINUE_ON_ERROR=true`, `DRY_RUN=0`.
Guarded by `test_phase1_toggle_defaults.py` (every line below must
match the code; changing a default must update this block and the
pinned expectations together):

```
ENABLE_ACCESSIBILITY=false
ENABLE_AIRPLAY_VIDEO=false
ENABLE_AMBIENT_LIGHT=false
ENABLE_ANANICY=false
ENABLE_ANDROID_MIRROR=false
ENABLE_BATTERY_CHARGE_LIMIT=false
ENABLE_BIOMETRICS=false
ENABLE_BITEMPORAL_KG=false
ENABLE_BLAST_RADIUS=false
ENABLE_BTRFS_SNAPPER=false
ENABLE_CELINA=true
ENABLE_CELINA_AI_SLICE=true
ENABLE_CELINA_ISLAND_SHELL=true
ENABLE_CELINA_QOS=true
ENABLE_CHROME_OZONE_WAYLAND=false
ENABLE_CLIPBOARD_HISTORY=true
ENABLE_COLOR_PICKER=false
ENABLE_CPU_MITIGATIONS_OFF=false
ENABLE_DESKTOP_ICONS=true
ENABLE_DISTROBOX=false
ENABLE_DNS_CACHE=false
ENABLE_DNS_FILTER=false
ENABLE_DYNAMIC_APPEARANCE=false
ENABLE_DYNAMIC_ISLAND_EXT=false
ENABLE_EASYEFFECTS=false
ENABLE_EPP_DYNAMIC=true
ENABLE_EXPERIMENTAL_UINPUT=false
ENABLE_FIREFOX_TUNING=false
ENABLE_FLATSEAL=true
ENABLE_FSTRIM=false
ENABLE_HIDPI_FONTS=false
ENABLE_JOURNALD_LITE=false
ENABLE_KEEPASSXC=true
ENABLE_LEAN_SERVICES=true
ENABLE_LOW_LATENCY_KERNEL=false
ENABLE_MACOS_CMD_KEYS=false
ENABLE_MCP_GUARD=false
ENABLE_MGLRU=false
ENABLE_MICRO_AFFECT=false
ENABLE_MIMALLOC=false
ENABLE_NATIVE_WAYLAND_BLUR=false
ENABLE_NAUTILUS_QUICK_ACTIONS=true
ENABLE_NET_BBR=false
ENABLE_NOATIME=false
ENABLE_PARENTAL_CONTROLS=false
ENABLE_PERCEPTUAL_CHOREOGRAPHY=true
ENABLE_PERSISTENT_CONTINUITY_CAM=true
ENABLE_PHONE_HFP=false
ENABLE_POWER_CPUFREQ=false
ENABLE_PRELOAD=false
ENABLE_PRO_AUDIO_BLUETOOTH=true
ENABLE_PSD=auto
ENABLE_QUICK_LOOK=true
ENABLE_S0IX_SLEEP=false
ENABLE_S2IDLE=false
ENABLE_SAFARI_FIREFOX=true
ENABLE_SAFE_SLEEP=false
ENABLE_SCHED_EXT=false
ENABLE_SCREEN_RECORDER=false
ENABLE_SELF_HEAL=false
ENABLE_SESSION_RESTORE=false
ENABLE_SHADER_CACHE=false
ENABLE_SILENT_BOOT=false
ENABLE_SNAP_REMOVAL=false
ENABLE_SYNCTHING=false
ENABLE_TILING=false
ENABLE_TIMESNAP=false
ENABLE_TRACKER_CAP=false
ENABLE_TRACKPAD_GESTURES=false
ENABLE_UNIVERSAL_CONTROL=false
ENABLE_VAAPI_GPU_DECODE=false
ENABLE_VAULT_AUDIT=false
ENABLE_VMTOUCH=false
ENABLE_VM_TUNING=false
ENABLE_VOICE_PIPELINE_UPGRADE=false
ENABLE_WAYLAND_FRACTIONAL_SCALING=false
ENABLE_WAYLAND_TEXT_INJECTION=false
ENABLE_WIFI_NO_POWERSAVE=false
PROFILE=default-8gb
CONTINUE_ON_ERROR=true
DRY_RUN=0
```

Profile-dependent toggles (no `common.sh` default; value comes from
`profiles/<tier>.env`): `ENABLE_LADYBUG_GRAPH` (8gb=false, 16gb=true,
32gb=true), `ENABLE_GLINER_SLOTS` (8gb=false, 16gb=true, 32gb=true),
`ENABLE_ASTRA_1FPS_BUFFER` (8gb=false, 16gb=false, 32gb=true),
`ENABLE_LIBKRUN_SANDBOX` (8gb=false, 16gb=true, 32gb=true).
Referenced but never defaulted anywhere (stage-internal state, not
user toggles): `DISABLE_PER_FRAME`, `DISABLE_PER_FRAME_BLUR` (assigned
in stage 20/25 branches), `SKIP_PRELOAD` (assigned in stage 33 NVMe
logic). `ENABLE_FLAMESHOT` defaults inline at its stage-60 use site
(`${ENABLE_FLAMESHOT:-false}`).

## How to maintain this matrix

- Update a row only with traced entry-point/config changes or new evidence;
  record revision + environment for every evidence claim.
- Never raise maturity (→GA/OPTIONAL_GA) or change a default from this
  document alone — that requires the promotion review in `AGENTS.md`.
- When Gear 0 vector rebuild, admission, or installer transactions land,
  update the corresponding rows and link the progress entry.
