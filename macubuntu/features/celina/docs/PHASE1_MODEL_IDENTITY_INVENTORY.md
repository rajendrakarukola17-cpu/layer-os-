# Phase 1 — Canonical model identity inventory (findings)

**Status:** analysis only; no production code changed, no new catalog created.
Evidence level: PROTOTYPE (static source trace; no real models/hardware).

## Purpose

Inventory actual model selectors and authorities before any migration to a
canonical model identity/manifest. Backlog item 3 proposes a versioned
`features/celina/models/runtime_manifest.yaml` as one authoritative runtime
catalog, but explicitly warns against creating a second competing source of
truth that no production consumer enforces. This doc records the current
fragmented state as the basis for that decision.

## Model catalogs found (none is authoritative)

| Source | File | Entries | Format | Notes |
|---|---|---|---|---|
| Specialist registry + YAML | `models/models.yaml` + `celina_pkg/specialist_registry.py` | 20 execution specialists + 3 main-brain tiers (8/16/32 GB) + 9 cognition entries (model_path="") | YAML + hardcoded fallback (`_HARDCODED_SPECIALISTS`, `_DEFAULT_MAIN_BRAIN`) | Validated on load (duplicate-key rejection, symmetric conflicts, field schema). `reload_registry()` falls back to hardcoded defaults if YAML missing/invalid. |
| Gear 0.5 workers | `celina_pkg/gear05.py` (`WORKER_MODELS`) | 4: qwen3.5-0.8b-q5_k_m.gguf (general), botpsy-0.8b-q4_k_m.gguf (tools), smollm2-135m-q4_k_m.gguf (cleanup), lfm2.5-1.2b-thinking-q4_k_m.gguf (reasoning, on-demand only) | Python dict | `keep_alive: 0` for all. lfm2.5 has `shapes: set()` (never auto-selected). Filenames differ from registry style (e.g. `smollm2-135m` vs registry's `smollm-135m` naming). |
| Download manifest | `celina_pkg/download_models.py` (`MANIFEST`) | ~35 models with huggingface/GitHub sources; several marked `# UNVERIFIED` | Python dict + `models/SHA256SUMS.gear0` | Includes the 4 gear05 workers, all models.yaml specialists, main-brain models, plus beckon-embedding, tinybert, arch-router, gliner2, sensevoice, svara-tts. `download_models.py` requires nonempty format-checked files and records SHA. |
| Unified selector | `celina_pkg/model_selector.py` | Whisper (tiny..large-v3), Ollama (qwen3:1.7b … qwen3.5:35b-a3b, 10 tags), Edge0 (edge0-8b/35b-compressed/standard), smolLM (`gear0_5_smolLM.SMOLLM_MODEL`) | Python dataclasses/enums | Separate names/quantizations from models.yaml (e.g. Ollama `qwen3:9b` vs registry `qwen3.5-9b-q4_k_m.gguf`). `install_cmd` strings say "auto-downloads on first use" (flagged in W2 whisper candidate — held, local-only). |
| Model router | `celina_pkg/model_router.py` (`MODEL_TIERS`) | edge0-8b, qwen3:1.7b_q4km, edge0-35b-compressed, edge0-35b-standard, openrouter/free | Python dict | Tiered by RAM (≤8/8-16/16-24/24+ GB). Yet another name set (e.g. `qwen3:1.7b_q4km`). |
| Health inventory | `celina_pkg/model_health.py` (`inventory()`) | Aggregates SPECIALISTS + MainBrain.MODELS + WORKER_MODELS + MANIFEST (dedupes by path) | Read-only diagnostics | Closest thing to a unified inventory, but diagnostics-only, not an enforced catalog. `check_model(name, benchmark)` verifies file presence/format/hash; `benchmark=True` would load/infer (not implemented per MODEL_HEALTH.md). |

## Key inconsistencies (no single source of truth)

1. **Different names/quantizations for the same model family.** Main brain `qwen3.5-9b` appears as `qwen3.5-9b-q4_k_m.gguf` (models.yaml, download_models.py, gear05-adjacent) but as Ollama tag `qwen3:9b` (model_selector.py) and `qwen3:1.7b_q4km` / `qwen3:9b` (model_router.py). These are different artifacts (GGUF vs Ollama, different quants) but the selector logic treats them interchangeably by name only.

2. **Gear 0.5 workers exist in two catalogs with possible filename drift.** `gear05.py` uses `smollm2-135m-q4_k_m.gguf`; `download_models.py` maps `smollm2-135m-q4_k_m.gguf` → `SmolLM2-135M-Instruct-Q4_K_M.gguf` (marked UNVERIFIED). `model_selector.py` reads `gear0_5_smolLM.SMOLLM_MODEL` / `SMOLLM_MODEL_PATH` from a third module. No guarantee these resolve to the same file.

3. **Gear 0.5 workers not in the specialist registry.** `qwen3.5-0.8b-q5_k_m.gguf`, `botpsy-0.8b-q4_k_m.gguf`, `lfm2.5-1.2b-thinking-q4_k_m.gguf` appear in `gear05.py` and `download_models.py` but NOT in `models.yaml` specialists. They are invisible to `specialist_registry.candidates_for()` / `execution_specialists()`.

4. **`model_health.inventory()` aggregates but does not enforce.** It union's four sources (SPECIALISTS, main brain, WORKER_MODELS, MANIFEST minus workers). It is read-only diagnostics; `check_model()` checks presence/format/hash but does not gate loading.

5. **`download_models.py` MANIFEST entries marked UNVERIFIED** (qwen3.5-0.8b, botpsy-0.8b, smollm2-135m, lfm2.5-1.2b-thinking, sensevoice-small, svara-tts-v1) have no trusted SHA-256/license — these are exactly the G07-blocked pins (32/32 BLOCKED, null hashes in `models/pins.proposed.json`).

## What a canonical manifest must reconcile

Per the backlog, a candidate `runtime_manifest.yaml` should include, per model:
- stable model/role ID, artifact path/format/quantization, trusted provenance, digest and license, backend compatibility, context limits, estimated vs measured memory with environment identity, residency, tier eligibility, release status.

And it must define: schema validation, ownership, integrity, compatibility/migration, rollback, which module owns each field — then migrate all actual selectors (gear0.py, gear05.py, main_brain.py, specialist_registry.py/models.yaml, dispatch.py, download_models.py, model_health.py, model_router.py, model_selector.py) together or through a reviewed compatibility path, rejecting conflicting catalogs.

**Critical constraint from the backlog:** avoid creating a new YAML file that no production consumer actually enforces. Any canonical manifest must be wired into the real loading/health paths before it is meaningful. Until G07 pinning is approved (32/32 BLOCKED, null hashes) and real artifacts exist, all values remain explicitly unknown/blocked — do not enable sample artifacts or infer trust from a hash.

## Related evidence

- `models/pins.proposed.json` — 32 entries, all BLOCKED, null SHA-256, unverified licenses (G07 BLOCKED).
- `PHASE1_PINNING_RESEARCH.md` — 8 pins researched to digest level (filename/quant corrections needed), 4 not present upstream, 20 repos HTTP 401 = unresolved access failures.
- `download_models.py` — `MANIFEST` + `models/SHA256SUMS.gear0`; format checking (GGUF/ONNX magic bytes), LFS pointer rejection.
- `model_health.py` — `inventory()`, `check_model()`, `check_all()`; `MODEL_HEALTH.md` says full load/inference benchmarking is not implemented.
- `test_phase1_llama_strict_identity.py` — served_model_strict characterization (duplicate keys, conflicting fields, multiple models refused).
- Task 2 doc (`PHASE1_GEAR05_WORKER_RESIDENCY.md`) — worker selection/residency semantics.

## Recommendation (analysis only)

Do not create `runtime_manifest.yaml` yet. First: (a) get G07 pinning approval for the gear05 workers + main brain + specialists that are actually referenced by loading code; (b) verify which filenames in `download_models.py`/`models.yaml`/`gear05.py`/`model_selector.py`/`model_router.py` resolve to the same artifacts; (c) then decide whether a single manifest replaces, or is generated from, the existing catalogs — with every production consumer (loading + health + download) wired to it. Until then, all model identity values are explicitly UNKNOWN/BLOCKED.

## Migration / rollback plan (BD-6 analysis; not applied)

**Do not create or wire `runtime_manifest.yaml` yet.** G07 pinning is BLOCKED (32/32 entries, null SHA-256, unverified licenses), so no trusted digest exists for any artifact. A manifest that refuses models without a trusted digest would make **every existing model path unavailable** at load:

- specialist registry (`models.yaml` / `specialist_registry.py`): all 20 execution specialists + 3 main-brain tiers
- gear05 workers (`gear05.py` WORKER_MODELS): qwen3.5-0.8b, botpsy-0.8b, smollm2-135m, lfm2.5-1.2b-thinking
- download manifest (`download_models.py` MANIFEST): ~35 models, several UNVERIFIED
- unified selector (`model_selector.py`): Whisper / Ollama / Edge0 / smolLM
- model router (`model_router.py` MODEL_TIERS)

**Rollback path:** keep `models.yaml` + `specialist_registry.py` (with `_HARDCODED_SPECIALISTS` fallback) as the source of truth until a manifest is wired and proven. Any manifest wiring must be gated behind a feature flag that defaults off, so rollback is a flag flip, not a re-code.

**Migration order (when G07 is unheld):** gear05 workers first (smallest set, well-tested via `_confirm_cleanup`/latch), then main brain, then specialists — migrating all consumers together or through a reviewed compatibility path, never leaving two competing enforced authorities.

**Tests required before wiring:** (1) prevent competing configuration authorities (exactly one manifest enforces loading); (2) allow the runtime to observe actual server identity, health and loaded state; (3) verify artifact bytes against trusted digests rather than trusting a manifest label alone; (4) fail closed on unknown digest / unverified license. None of these can be exercised meaningfully until G07 supplies trusted pins.

**Status:** inventory + migration/rollback plan documented here; **create + wire blocked on BD-7 (G07 pinning approval)**.
