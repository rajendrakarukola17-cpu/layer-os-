# Phase 1 — Rayan Connect initial audit and ownership map (findings)

**Status:** proposed / not implemented; read-only source audit only.
Evidence level: PROTOTYPE (static source trace; no real devices, no pairing,
no network, no encrypted sessions).

## Purpose

Mandatory first step per the Rayan Connect backlog: audit actual installed and
runtime behavior of the existing continuity/clipboard/cross-device components,
produce an ownership map, and record reuse/refactor/replace/defer
recommendations. No new listener, pairing, permission, or registry change is
made or proposed here. `RAYAN_CONNECT_ARCHITECTURE.md` (a proposed contract)
comes only after this inventory + threat model + review.

## Component inventory

| Component | File | What it actually does | Entry point / authority | Default / active state | Trust boundary | Evidence |
|---|---|---|---|---|---|---|
| Cross-platform continuity status | `celina_pkg/continuity.py` | Read-only status matrix: Android (scrcpy+adb), AirPlay video/audio (UxPlay/Shairport-Sync), Syncthing E2EE, LocalSend/Deskflow Flatpaks. Checks `shutil.which()` binary presence + systemd user unit state via `celina_hardware`. No pairing, no sessions, no data transfer. | `get_continuity_status()`; imports `approval, automation, command_runner, config, ios_ancs` | Informational only; not a session manager | Reads binaries/unit state; no clipboard/notification bodies | Source trace only |
| iOS ANCS bridge | `celina_pkg/ios_ancs.py` | Real spec-compliant BlueZ D-Bus GATT client for Apple ANCS v1.0. Discovers paired BLE devices exposing `ANCS_SERVICE_UUID`; event-driven via BlueZ `PropertiesChanged`; decodes 8-byte packets; redacts 2FA/OTP codes from banners; never persists iOS notification bodies. Requires user to pair iPhone via Bluetooth + enable "Share System Notifications". | BlueZ D-Bus (`org.bluez`, `GattCharacteristic1`); `config` | Not auto-enabled; requires explicit iOS pairing + settings | D-Bus system bus; BLE device trust is the user's Bluetooth pairing | Source trace only |
| macOS muscle-memory glue | `celina_pkg/macos_glue.py` | GNOME DND/focus filtering, workspace spatial memory, Finder tags (xattrs + SQLite `finder_tags.db` fallback), terminal keyboard context (Cmd→Ctrl). Linux-side polish, no cross-device protocol. | `FocusModeController`, `WorkspaceMemoryManager`, `FinderTagStore`, `TerminalKeyboardContext`; `config` | Local desktop only | SQLite `finder_tags.db` under `C/finder_tags.db` | Source trace only |
| Clipboard history (Gear 0) | `celina_pkg/gear0_clipboard.py` | **Explicitly disabled**: `_broker_owned_clipboard_executor_available()` returns `False`; `_init_clipboard()` returns early; `clipboard_add()` raises `PermissionError` ("trusted broker-owned clipboard executor is unavailable"). Password-manager app filtering + sensitive MIME hints. | `clipboard_add()` / history at `~/.local/share/celina/gear0_clipboard_history.txt` (max 50) | **Off** (no trusted executor) | Clipboard content never stored while broker absent | Source trace + code |
| Clipboard/timer tools | `celina_pkg/tools/clipboard.py` | `get_clipboard()`/`get_highlighted_text()` via `wl-paste`; `set_clipboard()` via `wl-copy`; `set_timer()` via `memory.get_db()`. All gated on `_broker_owned_system_executor_available()` → `_system_executor_denied()` when unavailable. | `celina_pkg.tools.clipboard`; re-exported from `tools/__init__.py` | Fail-closed (denied when broker executor unavailable) | Wayland clipboard (wl-clipboard); memory DB reminders | Source trace + code |
| LocalSend (airdrop registry) | `macubuntu/ops/features.registry.json` | Registry entry `airdrop` describes GUI Flatpak `org.localsend.localsend_app` — **not a CLI/programmable adapter**. No pairing/security/transfer capability verified. | Ops registry (selection-driven, no `enable_flag`/`default_enabled`) | Installed only if selected; not default-on via flag | Transfer automation NOT VERIFIED | Registry trace only (backlog §Mandatory first step) |
| AirPlay receiver | `macubuntu/ops/features.registry.json` | Registry `airplay` (`default_enabled: false`, `ENABLE_AIRPLAY_VIDEO`); `shairport-sync-user` (enable) + `uxplay-user` (disabled in registry units). | Ops registry + systemd user units | **Off** | Missing binaries fail install check | Registry trace only |
| Device mirroring (iPhone/Android) | `macubuntu/ops/features.registry.json` | Registry `iphone-mirror` (`default_enabled: false`, `ENABLE_ANDROID_MIRROR`); scrcpy/libimobiledevice/v4l2loopback; checks `/dev/video10`. | Ops registry | **Off** | Fails closed when device/kernel pieces missing | Registry trace only |

## Key findings

1. **No unified RayanConnect coordinator exists.** `continuity.py` is a read-only
   status/dashboard aggregator (binary presence + systemd unit state), not a
   paired-device session manager. The backlog confirms: *"a complete unified
   paired-device session manager has not been established"* and *"the proposed
   RayanConnect coordinator API explicitly does not exist"*.

2. **Clipboard is fail-closed.** Both `gear0_clipboard.py` (raises
   `PermissionError` without trusted broker executor) and
   `tools/clipboard.py` (returns `_system_executor_denied()`) deny clipboard
   operations when the broker-owned executor is unavailable. This preserves the
   backlog's requirement: *"Preserve that denial"* and *"no clipboard content in
   logs, registry or telemetry by default"*. The recent messaging/clipboard
   truthfulness fix (fixture-tested) is distinct from remote clipboard sync and
   does not authorize Connect changes.

3. **iOS ANCS is real code but gated behind explicit user pairing.** `ios_ancs.py`
   is a spec-compliant BlueZ D-Bus ANCS client, but it only activates after the
   user pairs the iPhone via Bluetooth and enables "Share System Notifications".
   Notification bodies are never persisted; 2FA/OTP codes are redacted from
   banners by default. This is device-trust via Bluetooth pairing, not a
   RayanConnect pairing scheme.

4. **LocalSend is a registry entry, not a verified adapter.** The ops registry's
   `airdrop` entry describes a GUI Flatpak, not a CLI. *"a programmable adapter
   and its pairing/security/transfer capabilities must be verified before
   promising automation or resume"* (backlog). No LocalSend automation or resume
   is claimed here.

5. **AirPlay / mirroring are default-off registry entries.** `airplay` and
   `iphone-mirror` are `default_enabled: false`; missing binaries fail install
   checks. No real display/audio device validation has been performed.

6. **No pairing, encryption, device registry, per-capability permissions, or
   revocation exist.** These are all proposed backlog requirements, not
   implemented. Per the backlog: pairing is not blanket authorization; default
   deny; per-device/per-capability access; no local registry can automatically
   enforce policy on a separate external app.

## Reuse / refactor / replace / defer recommendations (analysis only)

| Component | Recommendation | Rationale |
|---|---|---|
| `continuity.py` | Reuse as a read-only status source for a future Connect coordinator (if approved) | Already aggregates binary/unit status; adds no pairing/session logic |
| `ios_ancs.py` | Reuse as an iOS notifications adapter candidate (if Connect approved) | Real ANCS client; but requires separate device trust + pairing design |
| `gear0_clipboard.py` | Keep disabled (fail-closed) | Explicitly pending brokered secret handling; do not enable |
| `tools/clipboard.py` | Keep fail-closed on broker executor | Denies when no trusted executor; safe default |
| LocalSend / AirPlay / mirroring registry entries | Keep default-off; verify before any default change | Not programmable/verified; real-device evidence missing |
| Unified `RayanConnect` coordinator | Defer to approved Connect milestone; draft `RAYAN_CONNECT_ARCHITECTURE.md` after this inventory + threat model + review | Does not exist; not an automatic Phase 1 requirement |

## Boundaries preserved (per backlog + hard rules)

- No network listener, new permission, pairing, or encrypted session is enabled by documenting this design.
- No clipboard content in logs, registry, or telemetry by default.
- Clipboard sharing (if ever considered) would be off by default, per-device opt-in, explicit sharing preferred — no blanket background synchronization.
- Apple protocol research stays experimental and isolated; no unsupported proprietary Apple features claimed.
- No default-enabled cross-device capability; registry entries alone do not enforce runtime policy.

## Next steps (require owner decisions)

1. Complete the UNKNOWN-inventory deep dive (full D-Bus surface beyond `ask_prompt`; `tools/system.py`/`writing_tools.py`/`turbo_mode.py` gating; direct-call reachability past `execute_tool`) — P2-05.
2. Threat model + `RAYAN_CONNECT_ARCHITECTURE.md` draft (proposed, review before authoritative).
3. Owner decision on whether Connect v1 (Linux–Android candidate) is in scope for any release; if so, reviewed pairing/trust + verified file-transfer adapter, opt-in beta only after independent review and real-device evidence.
