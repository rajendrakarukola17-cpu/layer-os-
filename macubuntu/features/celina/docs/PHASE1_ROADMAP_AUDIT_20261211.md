# RayanOS vs. proposed external roadmap — current-checkout audit (2026-12-11)

**Scope note:** this is an audit record only. It adds **no** new Phase 1
scope, dependencies, registries, schedulers, buses, or replacements.
The OpenJarvis/external-integration roadmap is deferred to future
stages (per owner instruction); Phase 1 (16 gates, NO-GO) finishes
first. Written against HEAD `f7c699d` (plus the in-flight
memory-band semantics fix). All existing holds remain: model
downloads/pins, BD-1 default-on, D-06, real devices, signing, pilot,
push. No branch or new project was created for this audit.

## Classification key

Implemented = code + tests in tree · Partial = code exists, evidence or
wiring incomplete · Planned = designed/documented only · Absent = no
implementation · Unverified = present but real-environment proof missing.

## Area-by-area status (current checkout evidence)

| Area | Status | Evidence in tree | Phase 1 relation / next step |
|---|---|---|---|
| Gear 0 routing/embed/rerank | **Partial (honest fallback)** | `gear0.py`: neural embed/rerank/extract **disabled by design**; deterministic SHA-256 fallback (`_fallback_embed`); cross-`PYTHONHASHSEED` determinism test; L1 rows `EMBEDDER_ID`-versioned, legacy ignored; `backend_status()` reports fallback plainly | Runtime backlog 1. Neural path stays off until trusted Bekko/TinyBERT artifacts + reference vectors (G07, held). See Gear 0 finding below |
| Model selection / registry | **Partial, fragmented** | Parallel catalogs coexist by design-record: `pins.proposed.json` (32 BLOCKED), `download_models.MANIFEST` (32), `models.yaml` (29 specialists), `gear05.WORKER_MODELS` (4); selectors in `model_selector.py`/`model_router.py`/`provider_router.py`/`config.py` | Consolidation is **BD-6**, gated on BD-5 real criteria + G07 trusted pins. No new registry now (would duplicate BD-6) |
| Inference abstraction | **Partial** | Owned `llama_server` lifecycle (spawn/cleanup/latch), Ollama routing in config/dispatch, specialist dispatch with identity gates; ONNX sessions exist but Gear0 paths never open them | Common engine contract is future Stage B/C, after BD-5 evidence. No adapter introduced now |
| Memory (Celina memory/L1) | **Partial** | Versioned L1 cache (above), hybrid memory modules, `sqlite_utils` production DBs | Benchmark-driven future work; no backend replacement without evidence |
| Resource management | **Partial (detection only)** | `config.detect_system_ram_gb` / `detect_available_ram_mb` (MemAvailable); dispatch RAM fail-closed checks; **no** resource-manager package, PSI, cgroup, or VRAM authority | Future Stage C. Global MemAvailable is context only since the `c287c60` follow-up fix — never per-model release proof (evidence §8.1) |
| Task scheduling | **Absent as a unified scheduler** | `task_graph.py` (planner graph) exists; no queue/priority/deadline scheduler package | Inventory-first future work (Stage C/D). Nothing built in Phase 1 |
| Voice | **Partial code, unverified** | `voice_backends.py` real backends gated on SenseVoice/Svara artifacts (Class D, HTTP 401); no device evidence | Blocked by G07 pins + real-device hold |
| Plugins / MCP / skills | **Partial, traced** | Gear0 plugin shim, MCP servers (230-site trusted-path trace), ponytail network fetch removed fail-closed | Permission/boundary hardening continues in trace residuals; no new plugin system |
| Event bus | **Implemented but unwired** | `event_bus.py` exists with passing unit tests (`test_agent_harness.py`); module manifest inbound **0** in production code | **Do not build a second bus.** Future decision: wire existing bus or remove it (Stage E) |
| Observability | **Partial** | `telemetry.py`, `request_telemetry.py`, TurnTrace references | Dashboard is future Stage E; first validate which metrics are real |
| Security / approvals | **Partial** | Writer gate + BD-1 enrollment (env-gated, default OFF), Tier-2 approvals, trace fixes (scx, media, os_shim PS, spotlight) | Default-on + independent review held (G02/G06) |
| Continuity (Connect) | **Planned / unverified** | Audit + STRIDE outline done; architecture options recorded (evidence §7.4); **no implementation**; external-tool references (GSConnect/LocalSend/scrcpy/…) unverified on devices | Future Stage F. Note: scrcpy is Android-only; iOS continuity has platform limits — per-integration matrix required before any claim |
| Desktop / macubuntu installer | **Partial, guest-evidenced** | Stage dry-runs, journaled coordinator prototype, snapshot/rollback tooling | Live-guest cases in evidence §§6–8; live (non-dry) install + D-06 remain held/open |

## Gear 0 `hash()` investigation (the one concrete external finding)

**Does not reproduce as a live bug in this checkout.** The older inspected
copy's ONNX embed path synthesized token IDs with Python's randomized
`hash()`. In current HEAD:

- `embed()` **always** uses the deterministic SHA-256 fallback
  (`gear0.py:141-156`); the ONNX session opener `_onnx_session` has **no
  production callers** and survives only as a test tripwire
  (`test_phase1_gear0_embed_fallback.py` monkeypatches it to fail if opened).
- Cross-process determinism is regression-tested across
  `PYTHONHASHSEED=1/2` (`test_embed_does_not_depend_on_python_hash_seed`).
- L1 cache rows are stamped with `EMBEDDER_ID` and lookup filters on it;
  legacy unversioned rows are ignored (miss), never compared.
- Honest remaining gap: the fallback is lexical, not neural. Enabling the
  real Bekko/TinyBERT contracts requires trusted artifacts (G07) **and**
  reference test vectors — availability of a vector is not semantic proof.
  `backend_status()["route"]` still keys on Arch-Router file *presence*
  only; treat as unverified until V5-class evidence exists.

## How the proposed roadmap maps onto existing work (no new scope)

- **Stage A (finish Phase 1)** = current grouped approvals: pins G1–G6 →
  BD-5 decisions → V5/V9 → BD-6 → enablements → BD-8 completion → BD-9
  CI/review/pilot. This is the only active stage.
- **Stage B (consolidate AI foundation)** ≈ BD-6 + runtime backlog 1–4.
  Starts only when its Phase 1 prerequisites land; adapters replace
  callers incrementally with rollback, never big-bang.
- **Stage C (resource-aware inference)** ≈ performance P0–P4 + a future
  resource authority built *on* existing RAM/dispatch signals (PSI/cgroup/
  VRAM measurement), not a duplicate manager.
- **Stage D (safe agent execution)** ≈ trace residuals (dbus allowlist
  decision, approval-boundary proof) + future optional OpenHands adapter
  evaluation under its own license/security review. OpenHands is an
  optional integration, never RayanOS's security boundary.
- **Stage E (voice/events/observability)** ≈ wire-or-remove decision for
  the existing `event_bus.py`, voice artifact trust (G07), telemetry
  truthfulness audit. No second bus, no competing logging pipeline.
- **Stage F (continuity)** ≈ Rayan Connect, one narrow workflow first
  (e.g. approved Android file transfer) with a per-integration
  platform/version/permissions/tested-behavior matrix. Real devices held.

## Explicit non-goals now

No OpenJarvis/OpenHands/LiteLLM/FAISS/OTel dependencies or copied code;
no Rust/C++ rewrites; no new model/task/event registries; no replacement
of working modules to resemble another project; no benchmark targets
treated as measurements (e.g. “<50 ms” remains a target until measured
on named hardware). Borrowing policy when stages open: dependency →
adapter → pattern → selective source reuse only after license review,
in that order.

**Phase 1 remains NO-GO, 0/16 gates PASS.** This audit changes no gate.
