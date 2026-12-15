# Phase 2 — Rayan Connect trace: verification pass vs HEAD (read-only, 2026-12-10)

Status: **read-only verification trace — no code changed, no devices,
network, pairing, or services exercised.** Method: re-check the
in-tree audit (`macubuntu/features/celina/docs/PHASE1_RAYAN_CONNECT_AUDIT.md`)
against current working-tree source (HEAD `228ec26` at writing;
traced files unchanged since `80bda68` — intervening commits touched
only `dispatch.py`, `gear0_5_smolLM.py`, tests, and docs, verified
via `git diff --name-only 80bda68..HEAD`) by static reading plus a
scripted inventory. This pass confirms or corrects that audit; it
does not repeat it line-by-line. Coverage is partial (see Limits).

## Headline (scoped)

- **No unified Rayan Connect exists.** Grep for `RayanConnect` /
  `rayan_connect` / `rayan-connect` across `celina_pkg/**/*.py`
  returns **zero** code hits. The coordinator in
  `RAYAN_CONNECT_ARCHITECTURE.md` is a proposed design ("does not
  exist", its §3.1), and the backlog
  (`docs/PHASE1_RAYAN_CONNECT_BACKLOG.md`) still reads
  *proposed / not implemented*. Note one path drift: the backlog
  proposes the architecture at `macubuntu/features/rayan-connect/docs/…`;
  the actual draft lives at
  `macubuntu/features/celina/docs/RAYAN_CONNECT_ARCHITECTURE.md`.
- **Constituent integrations are real but separate, mostly
  status-only or fail-closed.** Nothing in this pass found pairing,
  encrypted sessions, a device registry DB, per-capability grants,
  or revocation implemented. (Negative claim scoped to grep +
  inspected files; see Limits.)
- **Clipboard/media executors remain fail-closed** (re-verified, below).
  This preserves the backlog requirement; do not weaken it.

## Verification vs the in-tree Phase 1 audit

| Component | Audit claim | HEAD re-verification |
|---|---|---|
| `continuity.py` (619 lines) | Read-only status matrix; no pairing/sessions/transfer | **Confirmed with nuance.** `get_continuity_status` (33+) only probes: `shutil.which`, `adb devices` via `command_runner` (39), systemd-user unit state via `celina_hardware` (65-69). Separate mutators exist — `launch_android_mirror` (189), `control_airplay_mirror` (231), `mount_ios_device` (381), `start_ios_continuity_camera` (435), sidecar/notification responders (~478-606) — each calls `approval.request_bound_approval` (7 call sites in file), so via `approval.py` they deny today (issuer unavailable; see P2-05 trace). Per-function pre-approval effects (device probes, mount attempts) were **not** deep-traced here: UNKNOWN. |
| `ios_ancs.py` (977 lines) | Spec-compliant BlueZ D-Bus ANCS client; user BT pairing + “Share System Notifications”; bodies never persisted, OTP redacted | **Inventory-consistent, partially sampled.** Classes `IOSAncsBridge`, `ANCSEndpoint`, assemblers and funcs `discover_ancs_endpoints`, `start_ios_bridge`, `perform_ios_notification_action` present; 1 subprocess site, 0 `run_command`, 0 approval calls. Full protocol/lifecycle reading not repeated this pass — treat audit's detail as prior-trace evidence, re-audit before any reuse decision. |
| `macos_glue.py` (608 lines) | Local GNOME polish (DND/focus, workspace memory, Finder tags in SQLite, Cmd→Ctrl); no cross-device protocol | **Confirmed by inventory.** Classes present (`FocusModeController`, `WorkspaceMemoryManager`, `FinderTagStore`, …). It is desktop-local glue, not a Connect transport. |
| `gear0_clipboard.py` (148 lines) | Disabled; raises `PermissionError` without trusted broker executor | **Re-verified.** `_broker_owned_clipboard_executor_available()` literal `return False` (46-48); `_init_clipboard` early-returns (53-54); `clipboard_add` raises `PermissionError` (79-80); history/paste paths guarded (95, 105). |
| `tools/clipboard.py` (74 lines) | All ops gated on broker-owned system executor | **Re-verified.** `get_clipboard` (22), `get_highlighted_text` (33), `set_clipboard` (50), `set_timer` (65) each return `_system_executor_denied()` when unavailable; that predicate is literal-False (`tools/process.py:107-109`, verified in P2-05). `wl-paste`/`wl-copy` reachable only past the guard — unreachable today. |
| `gear0_media.py` (195 lines) | *(not in audit inventory)* | **Newly inventoried here.** Same fail-closed pattern: `_broker_owned_media_executor_available()` literal False (45-47); `_mpris_command` denies before `playerctl` (52-53); volume paths guarded (92, 118). |
| `tools/media.py` (274 lines) | *(audit silent)* | `control_media` exists with **zero** `request_bound_approval` in-file (scripted inventory) — upstream gating UNKNOWN (carried on the P2-05 UNKNOWN list; do not assume a bypass or assume safety). |
| LocalSend | Registry GUI Flatpak, not CLI; programmability unverified | **Confirmed.** Registry `airdrop` (features.registry.json:46-66): Flatpak `org.localsend.localsend_app`, no `enable_flag`/`default_enabled`, notes state GUI announces on UDP 53317, no `localsend` command. No automation/resume claim is supportable. |
| AirPlay | Default-off; shairport on, uxplay on-demand | **Confirmed.** Registry `airplay` (67-105): `default_enabled: "false"`, `ENABLE_AIRPLAY_VIDEO`; `shairport-sync-user` enable:true, `uxplay-user` enable:false with on-demand note; apt supply caveat + pinned source-build pointer recorded in notes. |
| Mirroring | Default-off registry entry | **Confirmed entry exists** (`iphone-mirror`, registry:106+, scrcpy + libimobiledevice + ifuse + v4l2loopback). Defaults beyond line 114 not re-read this pass — UNKNOWN here. |
| Stage 40 wiring | Dry-run fixture-verified only | **Consistent.** `macubuntu/stages/40-continuity-audio.sh` references localsend/gsconnect/syncthing/scrcpy/uxplay/shairport/deskflow/weylus (scripted string counts). Recorded stage tests prove dry-run echo behavior only — no device/app was exercised. |

External-tool string footprint in `celina_pkg` (scripted): concentrated
in `continuity.py` (scrcpy 14, uxplay 29, weylus 25, adb 10,
libimobiledevice/idevice 5+5, shairport 7, gsconnect 6, localsend 5,
deskflow 5, syncthing 4); `adb` also appears in `autonomy/*`,
`memory_mcp_server.py`, `artemis_bridge.py`, `dbus_service.py`
(gating status UNKNOWN — P2-05 inventory carries these files).
`tools/router.py` and `os_events.py` reference several of the same
tools (tool maps / default-app handling) — sampled only.

## Tests found (glob, this pass)

`test_phase1_compose_clipboard_truth.py` (composer/clipboard
truthfulness — explicitly not delivery proof),
`test_gate47_direct_clipboard_guard.py`,
`test_gate47_direct_media_guard.py`,
`test_mcp_media_ondemand.py`. **No** pairing, transport, transfer,
ANCS-session, or real-device tests were found by name. Fixture/guard
tests prove denial/truthfulness properties of local code paths;
they prove nothing about cross-device interoperability.

## Limits of this trace (UNKNOWN, not negative proof)

- Static reading at HEAD only; no device, emulator, BT/Wi-Fi LAN,
  Flatpak app, or external service was exercised. Runtime defaults
  on a real install (what Stage 40 + registry actually leave
  running) are **UNKNOWN** without a VM/device run.
- `ios_ancs.py`, `macos_glue.py`, `mcp_dbus_desktop.py` (330 lines,
  5 subprocess sites, 0 approval calls — on the P2-05 UNKNOWN list),
  and the `tools/router.py`/`os_events.py` tool-map entries were
  inventoried/sampled, not fully traced. Their gating and side
  effects are UNKNOWN.
- LocalSend/KDE-Connect(GSConnect)/Syncthing/Deskflow/Weylus actual
  APIs, pairing flows, and policy enforcement inside the external
  apps were not verified; per backlog, a local registry could not
  impose policy on those apps even if one existed.
- “Zero hits” claims are grep-scoped to `celina_pkg/**/*.py` for the
  stated symbols; dynamically constructed names or non-Python
  surfaces (GNOME extension JS, units, stage scripts beyond string
  counts) were not exhaustively audited.

## What a first approved increment could be (decisions needed)

Per backlog staged delivery, step 1 is documentation/design, no
listener: (1) finish this ownership map with real-environment
inventory (VM/devices — held, Q8/Q9); (2) threat model for pairing/
discovery/clipboard/notifications/remote-input; (3) reviewed
adapter contracts (status-only continuity adapter first is lowest
risk, since `get_continuity_status` is already read-only);
(4) only then an opt-in Linux–Android candidate with a *verified*
transfer adapter. Owner decisions required before any build:
scope/release inclusion, threat-model approver, device-lab/VM
availability, and whether clipboard/media executors stay
broker-blocked (recommended: yes, until P2-05 wiring exists).
**Nothing here authorizes implementation; this trace changes no code.**
