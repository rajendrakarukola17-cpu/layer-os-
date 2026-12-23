# CELINA Runtime Coordination Contract (proposed)

**Status: proposed design — not implemented, not enforced.** This document
describes the intended coordination contract between Gear 0, Gear 0.5, the Main
Brain and specialist models. It is **not** a model catalog, and it does not
change any production behavior. Where a clause says "actual" it describes code
that exists today; where it says "target" it describes a requirement that has
not yet been implemented or verified. Phase 1 remains NO-GO; no gate passes on
this document alone.

## 1. Purpose

Gear 0, Gear 0.5, the Main Brain and specialists must cooperate as one
resource-aware system instead of acting as competing, independent loaders.
This contract specifies:

- who owns model loading, readiness, residency and cleanup (one lifecycle
  owner, not several);
- how the router selects a tier and how the lifecycle owner decides whether a
  requested model can safely run;
- what statuses are truthful (file present ≠ loaded ≠ ready ≠ successful
  inference);
- what happens on failure, cleanup uncertainty, crash and low memory.

Preserve a lightweight deterministic fallback and lazy startup. Do not
automatically load all models at login.

## 2. Implemented facts vs. targets

| Area | Implemented today (actual) | Target (not yet enforced) |
|------|---------------------------|---------------------------|
| Router entry | `CelinaRouter.ask()` → `_run_inner` → tiers | Same entry, but tier choice governed by contract |
| Gear 0 | Deterministic lexical/hash fallback; embed/rerank report `fallback`; ONNX disabled | Same; tokenizer contract verified against reference vectors |
| Gear 0.5 worker | `gear05._llama_generate`: owned per-request server, strict identity, confirmed cleanup, disk-backed latch | Same contract extended to smolLM/micro/mirage workers |
| Gear 0.5 probe | `router.execute_gear05()` is read-only, **not wired into `_run_inner`** | Wired into `_run_inner` as a tier with end-to-end tests |
| Main Brain | `main_brain.py` resident/sleep/wake per dispatch 8 GB rule | Same, plus measured RAM admission (snapshots not reservations) |
| Specialists | `dispatch.py`: per-specialist `LlamaServer`, `start_ready`/`unload`, `can_retry_main_brain` | Cleanup routed through `_confirm_cleanup` + latch (see Task 1 commit) |
| Lifecycle owner | None consolidated — `gear05.py`, `gear0_5_smolLM.py`, `gear0_5_micro.py`, `gear0_5_1_mirage.py` each own their own lifecycle | One reviewed lifecycle owner for all model loading |
| Model manifest | Multiple catalogs (`models.yaml`, `gear05.WORKER_MODELS`, `download_models.MANIFEST`, `model_selector`, `model_router.MODEL_TIERS`) — no single source of truth | One authoritative manifest; unknown/unverified digests refused at load |

## 3. Tiers and routing

### Tier 0 — Gear 0 (decision/retrieval)
- Always available; deterministic emergency path.
- No blanket load of all models at startup.
- Status reports `fallback` when no neural artifact is available; never presents
  synthetic input as valid neural inference.

### Tier 0.5 — short-task worker
- Entry: `router.execute_gear05()` (read-only probe today).
- Role candidates (proposals, **not verified** availability/quality/license):
  - Qwen3.5-0.8B — general short tasks
  - BotPsy-0.8B — validated tool generation
  - SmolLM2-135M — cleanup only if it beats deterministic cleanup
  - LFM2.5-1.2B — on-demand reasoning retry (never auto-selected)
- Residency: `keep_alive: 0` in `gear05.WORKER_MODELS`; owned per-request process
  terminated after each answer. Warm reuse and `keep_alive > 0` were intentionally
  removed.
- Shapes served: `single_tool`, `short_gen`, `extract`, `translate_short`.
- Confidence threshold `0.80`; below it, a heavier gear is used, not a wrong fast
  answer.

### Tier 1 — Main Brain + specialists
- Main Brain: `qwen3.5-9b` (8 GB), `qwen3.5-9b-q6_k` (16 GB), `qwen3.5-32b` (32 GB).
- Specialists from `models.yaml`/`specialist_registry.py` (20 execution + 9
  cognition entries; cognition entries have `model_path=""` and are excluded
  from `dispatch.select_specialist()`'s default model-backed pool).
- Specialist selection in `dispatch.py`: model present, RAM floor, conflict
  check, 8 GB sleep rule, `can_retry_main_brain` on cleanup failure.

### Escalation
- Router default is `CELINA_ESCALATION=none`. The ordinary `main_brain` and
  `orchestrator` modes run only after Tier 1, Tier 2, and Tier 3 all decline;
  `main_brain_preempt` is a separate explicit opt-in before Tier 1.
- `orchestrator` is implemented opt-in wiring, not default-enabled: it calls
  `MetaOrchestrator.orchestrate()` and passes the specialist dispatcher. The
  orchestrator directly uses cognition modules; that does not mean the
  empty-`model_path` cognition registry entries are standalone model targets.
  Real model, hardware, and lifecycle acceptance remains unverified.
- `router._model_retry_blocked()`: `cleanup_uncertain is True` blocks retry on
  its own, even without the no-retry flag. Ordinary unavailability still falls
  through.
- Escalation never invents text; on failure returns `error` naming the cause.

## 4. Lifecycle ownership (target)

**There is currently no single lifecycle owner.** This contract requires one:

1. Owns loading, readiness, residency, eviction, process health, concurrency,
   request leases and recovery.
2. Every active loading path uses the reviewed owner or is explicitly blocked.
3. Serializes or coordinates model requests against actual host/device budgets
   (measured peak weights, KV cache, buffers, tokenizer, CPU/GPU, fragmentation,
   OS/desktop, other services). A free-memory snapshot is **not** a reservation.
4. Defines `always_hot`, `warm_window`, `on_demand` and `never_auto_load`
   residency, including idle expiration, measured reservation, failure/restart
   behavior.
5. Failed cleanup must not authorize competing loads; cleanup uncertainty
   persists beyond a single response (disk-backed latch + operator CLI).
6. Never sends prompts to, signals, or kills an unverified external server.
   Endpoint-to-child binding is assertion-only today (basename/path match) and
   must be strengthened with a mechanism supported by the pinned server before
   production use.

## 5. Status model (truthful health)

Distinct and never conflated:

- `file_valid` — artifact exists on disk and passes format/hash check
- `runtime_available` — a server binary/backend can be started
- `server_ready` — owned process running and answering health
- `model_loaded` — served-model identity confirmed to match the requested file
- `inference_success` — a completion was actually produced

Report selected / resident / loaded separately, not merely file presence.
Explicit `unknown` / `degraded` / `error` states with observed time and source.
Never treat a sleep acknowledgment as a memory measurement; never treat a
running process as proof that memory was reclaimed.

Diagnostics are privacy-safe and distinguish fixture / simulated / real-hardware
evidence. Do not invoke inference as a side effect of ordinary status inspection
without explicit authorization for live probing.

## 6. Resource admission

- Decisions use measured peak host/device memory, not declared model size or a
  free-RAM snapshot.
- Validated safety margins and coordinated reservations; 8/16/32 GB tier policies
  are hypotheses pending measured evidence.
- Low RAM, cancellation, crash/restart, process death, missing or unsupported
  models: refuse or safely fall back when facts are unknown.
- Do not break Phase 1 writer/admission or user-data safeguards.

## 7. Security and privacy boundaries

- Tool execution remains subject to existing validation and approvals; the
  lifecycle contract is not permission to bypass tool authorization or privacy
  controls.
- Approval/broker seams remain fail-closed when unavailable; do not flip them to
  pass a demo.
- Model download requires trusted digest + license (G07); 32 proposed entries
  are BLOCKED with null hashes. No artifact with an unknown digest or unverified
  license is loaded.
- Clipboard read/write and egress are sensitive boundaries; default deny, per
  device/per capability.

## 8. Failure and recovery

- Failed start, chat, identity check, exception and concurrency: cleanup always
  attempted; unconfirmed cleanup → `cleanup_uncertain=True`,
  `can_retry_main_brain=False`, model latched until operator verification.
- Crash/restart: process exit is distinct from observed host/GPU memory release;
  do not equate one with the other.
- Main Brain sleep/wake preserves multi-turn context; do not sleep the Main Brain
  to reclaim RAM when context is at stake (fall back to Main Brain instead).
- Rollback compatibility: existing vector stores unversioned; no migration or
  reindex without an approved backup/rebuild/rollback plan.

## 9. Migration and rollback

- Do not create a competing model catalog. Any canonical manifest must be wired
  into loading/health/download consumers before it is meaningful.
- Legacy stores preserved; distinct `memory.db` stores never assumed equivalent.
- In-place restore/migration disabled by design pending admission-coordinated
  protocol.
- Rollback for the Gear 0 decode fix (commit `80bda68`): revert `gear0.py` +
  delete `test_phase1_gear0_decode_fix.py`; stored rows valid under both
  versions.

## 10. Required tests before model or routing changes ship

- Isolated red-to-green tests for startup races, wrong/unknown/ambiguous
  identity, absent/false/throwing cleanup, request failures, concurrency and
  every fallback boundary.
- Fixture tests with fake servers only (no real `llama-server`/`.gguf` in this
  checkout); real pinned-runtime evidence on authorized hardware is a separate
  gate.
- Tests that prevent competing configuration authorities while allowing the
  runtime to observe actual server identity, health and loaded state.
- Verify artifact bytes against trusted digests rather than trusting a manifest
  label alone.

## 11. Completion criteria

Reviewed ownership and one active selector/lifecycle path; model identity and
status consistency; explicit degraded behavior; real inference correctness and
quality evidence; resource and race/failure tests; 8/16/32 GB hardware results;
rollback compatibility; security review; release-gate evidence on an exact
candidate. Merely passing mocked tests or creating this contract is
**insufficient**. Phase 1 and overall production readiness remain incomplete /
NO-GO.
