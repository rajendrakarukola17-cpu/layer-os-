# Phase 1 continuation: Rayan Connect v1

**Status: proposed / not implemented.** Consolidate suitable existing RayanOS
integrations into a secure, modular cross-device experience; do not create a
separate competing ecosystem or expand the default feature set before safety,
compatibility and release evidence exist. Connect v1 is a proposed milestone,
not an automatic requirement to finish the original Phase 1 safety foundation
or to ship the first production release. Scope and inclusion in any release need
explicit product-owner approval. See the [master plan](RAYANOS_MASTER_IMPLEMENTATION_PLAN.md)
and existing [production gates](../PRODUCTION_READINESS.md).

## Mandatory first step: audit and ownership map

Trace actual installed and runtime behavior, not names alone. Inventory:

- `celina_pkg/continuity.py`, `ios_ancs.py`, `macos_glue.py`, all clipboard
  implementations and callers, LocalSend, GSConnect/KDE Connect, AirPlay audio/
  video, screen and device-mirroring paths; discovery, Bluetooth/Wi-Fi, pairing,
  D-Bus interfaces, systemd units and feature/installer/rollback configuration.
- Existing tests, permissions and approval controls, state locations, caches,
  retained data, external-app processes and Apple protocol research sandbox.
- For every component: owner and entry point; actual capabilities and user flow;
  dependencies, platform and session requirements; install/default/active and
  degraded states; data and trust boundaries; overlap; existing tests; known
  limitations; and evidence-backed reuse/refactor/replace/defer recommendation.
  Never remove components or change defaults merely because they overlap.

Initial source leads—not a full audit: `continuity.py` already offers status,
mirroring and other integration functions, but a complete unified paired-device
session manager has not been established. `tools/clipboard.py` and
`gear0_clipboard.py` both exist; the latter denies history operations while its
trusted broker-owned executor is unavailable. Preserve that denial. The ops
registry's LocalSend entry describes a GUI Flatpak, not a CLI; a programmable
adapter and its pairing/security/transfer capabilities must be verified before
promising automation or resume. Apple's research script labels itself opt-in;
verify actual entry paths rather than assuming isolation proves safety.

### Messaging/clipboard finding and scoped mitigation

Offline fake tests reproduced misleading success responses in the composer and
clipboard tool. After an initial L7-sensitive-directory oversight and reversal,
the user approved a scoped fix, now applied and fixture-tested. It does not
prove actual clipboard state, displayed drafts or delivery; nonempty-message
behavior changes. See the [progress record](../../Work_Notes/PHASE_1_PROGRESS.md)
for the incident, red evidence, test limitations and verification. This is
distinct from remote clipboard synchronization and does not authorize Connect
changes or enabling the currently fail-closed broker seam.

## Proposed architecture and developer contract

After the inventory and threat model, draft
`macubuntu/features/rayan-connect/docs/RAYAN_CONNECT_ARCHITECTURE.md` as a
**proposed** contract, then obtain review before treating it as authoritative.
Define responsibilities that Rayan owns versus delegation to external projects:
identity and user-initiated pairing; discovery; authentication and encrypted
sessions; capability negotiation; transport abstraction; file transfers;
clipboard; notifications; media; screen sharing and input; adapters; platform
compatibility; permission/revocation; privacy; state/data recovery; status;
lifecycle, upgrades and failure behavior. Record actual supported upstream APIs,
versions, licenses and trust semantics. Avoid inventing proprietary Apple
capabilities or claiming a universal protocol is supported.

The user proposed a `RayanConnect` coordinator with discovery, pairing, trusted
devices, capabilities, session creation/disconnect and status methods. Those
are design examples, **not existing APIs**. Evaluate refactoring or adapting
`continuity.py` into a thin coordinator with individually testable adapters;
preserve public interfaces, existing behavior and rollback during migration.
Do not duplicate mature transfer/media implementations without evidence.

## Identity, authorization and storage requirements

- Use reviewed cryptographic protocols and secure key generation/storage,
  explicit user verification against impersonation, replay protection, clear
  trust establishment, key rotation/revocation, device removal and session
  termination. Discovery or a shared LAN is never authentication. Record the
  protocol and dependency versions used; obtain independent security review.
- Pairing is not permission to use every capability. Default deny and grant
  per-device/per-capability access for discovery, send/receive files,
  clipboard, notifications, remote input, screen capture and camera/microphone.
  Scope, expiry, revocation and user-visible indicators must be defined.
  Reuse existing approvals/capability controls **only where** their trusted
  enforcement is actually implemented; if unavailable, remain denied. Do not
  build a parallel bypass or weaken the current fail-closed seams.
- An adapter may launch or expose an external app that has its own pairing and
  authorization; a coordinator or registry cannot automatically impose policy on
  a separate app. Verify effective enforcement and revocation at each data path,
  including direct launches and out-of-band access. If this cannot be enforced,
  disclose the independent trust boundary and leave that capability disabled or
  explicitly separate rather than claiming unified authorization.
- Evaluate a private local SQLite device registry for identity/public keys,
  capabilities, permissions and minimal session/transfer metadata. A suggested
  schema includes devices, keys, capabilities, sessions, permissions and transfer
  jobs, but is not approved or implemented. Define key custody, file ownership,
  least privilege, backups, WAL/SHM, migration, transactional recovery, retention,
  downgrade and user deletion before creating the database. Never store
  clipboard content or notification bodies in the device registry. Do not fold
  it into unrelated existing memory databases or touch live data without review.

## Clipboard and transfer safety

- Design one security-aware local/remote clipboard policy with sync off by
  default, per-device opt-in, visible pause/disable and clear indicators.
  Treat both clipboard reads and writes as sensitive egress/control boundaries.
  Prefer explicit user-selected sharing; no blanket background synchronization.
  Exclude sensitive application/MIME hints and known secret-like content, but
  filters cannot reliably identify every password, OTP, private key or other
  secret. Do not promise perfect detection or use heuristic filtering as the
  authorization boundary. If privacy cannot be assured, keep sync disabled.
  Respect existing broker-denied paths; no clipboard content in logs, registry
  or telemetry by default.
- For file transfers, verify the chosen adapter's actual authentication and
  feature support; define user confirmation, destination/path validation,
  overwrite policy, size limits, partial files, interruption and cleanup.
  Resume is conditional on documented upstream capability and safe validation,
  not a blanket promise. Pairing alone is not automatic permission to receive
  or send files. Test unknown devices, path traversal and malicious files.

## Proposed defaults — review before implementation

| Capability | Proposed initial policy |
| --- | --- |
| Connect core | If approved for installation, inactive until explicit setup; no hidden listener. |
| LAN discovery | Opt-in with visible state and a stop control. |
| Pairing | User initiated and verified; revoke/manage devices explicitly. |
| File send/receive | Available only after verified pairing **and** appropriate permission/confirmation; adapter must enforce the policy. |
| Clipboard | Off until separately enabled per device; explicit sharing preferred. |
| Notifications | Off until permission is granted; minimize metadata and never log message bodies by default. |
| Remote input / screen capture / camera / microphone | Off; separate explicit capability permission and visible active-session control. |
| Apple research | Experimental, isolated and not installed or required by the normal Connect service. |

Update `macubuntu/ops/features.registry.json` and other actual installation/
activation authorities only after audit and review; keep components individually
configurable and preserve current defaults until an approved migration. Registry
entries alone do not enforce runtime policy.

## Staged delivery and acceptance

1. **Foundation:** audit and ownership map; architecture/threat model; design
   coordinator, adapter contracts, registry, permissions and compatibility;
   tests for preserved existing behavior. No network listener or new permission
   is enabled just by documenting the design.
2. **Linux–Android candidate:** only after dependencies and security gates pass,
   implement reviewed pairing/trust management and a verified existing file
   transfer adapter; optional explicit clipboard, media and connection status.
   Validate actual APIs and device support; safe fallback when missing. Ship as
   opt-in beta only after independent review and real-device evidence.
3. **Later platform expansion:** Windows/macOS adapters and iOS-supported APIs,
   notifications, handoff and remote input in individually reviewed increments.
   Publish an evidence-backed compatibility matrix and protocol tests. Keep
   unsupported/proprietary behaviors and Apple research clearly separate.

Required tests: pairing/MITM and unauthorized access; per-capability denial,
revocation and replay; discovery failure; negotiation mismatch; interrupted
transfer, traversal and resume where supported; clipboard consent and sensitive
content cases without claiming perfect detection; reconnection/network changes;
crashes and corrupted registry; absent dependencies; defaults off; install,
upgrade, disable, rollback and data recovery. Include privacy, accessibility,
security review, two-device compatibility and real hardware/network evidence
where applicable. No mock result alone proves cross-device interoperability.

Deliverables: component audit and ownership map; reviewed architecture and
threat model; migration/implementation plan; coordinator/adapters and explicit
permission/state model; appropriately reviewed feature configuration; tests and
operator/integration docs; compatibility matrix; and release-gate evidence tied
to an exact candidate and artifacts. Each is **planned**, not completed.
