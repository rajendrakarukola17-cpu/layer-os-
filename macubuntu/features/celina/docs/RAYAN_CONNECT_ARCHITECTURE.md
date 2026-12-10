# RAYAN Connect Architecture (proposed)

**Status: proposed design — not implemented.** This is a draft contract for a
Rayan Connect v1 coordinator and adapters. It is **not** an existing API, not
an enabled capability, and not a release requirement. It exists to be reviewed
before any implementation. No network listener, pairing, permission, registry
entry, or encrypted session is created by this document.

Cross-device capability is proposed, not mandatory. Whether any Connect
component is required for the first public release is an explicit product-owner
decision; this document does not quietly promote Connect to a default-on
feature.

## 1. Goals and non-goals

### Goals
- Build on existing RayanOS continuity features (device discovery, pairing,
  cross-device) rather than starting a disconnected competing ecosystem.
- Thin coordinator with individually testable adapters for discovery, pairing,
  trusted devices, capabilities, sessions and status.
- Authenticated, user-verified pairing; encryption; per-device/per-capability
  permissions; revocation; privacy; safe storage/recovery.
- Opt-in Linux–Android candidate first (if approved), with verified file-transfer
  integration and explicit permission/confirmation.

### Non-goals (explicitly out of scope for v1)
- A unified cross-device ecosystem that replaces existing integrations.
- Default-on cross-device sync of any kind (clipboard off by default).
- Windows/macOS/iOS expansion in v1 (later, only where supported and tested).
- Apple protocol research as a core dependency (kept experimental and isolated).
- Flawless secret detection, resumable transfers, or LocalSend automation
  without verified supported behavior.
- Any claim that a local registry automatically enforces policy on a separate
  external app with its own security boundary.

## 2. Guiding principles

- **Pairing is not permission to use every capability.** Default deny; grant
  per-device/per-capability access for discovery, send/receive files, clipboard,
  notifications, remote input, screen capture and camera/microphone.
- **Scope, expiry, revocation and user-visible indicators must be defined.**
- **Reuse existing approvals/capability controls only where their trusted
  enforcement is actually implemented; if unavailable, remain denied.** Do not
  build a parallel bypass or weaken the current fail-closed seams.
- **A coordinator or registry cannot automatically impose policy on a separate
  external app.** Verify effective enforcement and revocation at each data path,
  including direct launches and out-of-band access.
- **Clipboard sharing is off by default; separately enabled per device; explicit
  sharing preferred; no blanket background synchronization.**
- **No clipboard content, notification bodies or message contents in logs,
  registry or telemetry by default.**

## 3. Components

### 3.1 RayanConnect coordinator (proposed, does not exist)

A thin coordinator with methods:

- `discover()` — LAN-scoped discovery, opt-in, visible state, stop control.
- `pair(device, user_verify)` — authenticated, user-verified pairing; returns a
  device identity, not blanket authorization.
- `trusted_devices()` — list of paired devices with capabilities and permissions.
- `capabilities(device)` — per-device/per-capability permission set.
- `session_create(device, capability)` — create a scoped session.
- `session_disconnect(session)` — terminate a session.
- `status()` — coordinator and session status.

The coordinator owns pairing/trust/session state. Adapters own transport and
protocol-specific behavior. The coordinator does **not** enforce policy inside
external apps.

### 3.2 Adapters (proposed, individually testable)

Each adapter wraps one existing or new transport:

| Capability | Proposed adapter | Existing lead | Status |
|------------|-----------------|---------------|--------|
| Discovery | LAN discovery adapter | `continuity.py` status + mDNS/Avahi trace | Not implemented |
| Pairing | Pairing adapter (Bluetooth/UDID) | `ios_ancs.py` (iOS ANCS), `macos_glue.py` | Not implemented |
| File transfer | File-transfer adapter | LocalSend Flatpak (registry `airdrop`, GUI not CLI) | Not verified as programmable |
| Clipboard | Clipboard sync adapter | `gear0_clipboard.py` (disabled), `tools/clipboard.py` (broker-gated) | Fail-closed today |
| Notifications | iOS ANCS adapter | `ios_ancs.py` | Real BlueZ D-Bus client, pairing-gated |
| Media / AirPlay | AirPlay adapter | `registry airplay` (default-off), UxPlay/Shairport-Sync | Not verified |
| Screen/device mirroring | Mirroring adapter | `registry iphone-mirror`, scrcpy/libimobiledevice/v4l2loopback | Default-off |
| Remote input | Universal Control adapter | Deskflow (registry), `macos_glue.py` | Not verified |

Adapters are testable in isolation with fake transports; no real devices are
required for unit tests.

### 3.3 Device registry (proposed, not created)

A private local SQLite device registry for identity/public keys, capabilities,
permissions and minimal session/transfer metadata. Suggested schema: devices,
keys, capabilities, sessions, permissions, transfer jobs.

**Not approved or implemented.** Before creating the database, define:
- key custody, file ownership, least privilege, backups, WAL/SHM, migration,
  transactional recovery, retention, downgrade and user deletion.
- Never store clipboard content or notification bodies in the device registry.
- Never fold it into unrelated existing memory databases or touch live data
  without review.

## 4. Identity, authorization and storage

### Pairing and trust
- Discovery or a shared LAN is never authentication.
- Use reviewed cryptographic protocols and secure key generation/storage.
- Explicit user verification against impersonation; replay protection; clear
  trust establishment; key rotation/revocation; device removal and session
  termination.
- Record protocol and dependency versions used; obtain independent security
  review.

### Permissions
- Per-device/per-capability: discovery, send/receive files, clipboard,
  notifications, remote input, screen capture, camera/microphone.
- Scope, expiry, revocation and user-visible indicators defined.
- Reuse existing approval/capability controls only where trusted enforcement is
  actually implemented.

### External apps
- An adapter may launch or expose an external app with its own pairing and
  authorization. The coordinator cannot automatically impose policy on it.
- Verify effective enforcement and revocation at each data path including direct
  launches and out-of-band access. If this cannot be enforced, disclose the
  independent trust boundary and leave the capability disabled or explicitly
  separate.

## 5. Clipboard and transfer safety

### Clipboard
- One security-aware local/remote clipboard policy; sync off by default.
- Per-device opt-in; visible pause/disable; clear indicators.
- Prefer explicit user-selected sharing; no blanket background synchronization.
- Exclude sensitive application/MIME hints and known secret-like content, but
  filters cannot reliably identify every password, OTP, private key or secret.
  Do not promise perfect detection or use heuristic filtering as the
  authorization boundary.
- If privacy cannot be assured, keep sync disabled.
- Respect existing broker-denied paths.

### File transfer
- Verify the chosen adapter's actual authentication and feature support.
- User confirmation; destination/path validation; overwrite policy; size limits;
  partial files; interruption and cleanup.
- Resume is conditional on documented upstream capability and safe validation,
  not a blanket promise.
- Pairing alone is not automatic permission to receive or send files.
- Test unknown devices, path traversal and malicious files.

## 6. Proposed defaults (review before implementation)

| Capability | Proposed initial policy |
|------------|------------------------|
| Connect core | If approved for installation, inactive until explicit setup; no hidden listener. |
| LAN discovery | Opt-in with visible state and a stop control. |
| Pairing | User initiated and verified; revoke/manage devices explicitly. |
| File send/receive | Only after verified pairing **and** appropriate permission/confirmation; adapter enforces policy. |
| Clipboard | Off until separately enabled per device; explicit sharing preferred. |
| Notifications | Off until permission granted; minimize metadata; never log message bodies by default. |
| Remote input / screen capture / camera / microphone | Off; separate explicit capability permission and visible active-session control. |
| Apple research | Experimental, isolated; not installed or required by the normal Connect service. |

Update `macubuntu/ops/features.registry.json` and other actual installation/
activation authorities only after audit and review. Keep components individually
configurable; preserve current defaults until an approved migration. Registry
entries alone do not enforce runtime policy.

## 7. Threat model (proposed)

### Threat actors
- Local untrusted process on the same host.
- Paired but compromised device.
- Attacker on the same LAN (discovery spoofing).
- Malicious file transferred over Connect.

### Assets
- Device identities and public keys.
- Pairing/bonding state.
- Per-device/per-capability permissions and sessions.
- Clipboard and notification payloads in transit.
- Transfer files and partial-transfer state.

### Threats and mitigations

| Threat | Mitigation (proposed) |
|--------|----------------------|
| Discovery spoofing on LAN | LAN-scoped, opt-in discovery; no discovery without explicit user enablement; stop control. |
| Impersonation during pairing | Authenticated, user-verified pairing (e.g. numeric comparison or QR); no silent pairing. |
| Replay of session messages | Per-session nonces/timestamps; replay protection in the session protocol. |
| Compromised paired device | Per-capability permissions; revocation; device removal; sessions scoped and time-bounded. |
| Unauthorized clipboard sync | Clipboard off by default; per-device opt-in; explicit sharing; no background sync. |
| Malicious transferred file | Destination/path validation; size limits; scan for traversal; test unknown/malicious files; resume only with documented validation. |
| Notification/clipboard leakage to logs | Never log message bodies; no clipboard/notification content in registry or telemetry by default. |
| External-app policy bypass | Do not assume local registry enforces external-app policy; verify at each data path; disable if unenforceable. |
| Persistent device tracking | Device removal and session termination; key rotation/revocation; retention limits. |

### Residual risks (acknowledged)
- Secret detection on clipboard content is imperfect; do not promise perfect
  detection.
- Resumable transfers are not promised without verifying the adapter's
  supported interface.
- LocalSend automation/resume not promised; the registry entry describes a GUI
  Flatpak, not a verified programmable adapter.
- A local registry cannot enforce policy inside an external app with its own
  security boundary.

## 8. Staged delivery

1. **Foundation:** this architecture + threat model reviewed; coordinator and
   adapter contracts designed; tests for preserved existing behavior (continuity
   status, clipboard denial, ANCS pairing gate). No listener or new permission
   enabled by documenting the design.
2. **Linux–Android candidate (only after dependencies and security gates pass):**
   reviewed pairing/trust management + one verified existing file-transfer
   adapter; optional explicit clipboard/media/connection status; opt-in beta
   only after independent review and real-device evidence.
3. **Later platform expansion:** Windows/macOS adapters and iOS-supported APIs,
   notifications, handoff and remote input in individually reviewed increments.
   Publish an evidence-backed compatibility matrix and protocol tests. Keep
   unsupported/proprietary behaviors and Apple research clearly separate.

## 9. Required tests (proposed)

Pairing/MITM and unauthorized access; per-capability denial, revocation and
replay; discovery failure; negotiation mismatch; interrupted transfer, traversal
and resume where supported; clipboard consent and sensitive-content cases
(without claiming perfect detection); reconnection/network changes; crashes and
corrupted registry; absent dependencies; defaults off; install/upgrade/disable/
rollback and data recovery. Privacy, accessibility, security review, two-device
compatibility and real hardware/network evidence where applicable. No mock
result alone proves cross-device interoperability.

## 10. Relationship to Phase 1 gates

Connect is proposed workstream H in `RAYANOS_MASTER_IMPLEMENTATION_PLAN.md`.
It is not an automatic Phase 1 or first-release blocker. Relevant gates (as
applicable): G02–G07, G09–G12, G14–G15. None may be claimed on the strength of
this document.
