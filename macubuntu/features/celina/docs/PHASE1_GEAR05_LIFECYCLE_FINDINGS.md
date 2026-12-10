# Phase 1 — Gear 0.5 lifecycle investigation (partially implemented)

Status: **partially fixed at fixture level; not release evidence**. The
owned-per-request design below was subsequently implemented for
`gear05._llama_generate` (used by `execute_short`'s default generator and
`retry_reasoning`): always `start_ready()` an owned server, require
`running()`, require served-model identity to match, chat once, always
`unload()` and require exactly `True`; unconfirmed cleanup discards the
answer and reports `cleanup_uncertain`/`can_retry_main_brain=False`.
`router._model_retry_blocked` also blocks on `cleanup_uncertain` alone.
Still open: endpoint-to-child binding is only a basename/path assertion (no
cryptographic proof), other `_run_inner` micro/smolLM paths are
untouched, and no real pinned server/hardware evidence exists. A
disk-backed cleanup latch was subsequently added (survives restart;
`python3 -m celina_pkg gear05-latch` is the operator recovery surface —
procedure at the end of this document). Warm reuse
of a pre-existing endpoint and `keep_alive>0`-keeps-process behavior were
intentionally removed; servers reporting no model identity are refused.
Investigation used source inspection and fake objects; no server, model,
user state, or hardware was exercised. The checkout is dirty; base HEAD is
`cbcac8341e8e0b751087ee135ec37735e6c4942b`, not a release identity. See the
newest entry in `Work_Notes/PHASE_1_PROGRESS.md` for test evidence.

## What was observed

- `_llama_generate` uses a healthy endpoint on port 8081 without asking what it
  serves. For a cold endpoint it calls `wake`; for `keep_alive=0` it calls
  `unload` only if present, suppresses exceptions, and ignores its return. It
  does not cleanup that instance when `keep_alive` is absent or positive. A
  fake server reproduced wrong-model acceptance and suppressed cleanup failure;
  it did not establish any real process was affected or memory leaked.
- `LlamaServer.load` owns only its `Popen` child and checks whether a port is
  already in use before spawning. `unload` addresses the child tracked by that
  particular instance; it does not establish that an externally running server
  stopped. A port check and later spawn are not atomic; endpoint replies plus a
  live child do **not** by themselves prove the replies came from that child.
  `ready_for` may fall back to health if identity is missing, and `_same_model`
  compares case-insensitive basenames/suffixes rather than artifact digests.
  `served_model` is an endpoint assertion, not cryptographic model identity;
  JSON duplicate-key ambiguity and multi-model response handling also need a
  defined policy. This is source analysis, not a demonstrated port-race exploit.
- `router.execute_gear05` exposes the separate `gear05.execute_short` probe;
  reviewed `_run_inner` paths also have separate micro/smolLM handling. Do not
  assume every router Gear 0.5 path uses that probe. `router.escalate` accepts an
  optional previous response. Before the subsequent routing increment, an
  isolated mock supplying proposed `cleanup_uncertain` and
  `can_retry_main_brain=False` metadata still reached dispatch. Gear 0.5 does
  not currently emit those fields. The router now honors the explicit no-retry
  field at its `escalate` entry, but that alone does not fix Gear 0.5 cleanup.
  The full call graph, external callers and exception/fallback paths need review.

## Evidence and scope of red tests

- [Initial fake-only red log](../../../../../Work_Notes/phase1-gear05-lifecycle-red.log):
  **14 failed, 1 passed, 3 disabled-plugin configuration warnings**. Tests
  proposed always starting an owned per-request server, checking identity,
  requiring cleanup for all residency options, and explicit cleanup-failure
  metadata. These are candidate requirements, not current API guarantees or an
  approved residency design. Port conflict is simulated; it is not an ownership
  proof. A passing fake test would not resolve a real binding race.
- [Hypothetical fallback red log](../../../../../Work_Notes/phase1-gear05-escalation-proposed-red.log):
  **1 failed, 3 disabled-plugin configuration warnings**, with all escalation
  collaborators stubbed. [Proposed tests](../../../../../Work_Notes/phase1-gear05-lifecycle-proposed-red.py)
  remain outside the project suite because they encode a design not yet chosen.
- Original [fake probe](../../../../../Work_Notes/rayanos-gear05-lifecycle-probe.py)
  and [log](../../../../../Work_Notes/rayanos-gear05-lifecycle-probe.log) are more
  direct observations of current behavior.

## Subsequent narrow routing increment

A separate fake-specialist test reproduced a concrete same-turn issue: dispatch
returned `can_retry_main_brain=False` after an unconfirmed unload, but preempt
routing discarded the signal and invoked a fake Tier 1. `router.escalate` and
`MetaOrchestrator` now carry the explicit no-retry field in failure metadata;
preempt and last-resort helpers show a safety-blocked reply rather than fall
through on that field. `escalate` also refuses an incoming previous response
with that explicit field. Ordinary unavailable-model fallthrough remains.

The focused routing tests passed **12**; the selected combined suite passed
**336, 1 skipped, 5 deselected, 3 warnings**. The skip was an opt-in real-model
case; five socket-dependent tests were run separately with the port allocator
stubbed (**5 passed, 3 warnings**). These tests use fake subprocesses and do
not prove endpoint ownership or memory release. Neither persistent/cross-request
uncertainty nor every exception, tier or external caller is guarded. Gear 0.5
still does not detect or report its own cleanup failure; its lifecycle remains
unfixed. See [progress](../../../../../Work_Notes/PHASE_1_PROGRESS.md) and
[combined log](../../../../../Work_Notes/phase1-cleanup-ram-combined-final.log).

## Required design before implementing a fix

1. Specify one lifecycle owner, request concurrency and whether shared or warm
   workers remain supported. Distinguish a process spawned by this manager from
   an existing listener. Never send prompts to, signal, or kill an unverified
   external server. Address pre-bind/spawn races and endpoint-to-child binding
   with a mechanism actually supported by the pinned server (for example,
   authenticated child-specific IPC or safe inherited listening FD if available);
   an ephemeral port or a process-liveness check alone is not proof. Verify
   platform support instead of assuming either mechanism works.
2. Define identity at the intended assurance level: model filename/alias is not
   artifact identity. Pin and verify artifacts separately, require unambiguous
   responses where applicable, and test actual server `/props` and `/v1/models`
   schemas. Refuse unknown/mismatched identity; allow for compatibility impact
   on servers that report no identity.
3. Define cleanup for failed start, chat, identity checks, exceptions and
   concurrency; never treat absent/false/exceptional cleanup as confirmation.
   Ownership and child exit are distinct from observed host/GPU memory release.
   If cleanup is uncertain, maintain the uncertainty beyond a single response:
   later requests and retries need a shared, recoverable state and must not
   assume capacity is available. Decide safe recovery and operator visibility.
4. Trace all routes and external callers, including `execute_short`,
   `retry_reasoning`, `execute_gear05`, `escalate`, orchestrator and other
   tier paths. Specify structured failure/uncertainty propagation and enforce
   it before *any* subsequent model dispatch or fallback; handle exceptions
   without discarding uncertainty. Do not conflate ordinary model unavailability
   with uncertain worker cleanup.
5. Add isolated red-to-green tests for startup races, wrong/unknown/ambiguous
   identity, absent/false/throwing cleanup, request failures, concurrency and
   every fallback boundary. Update existing chat-only doubles intentionally;
   preserve tests of payload forwarding. Then separately test the exact pinned
   runtime on authorized disposable hardware, without claiming observed process
   exit is proof of device-memory release.

The Gear 0.5 worker itself has not been changed. The narrow same-turn routing
increment above is not a lifecycle implementation. No real server was started
or stopped, and no commit or protected-file change was made in this increment.
Production remains **NO-GO**.

## Subsequent owned-per-request increment

`gear05._llama_generate` was changed to the design in "Required design"
items 1–4 as far as the current `LlamaServer` API allows, and the proposed
red tests were adopted as `macubuntu/tests/test_phase1_gear05_lifecycle.py`
(initially 19 failed, 2 passed). `execute_short` and `retry_reasoning` now
translate `CleanupUnconfirmed` into an empty failure carrying
`cleanup_uncertain=True` and `can_retry_main_brain=False`.
`router._model_retry_blocked` treats `cleanup_uncertain is True` as blocking
even without the no-retry flag. A cleanup latch was then added:
unconfirmed cleanup latches the model path so later requests fail closed
without starting a server until the latch is cleared after operator
verification. It was originally process-lifetime only (restart cleared
it, with the port-check backstop above); it is now also persisted to
`gear05_latch.json` (atomic replace; a corrupt file fails closed with a
block-everything sentinel until an operator quarantines it), so the
latch survives restart and a separate operator CLI process sees/clears
the same set the daemon enforces — every check re-reads the file.
Endpoint-to-child binding remains an
assertion, not proof, and real pinned-runtime verification is still
outstanding. Production remains **NO-GO**.

## Subsequent strict-identity increment

`LlamaServer.served_model_strict()` now parses identity strictly
(duplicate JSON keys rejected, conflicting identity fields refused,
multi-entry `/v1/models` refused as ambiguous) and Gear 0.5 prefers
it over the lenient `served_model()` when available; the lenient
method remains unchanged for compatibility callers, with its
last-wins/first-wins behaviour pinned by characterization tests
(`test_phase1_llama_strict_identity.py`). This removes ambiguity
*within* an endpoint response; it does not bind the endpoint to the
owned child (a swapped or lying endpoint can still assert the right
name), so endpoint-to-child binding remains open as above. Local
artifact check (2026-12-10): the checkout contains no `llama-server`
binary and no `.gguf` model anywhere (`models/` holds only pins/docs),
so no real-server binding experiment can run here; it stays blocked on
supply-chain pinning (G07: 32/32 BLOCKED, null hashes) plus authorized
hardware, not on fixture ingenuity.

## Operator recovery procedure (latch CLI)

When `gear05_status()` shows `cleanup_latched`, recovery is a manual
operator procedure using the latch CLI — it never signals any process
and deliberately has no raw-clear subcommand:

1. `python3 -m celina_pkg gear05-latch status` — JSON with latched
   models, the persistent record path, and corrupt flag (exit 0 clean,
   1 latched, 2 corrupt). The same file is what the running daemon
   enforces, so recovering here unblocks it without a restart.
2. Stop the corresponding worker yourself (service manager/operator
   action outside this code) and confirm which worker you stopped.
3. `gear05-latch check <model> --port <n>` must report the worker port
   silent (explicit refusal, or repeated loopback timeouts — some
   stacks drop SYNs to closed loopback ports; a listening socket always
   completes a loopback handshake promptly). A still-responding port
   or a non-loopback timeout is treated as *not stopped*.
4. `gear05-latch recover <model> --verified-stopped --port <n>`
   re-checks port silence and only then clears that model's latch;
   without the explicit verification flag, or while the port still
   responds, recovery refuses (exit 2/1) and the latch remains.

If `status` reports the latch file corrupt (Gear 0.5 fails closed for
every model), inspect the file, then
`gear05-latch reset-corrupt --verified-inspection` quarantines it to a
`.corrupt-<epoch>` backup and clears the block. In-process callers keep
`recover_latched_worker()` / `clear_cleanup_latch()` (trusted code
only; the raw clear is not exposed on the CLI).

Port silence proves no listener, not process identity — step 2’s
operator confirmation is what binds the check to the right worker.
