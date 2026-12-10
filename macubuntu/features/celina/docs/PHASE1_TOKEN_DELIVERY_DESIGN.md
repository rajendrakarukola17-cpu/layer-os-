# Phase 1 — Restart-token delivery & binding design (Q5, DESIGN ONLY)

Status: **design only — no code changed.** Approval given: Q5=A (design
now, implementation later, separately approved). Prototype surface:
`celina_pkg/admission_gate_xproc.py` selective-restart tokens
(single-use, bound to service + generation + boot_id + expiry; only
hashes persisted; reopen gated on outstanding tokens; revoke path
implemented and fixture-tested). This doc designs how a token *secret*
reaches the service process it authorizes, and how presentation is
bound so a token cannot be replayed by the wrong service, generation,
or boot.

## Token lifecycle assumed (already prototyped)

1. Controller (maintenance holder) issues tokens for the services it
   is about to restart, each bound to `(service, generation, boot_id,
   expiry)`; secrets are random, persisted only as hashes.
2. Each service, when it next starts (or when signaled it may restart),
   must *present* its token secret to the gate; the gate hashes and
   matches, consumes single-use, checks generation/boot/expiry, and
   only then allows reopen/`admit` success paths to proceed.
3. Unconsumed/expired tokens block reopen (fail-closed) until revoked
   by the controller after operator confirmation.

The open design problem is step 2's first half: **secret transport**
from gate/controller to the exact service process, with sender and
receiver authentication, without widening trust beyond the service's
own uid boundary.

## Options considered

### A. File inbox under the runtime dir (recommended for user services)

- Controller writes one file per token:
  `$XDG_RUNTIME_DIR/celina/restart-tokens/<service>.token`
  (dir 0700 owned by the service uid; file 0600, `O_NOFOLLOW`,
  create-exclusive), containing `{secret, service, generation,
  boot_id, expiry}` JSON. Only the hash is in gate state; the file is
  the sole secret copy outside the controller.
- The service (same uid for user services) reads its own file at
  startup, presents, and unlinks it. Wrong-uid readers get EACCES from
  the filesystem — authentication is the kernel's, no new IPC surface.
- System services (different/root uid) cannot use this directly: they
  need option B's broker or a root-owned inbox dir per service
  (`/run/celina/restart-tokens/<service>.token`, 0700 root) written by
  the polkit-guarded helper pattern already in-tree
  (`macubuntu-remove-helper` precedent).
- Risks: same-uid process theft within the window (accepted — same
  trust boundary as the session; mitigated by single-use + short
  expiry + boot/generation binding); stale files after crash
  (boot_id check at presentation makes pre-reboot files inert;
  controller prunes by expiry).

### B. D-Bus delivery via the existing broker pattern

- Extend `dbus_service`/approval-broker style endpoint
  `org.macubuntu.Celina.IssueRestartToken(service)` → broker verifies
  caller via `GetConnectionUnixUser` (existing pattern,
  `dbus_service.py`) + service identity, then hands the secret over
  the session bus to the *already-running* service, or stages it via
  systemd `LoadCredential=` for the next start.
- Pros: explicit peer authentication, no filesystem secrets at rest.
  Cons: chicken-and-egg for services that must present *before* they
  can answer D-Bus; broker becomes a permanent trusted deputy (new
  attack surface); systemd credential staging is a second mechanism
  to maintain. Rejected as primary; viable fallback for system
  services without a root inbox.

### C. Environment/argv injection by the restarter

- The controller restarts services itself (`systemctl restart` via
  sudo/polkit) with the secret in env/argv. Rejected: argv/env leak to
  `/proc`, and the controller must not gain blanket restart rights
  over arbitrary services — that widens exactly the privilege the
  gate exists to narrow.

## Binding rules (apply under A or B)

- **Service:** token's service must equal the presenting unit name
  (gate-side check; file named by service is only a hint).
- **Generation:** installing a new generation revokes outstanding
  tokens for prior generations (`revoke` path exists); presentation
  against a stale generation fails closed.
- **Boot:** `boot_id` (`/proc/sys/kernel/random/boot_id`) must match
  the gate's current boot; pre-reboot tokens and files are inert.
- **Expiry:** short (design default 120 s from issue; controller may
  reissue). Expired ⇒ refuse + prune.
- **Single-use:** consumed atomically under the gate flock (existing
  prototype semantics); replay after consumption fails closed.
- **Presentation channel:** for user services, file read + gate-local
  `consume()` call in-process is insufficient across processes — the
  service must call the gate through its shared record files under
  the admission flock (the xproc prototype's existing mechanism);
  the file inbox is *transport only*, never the authority.

## Implementation outline (separate approval required)

1. `restart_token_inbox.py` (new, unprotected): write/read/unlink
   helpers for option A paths (user + root inbox), `O_NOFOLLOW`,
   ownership/mode assertions, boot matching.
2. Gate changes: `issue_token` returns secret to controller-local
   caller only; `consume_token(service, secret)` single-use check
   (prototype has the state machine; API shape review needed).
3. Consumer integration per service (dbus_service/os_events first):
   on startup, if inbox file for own unit exists → consume → proceed;
   if gate requires token and none/invalid → fail closed with
   structured log (never infinite retry).
4. Polkit helper for system-service inbox writes (new action under
   the existing `org.macubuntu.center.policy` pattern; decision
   recorded, default deny).
5. Tests: cross-process fixture (controller subprocess issues,
   service subprocess consumes; replay, wrong-service, wrong-boot,
   expired, wrong-generation all refuse; symlink inbox refused;
   mode assertions). VM steps V6 in `PHASE1_VM_EVIDENCE_PLAN.md`
   remain the real-systemd proof.

## Explicitly not in this design

Any implementation, any service restart performed by Celina code, any
change to protected files, any new privileged helper binary. Q4
(admission production wiring) stays deferred per user decision.
