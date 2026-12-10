# Phase 1 — Gear 0.5 worker selection and residency semantics (findings)

**Status:** analysis only; no production code changed. Evidence level: PROTOTYPE
(static source trace; no real models, no llama-server, no hardware).

## Purpose

Trace the actual Gear 0.5 callers and distinguish which of
`gear05.py`, `gear0_5_smolLM.py`, `gear0_5_micro.py`,
`gear0_5_1_mirage.py` and `shortcuts/gear05_router.py` are production,
fallback, experimental, test-only or unused. Consolidation to one
production worker-selection decision and one lifecycle owner is the
backlog item; this doc records the current state as a basis for it.

## Worker inventory

| Module | Role | Lifecycle owner | Cleanup confirmed? | Latched on failure? | Callers (production paths) |
|---|---|---|---|---|---|
| `gear05.py` | Short-task worker (Qwen3.5-0.8B / BotPsy / SmolLM2 / LFM2.5 via owned per-request `llama-server`) | `_llama_generate` → owned `start_ready()`/`running()`/`served_model_strict()`/`chat()`/`unload()` | Yes (`_confirm_cleanup` requires `unload()` returns exactly `True`) | Yes (disk-backed `gear05_latch.json`, `"*"` corrupt sentinel) | `router.execute_gear05()` (read-only probe — NOT wired into `_run_inner`), `router.gear05_status()`, `router._model_retry_blocked` |
| `gear0_5_smolLM.py` | SmolLM2 free-text via llama.cpp Python bindings (~100-200 MB RAM) | `gear0_5_smolLM.gear0_5_smolLM_generate()` (own bindings, independent of `_llama_generate`) | No (own `llama.cpp` lifecycle; not routed through `_confirm_cleanup`) | Respects `gear05.cleanup_uncertain_models()` before dispatch (router line ~3213) but does not itself latch | `router._tier0_5_smollm_generate()` (only when Tier 1 unavailable or effective_tier==0.5; never preempts Tier 1 in auto mode) |
| `gear0_5_micro.py` | Intent classification (FastText default, or smolLM) → Gear 0 executes OS action deterministically | `Gear05MicroRouter` (own model/bindings; classifier, not answerer) | N/A (no generative model load in this path) | N/A | `router._tier0_5_micro_classify()` → `router._execute_gear05_intent()` (Gear 0 handlers). Backend via `config.GEAR0_5_BACKEND` (fasttext/smollm/none/auto, default auto→fasttext). |
| `gear0_5_1_mirage.py` | Mirage VLM (22 MB CPU vision perception, cactus-compute) | `get_gear051_mirage()` singleton | N/A (vision perception, separate) | N/A | `turbo_mode.py` (~line 140), `tools/vision.py` (~line 120). Optional; opt-in telemetry locked down (`CACTUS_TELEMETRY=0`, `DO_NOT_TRACK=1`). |
| `shortcuts/gear05_router.py` | Shortcut router: Gear 0 exact match + Model2Vec semantic + slot extraction | `route()` → `RouteDecision` (no generative model load) | N/A | N/A | Shortcuts subsystem (separate from Celina model worker; reuses the "gear05" name but is not a model-loading path) |

## Residency / worker-selection semantics observed

1. **`gear05.py` is the only module with the confirmed-cleanup + disk-backed-latch contract.** `_llama_generate` starts an owned per-request server, verifies served-model identity (`served_model_strict`), chats once, and always `unload()`s requiring exactly `True`. Unconfirmed cleanup raises `CleanupUnconfirmed`, discards the answer, and latches the model path so later `execute_short`/`retry_reasoning`/`_llama_generate` calls fail closed without starting a server.

2. **`execute_gear05()` (gear05.py worker) is a read-only probe, not wired into the main routing path.** `router.py` §Agent 3 states: *"`execute_gear05()` is a read-only probe the router may call... Wiring it into `_run_inner` would change routing behaviour in a commit that has no tests covering that behaviour end to end."* The main path uses `_tier0_5_micro_classify` and `_tier0_5_smollm_generate` instead.

3. **`_tier0_5_smollm_generate()` respects the gear05 cleanup latch** (router line ~3213: `if _gear05.cleanup_uncertain_models(): return blocked`), but the smolLM module's own model lifecycle (`llama.cpp` Python bindings) is independent of gear05's `_confirm_cleanup`. It does not latch itself on unconfirmed cleanup.

4. **`_tier0_5_micro_classify()` does not consult the gear05 cleanup latch.** It classifies intent and, if confident, calls `_execute_gear05_intent()` which runs Gear 0 OS-action handlers deterministically. This is a classifier→executor flow, not a generative model load, so the cleanup latch is less directly applicable — but the inconsistency is worth noting for consolidation.

5. **Worker selection is backend-configured (`config.GEAR0_5_BACKEND`)**, with `auto` → `fasttext`. The proposed worker roles (Qwen3.5-0.8B general, BotPsy tool generation, SmolLM2 cleanup-if-better-than-deterministic, LFM2.5 on-demand reasoning retry) are **proposals, not verified availability/quality/license** — blocked on G07 supply-chain pinning (32/32 BLOCKED, null hashes; no `.gguf` or `llama-server` binary in the checkout).

## Consistency gap

There is no single lifecycle owner across Gear 0.5 workers:
- `gear05.py`: confirmed cleanup + latch + strict identity.
- `gear0_5_smolLM.py`: independent `llama.cpp` lifecycle; reads but does not contribute to the gear05 latch.
- `gear0_5_micro.py` / `gear0_5_1_mirage.py` / `shortcuts/gear05_router.py`: separate lifecycles, no cleanup/latch contract.

Consolidation to one production worker-selection decision and one lifecycle owner (backlog item 2) should preserve each module's required behavior, label experiments, and prevent silent competition — without downloading unverified models or changing storage schema.

## Related evidence

- `PHASE1_GEAR05_LIFECYCLE_FINDINGS.md` — gear05 `_llama_generate` design, strict identity, latch, operator CLI (`gear05-latch`).
- `test_phase1_gear05_lifecycle.py`, `test_phase1_gear05_latch_cli.py`, `test_phase1_llama_strict_identity.py` — fixture tests for gear05 (fake servers only).
- `dispatch.py` — specialist path now latches on unconfirmed cleanup (Task 1, commit `0d9d2bd`); specialist path is separate from Gear 0.5 worker selection.
