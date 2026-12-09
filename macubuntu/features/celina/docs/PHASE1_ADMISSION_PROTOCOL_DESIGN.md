# Proposed maintenance admission barrier — research model only

**Status: not implemented as a barrier, not approved for deployment, not a
procedure.** The existing launcher and writer gate do not provide this
barrier. No change in this note enables a real upgrade, restore, migration
or service operation. The separate `maintenance_simulator` still has the
stop-before-lock and unlock-before-restart races described in
`PHASE1_MAINTENANCE_SIMULATION.md`.

**Prototype update (2026-12-09):** `celina_pkg/admission_gate.py` implements
the state machine below as a default-off, single-process prototype —
enrollment, token admission, controller-claimed close, drain-gated
(fictional) exclusion, maintenance completion, verified reopen, review
state, and a checksummed JSON label record that recovers fail-closed
(non-OPEN → REVIEW; other-boot or tampered records refused). It is not
imported by any runtime path. Its process-local lock provides **no**
cross-process atomicity, its exclusion is a label rather than the real
install/writer flocks, and `verified` is a caller oracle — see the module
docstring. Tests: `test_phase1_admission_gate_prototype.py` (10 tests).

**Cross-process prototype V2 (2026-12-09):** `admission_gate_xproc.py`
(`SharedAdmissionGate`) keeps the same state machine but stores record /
participants / active tokens in files under one root, with every
operation under an exclusive flock so check-and-register is atomic across
cooperating processes. Construction resumes the durable state as-is
(a participant joining during a live CLOSING sees CLOSING and is denied;
REVIEW is an explicit controller action). Killed holders leak tokens
until the claimed controller calls `prune_stale` (pid-liveness check;
PID-reuse caveat in the module docstring). Controller ownership records
the claimant pid: a dead controller in OPEN state can be taken over via
`claim_controller`, while a dead controller mid-close requires
`recover_controller`, which lands fail-closed in REVIEW (never resumes
an interrupted close, never reopens implicitly); a live recorded pid
blocks both takeover and recovery. Still not wired into runtime paths;
no real install/writer flock ordering, oracle verify, or pre-import
enrollment. Tests: `test_phase1_admission_xproc_prototype.py`
(real subprocesses: cross-process denial + drain, killed-holder prune,
restart resume, controller-kill recovery to REVIEW, dead-controller
OPEN takeover).

**Lock ordering (prototype, 2026-12-09):** `maintenance_exclusion()`
holds the real flocks in the only supported order — short-lived
admission record lock (check only, always released) → install lock
(`release_switch._install_lock`, nonblocking) → writer maintenance
lease (exclusive, nonblocking) — releasing in reverse on exit. Busy
writer lease unwinds the install lock; busy install lock never touches
the writer lease; re-entry raises from the nonblocking install flock
with the outer hold intact. Gate roots for the two flocks are the
gate root, so production wiring must reconcile them with the
installer's actual root. The state check and lock acquisition are not
one atomic cross-process step; making them atomic (or proving the
window safe under single-controller claim) is required before any
production use. **Update (2026-12-09):** atomicity is now implemented
in the prototype — the admission flock is held across check +
install/writer acquisition and released before the maintenance body
runs — proven by fault injection (a maintenance process paused
inside acquisition blocks a concurrent `enter_review` from another
process until acquisition completes). Remaining before production
use: root reconciliation with the real installer root, launcher
shared-lock interaction during controlled restart, and wiring
approval. **Controller-death update (2026-12-09):** killing the
controller process mid-maintenance and mid-acquisition (real
subprocesses, SIGKILL) is covered: OS flock release frees both real
locks, a new controller recovers fail-closed to REVIEW via
`recover_controller` (live pid blocks recovery/takeover), and a fresh
gate-serialized publish then succeeds under the new controller. Note
the admission flock itself blocks gate construction/refresh while a
holder is paused inside acquisition — callers must not construct a
gate mid-acquisition from another process expecting a snapshot. **Update (2026-12-09):** root reconciliation is implemented
in the prototype — `SharedAdmissionGate(..., expected_install_root=...)`
refuses construction unless the gate root resolves to the same
existing absolute non-symlink directory the installer uses (mismatch,
symlink, or relative expected roots are refused). Launcher interaction
is pinned by test: a shared install-lock holder (the launched-service
lifetime pattern) blocks exclusive maintenance acquisition until it
exits (the drain dependency), and after maintenance releases its
flocks a shared restart-style lock can be taken while the gate is
still EXCLUSION with ordinary admissions denied until verified
reopen. Selective-restart *authorization* (who may restart, anti-replay)
remains undesigned. **Update (2026-12-09):** a prototype authorization
mechanism now exists in the xproc module — after maintenance completes,
the claimed controller issues single-use tokens bound to service +
generation + boot + expiry (only SHA-256 hashes persist in
`restart_tokens.json`); the restarted service redeems its token at
startup (`consume_restart_token`, recording its pid), wrong-service /
expired / replayed / unknown tokens are refused, and
`verify_and_reopen` is blocked while any token is outstanding until
consumed or controller-revoked via `revoke_restart_token`. Remaining
production gaps: protected token delivery channel to the service
manager, binding consumption to the *actual* designated service
process/launcher (currently: whoever presents the token and names the
service), and health evidence beyond the oracle flag.
The inventory it would need to enroll is in
`PHASE1_ADMISSION_ENROLLMENT_CRASH.md` (machine-checked by
`test_phase1_writer_inventory.py`).

## Problem and proposed direction

Stopping services before taking the install lock leaves a window in which a
new process can start. Holding the exclusive install lock during restart is
also incompatible with the current launcher, which requests a shared install
lock. Releasing it before restart permits unrelated starts. The writer gate is
separate and has incomplete participation. A free lock is not proof of
quiescence.

One direction to investigate is a **separate admission barrier**, distinct
from the install and writer leases. Its essential rule would be: ordinary
participants must be admitted before they can open protected resources, and
closing admission must be serialized with every such admission. An admitted
participant that won the race must remain accounted for until all its access
and children have ended. After closure, new ordinary admissions must be denied,
even while exclusive install/writer locks are released for a carefully
controlled restart. This is a design target, not a property of today's code.

Conceptual sequence, assuming these difficult properties have actually been
implemented and verified:

1. An authoritative controller captures the intended service/trigger state
   and closes ordinary admissions at a linearization point. It prevents or
   neutralizes relevant triggers and requests existing participants to drain.
   A racing participant must either register before closure and be drained, or
   be denied before it opens protected resources. Closure is not a service
   stop, and obtaining an incomplete list is not evidence of completeness.
2. Only after verified drain, obtain install then writer exclusion. If either
   cannot be obtained, enter manual review; no maintenance may run. The test
   model represents each lock as an ideal Boolean, not a real flock.
3. Perform a separately reviewed maintenance transaction while both exclusions
   hold. A failure may have partially changed data; remain closed for manual
   review rather than assume rollback is safe.
4. After the transaction, release writer then install exclusion **while the
   separate admission barrier remains closed**. Permit only the designated
   services to start through a special, authenticated, narrowly scoped
   restart path. They must be accounted for like all other participants. Do
   not restart triggers before service restoration has been verified.
5. Check appropriate service health and data compatibility, then reopen normal
   admission and restore the intended triggers. A failure or uncertain result
   requires manual review. Reopening is itself a concurrency boundary: normal
   work can start immediately, even before triggers are resumed.

This sketch is intentionally incomplete: for example, the model's `verify`
checks only that two fictional labels are present, **not** real health or data
compatibility, and it treats the originally active set as fixed. The ordering
is not an implementation specification or authorization.

## What the finite tests actually check

`tests/test_phase1_admission_model.py` contains the entire toy model. It has one
controller, two fictional jobs and two fictional designated services; it
explores all event interleavings reachable in that finite model, deduplicating
identical states. The current exploration visits **110 states and 397 enabled
transitions**. In this simplified system it checks that ordinary admissions
are denied while the barrier is closed; already admitted jobs drain before
fictional lock acquisition; work only occurs with both locks and no active
participant; locks are released in reverse order; restart exceptions are limited
to the two designated services; reopening needs a scripted presence check; and
failure/crash enters review rather than reopening. A separate test illustrates
an unmodelled launch inserted after the existing simulator's fictional unlock.

The test **assumes**, rather than implements or establishes: atomic admission
versus closure; a complete enrolled population; exclusive ownership of the
model locks; reliable observation of active labels; immediate trigger blocking;
unforgeable, non-replayable controlled starts; and a closed barrier surviving
controller failure. It does not model a real systemd manager, fork/exec,
filesystem durability, locks held by surviving children, identity or PID reuse,
multiple controllers, clock/timeouts, liveness/fairness, stale or forged tokens,
service health, file writes, data consistency or reboot. Its crash event is an
ideal transition to closed review, not evidence a real crash is handled.
Running this finite test is not model checking of the actual software.

A follow-up source-level enrollment map and an abstract crash-persistence
experiment are in `PHASE1_ADMISSION_ENROLLMENT_CRASH.md`. They identify entry
points and demonstrate stale-record and pre-commit counterexamples; they do not
implement enrollment or real crash recovery.

## Work required before an implementation can be proposed

- Complete the installation-specific inventory: every service, timer/socket,
  D-Bus or other activator, CLI, direct database user, pip/update path, child,
  detached process, override, old binary and external reader/writer. Determine
  what cannot be controlled. A bypass invalidates the main assumption.
- Define a stable shared identity/root and trusted controller. Specify a real
  cross-process atomic admission/closure protocol, including a registration
  handshake that completes **before** resource access and races correctly with
  closure; distinguish ordinary service processes from child work. Do not rely
  on a check-then-lock or a caller-provided assertion.
- Specify lock ordering and ownership, all failure unwinds, and how
  `release_prepare`/`release_switch` and the installer avoid recursively
  reacquiring an already-held install lock. Existing `.install.lock` and
  `.writers.lock` do not enforce the new admission rule. Prevent lockfile/root
  replacement, identity mismatches and unsupported filesystem semantics.
- Design selective restart authorization, lifetimes and replay/fencing
  protections; ensure restart processes and children join the same accounting
  domain before access. A simple environment variable or claimed identity is
  not an adequate security boundary. Decide how service manager retries and
  failed or unobservable stops behave.
- Design durable state, atomic publication/fsync, controller death, reboot,
  uncertain transactions and split-brain recovery. An in-memory closed flag
  disappears on crash; a stale persisted open flag can permit unsafe access.
  Recovery must fail closed on uncertainty, without assuming old-code rollback
  is safe after a data migration. Plan operator diagnostics and availability.
- Independently validate the design, then test real contention, admission races,
  direct and old callers, inherited descriptors, child survival, timers/sockets,
  service failures and process death in a disposable VM on supported filesystems.
  Power loss, data/schema compatibility and full recovery require separate
  validation. None has been done by these tests.
