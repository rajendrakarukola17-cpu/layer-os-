# RayanOS — Complete Repository Audit & Engineering Roadmap

Source: consolidated owner document (2026-12-12). Reference file; do not treat as
executed work — audit findings below are re-verified against this checkout.

Repository: rajendrakarukola17-cpu/rayanos · Branch: main · Audited snapshot: 8cf7b5cdcaeefb5eee36c2346391d430a7255a0e

---

## 1. Overall assessment

RayanOS is an Ubuntu-based AI-powered desktop/OS integration project: Celina AI
assistant, Gear 0 / Gear 0.5 / Main Brain, local + cloud model routing,
memory, voice, automation, security controls, Linux services, installation,
release, security and CI workflows, extensive tests and architecture docs.

Core problem: gap between implementation, correctness, integration, verification
and performance — not a lack of features. Next stage: make existing features
genuinely reliable before adding more.

---

## 2. Critical bugs / engineering weaknesses (P0)

### A. Gear 0 — ONNX tokenizer correctness
**File:** `macubuntu/features/celina/celina_pkg/gear0.py`

Claimed: ONNX embedding path uses Python `hash(t)` for token IDs — process-local,
not the model's trained tokenizer, semantically meaningless vectors.

**Verification against this checkout:** ALREADY FIXED.
- `gear0.py` ONNX path is disabled; `EMBEDDER_ID = "fallback-sha256-v1"`.
- Deterministic SHA-256 fallback used; ONNX sessions never opened.
- `gear0.py:91-93` explicitly marks embed/rerank/extract as `"fallback"`.
- `gear0.py:144-148`: "The previous ONNX path generated token IDs from Python's
  randomized hash" — removed; replacing hash alone insufficient.
- `gear0.py:358-359`: GLiNER2 ONNX never invoked; regex-only NER.

**Status:** Fixed. No action needed unless tokenizer assets arrive.

### B. SQLite storage lock lifetime
**File:** `macubuntu/features/celina/celina_pkg/gear0_storage.py`

Claimed: `initialize_storage()` calls `_acquire_storage_lock()` without
retaining the lock object, so flock may be released before init finishes.

**Verification against this checkout:** ALREADY FIXED.
- `gear0_storage.py:168`: `with _acquire_storage_lock():` — lock held for whole
  critical section via context manager.
- `sqlite_utils.init_production_db()` is the single production connection
  policy (WAL + synchronous=NORMAL + foreign_keys + one 30s busy-timeout knob).
- `test_sqlite_single_connect_helper.py` ratchets raw `sqlite3.connect()` counts
  downward; modules enforced: l0_cache.py, gear0.py, app_intents.py,
  db_migration.py, state_ops.py.
- `test_sqlite_connect_gate.py` enforces: mode=ro URI, timeout=, or helper only.

**Status:** Fixed. `test_phase1_audit_reconciliation.py` pins `_shared_conn`
routing through the helper (verified Green in slice A).

### C. CI failures
Claimed: semantic-memory (7), storage (3), installer path (2),
SQLite connection-count (1) test import failures from working-directory mismatch.

**Verification against this checkout:** Local full suites on exact committed
trees: 7055 → 7059 passed, 17 skipped, 0 failed (disposable WSL clone,
pinned venv, no CRLF copies). CI workflows present:
`.github/workflows/{celina-ci.yml, ci.yml, baseline.yml, validate-coderabbit.yml,
release.yml, ops-layer.yml, codeql.yml, codacy.yml}` run from correct
working directories (`macubuntu/features/celina` for celina-ci, `macubuntu` for
ci). No test path mismatches found in this checkout's tests.

**Status:** Green locally. CI status on remote main not re-checked here.

### D. Model selection duplication
**Files:** `model_selector.py`, `model_router.py`, `provider_router.py`,
`router_providers.py`, `main_brain.py`, `gear05.py`.

Claimed: unified selector exists but `model_router.py` keeps its own catalogue,
hardware detection, selection rules → inconsistent model decisions.

**Verification against this checkout:** PARTIALLY TRUE / BLOCKED.
- `model_selector.py` describes itself as single source of truth (all model
  classes, RAM/GPU/NPU/disk driven, env overrides, no auto-download).
- `model_router.py` has its own `MODEL_TIERS` (qwen3:1.7b_q4km,
  edge0-8b, edge0-35b-compressed, edge0-35b-standard).
- But `model_router.py` has **inbound 0** — not called by any loading code
  (`CELINA_MODULES.md`: "inbound 0"). Parallel catalogs coexist by design
  (`MODEL_TIERS` is a legacy/standalone dict).
- Consolidation is **BD-6**, gated on BD-5 real criteria + G07 trusted pins.
- No new registry created (would duplicate BD-6).

**Status:** Documented duplication, no action until BD-5/BD-6 gating.

### E. Approval broker and privileged execution
**File:** `approval_broker_daemon.py` (referenced in roadmap).

Claimed: POC-grade, default-off; approval must be enforced at the privileged
execution boundary (systemd socket activation, peer UID, UI secret custody,
sandboxing, action registration, desktop execution, audit logging).

**Verification against this checkout:** Approval broker daemon and action
inventory exist; deny-by-default retained. Live-host verification (socket
activation, peer UID, sandboxing) is P1+ and not yet done.

**Status:** Retain deny-by-default; verification pending.

---

## 3. Architecture — preserve and improve

Preserve Celina, Gear 0, Gear 0.5, Main Brain, specialist agents, provider
integrations, Linux integrations. Do not replace wholesale.

Proposed layers:
- User interaction: Desktop · CLI · Voice · Keyboard · Screen → Celina
- Context/Intent/Session/Memory/Permissions → Gear 0 → Gear 0.5 → Main Brain
- Specialists: Local LLM · Cloud LLM · Vision · Voice · Skills · Browser
- Secure execution: Approval broker · Sandboxing · Audit · Policy enforcement
- OS integration: systemd · D-Bus · cgroups v2 · PSI · SQLite · Hardware

Rule: AI layer must not directly control unrestricted system operations;
sensitive actions pass through policy/execution layer.

---

## 4. Rust migration — measured, selective

**Existing:** `macubuntu/features/celina/celina_rust/` — small FFI library
(sha256, md5, base64, base64 decode), `cdylib`, edition 2021,
deps sha2/md5/base64, release `panic="abort"` (fixed in slice A → unwind
default so `catch_unwind` works).

**Roadmap:**
- Python: AI orchestration, providers, high-level workflows.
- Rust: system monitoring, resource scheduler, high-frequency event processing,
  privileged-action execution boundaries, performance-sensitive data processing.
- Do NOT rewrite all Python in Rust. Benchmark before/after every migration.
- Evaluate Tokio, zbus, Serde, tracing, PyO3/maturin where appropriate.
- Add cargo-audit + cargo-deny to dependency-security workflow.
- Never claim Rust is faster/smaller unless measured.

**License check (live, 2026-12-11):** Tokio MIT; PyO3/Wasmtime/Aya Apache-2.0;
ripgrep Unlicense; bottom MIT; zbus and rust-landlock report NOASSERTION via
API — verify per-crate LICENSE files at adoption time.

---

## 5. Tools monolith split (already done in this checkout)

**File:** `macubuntu/features/celina/celina_pkg/tools/SPLIT_PLAN.md`

The 6,977-line `tools/__init__.py` has been split into domain modules:
metadata.py, safety.py, process.py, system.py, media.py, apps.py, files.py,
web.py, memory.py, shell.py, identity.py, vision.py, router.py, clipboard.py,
visual_intelligence.py, web_watch.py.

`tools/__init__.py` remains a backward-compatible re-export hub
(re-creates functions with package globals; classes re-created with same
bases; zero-arg `super()` `__class__` closure re-pointed).

Duplicate vision helpers (`submit_goal`, `computer_click`, `computer_type`,
`ghostdesk_click`, `vision_ocr`, `vision_analyze`, `_execute_mcp_perception_actuation`,
`_mirage_vision_triage`) were found **verbatim-duplicated** in both
`tools/vision.py` and `tools/router.py` — consolidation candidate (Slice B).

**Status:** Split complete; backward-compatible exports preserved. Consolidation
of verbatim duplicates is Slice B.

---

## 6. System-level optimization

Centralized resource manager considering: physical RAM, available memory,
swap/ZRAM, CPU load, memory pressure (PSI), GPU/VRAM, model memory, model
residency/KV cache, active applications.

| System state | RayanOS behavior |
|---|---|
| Idle | Only essential services active |
| Normal | Lightweight Gear 0 components loaded |
| Moderate pressure | Reduce optional background activity |
| High pressure | Unload inactive models, release caches |
| Critical pressure | Protect desktop responsiveness, stop nonessential workloads |

Do **not** disable CPU mitigations as standard optimization.
- `stages/49-cpu-mitigations-off.sh`: opt-in, `ENABLE_CPU_MITIGATIONS_OFF=false`
  in all profiles; warning banner. Keep, do not promote to default.
- `stages/32-low-latency-kernel.sh`: optional XanMod/Liquorix; degraded-not-abort
  on upstream Release 404 (fixed, slice committed `0254af9`).
- `stages/33-preload.sh`: benchmark before enabling.
- `stages/35-memory-zram.sh`: consolidate to one sizing policy.

Benchmark suite: cold boot, login-to-desktop, app cold/warm launch, Celina
first-token, Gear 0 latency, memory retrieval, model loading, idle RAM/CPU,
memory-pressure recovery, battery. p50/p95/p99.

---

## 7. External projects to learn from (reference, not auto-adopt)

AI: OpenJarvis, Hermes Agent, NanoClaw, OpenHands SDK, Browser Use.
Local inference: LiteLLM, Ollama, llama.cpp, ONNX Runtime, FAISS.
Voice/desktop: Pipecat, openWakeWord, whisper.cpp, Piper, KDE Connect,
LocalSend, Syncthing.
Security/build/observability: Trivy, Syft, Cosign, OpenSSF Scorecard,
OpenTelemetry, Nix, Packer.

Existing blueprint: `macubuntu/docs/audit-reports/OSS_INTEGRATION_BLUEPRINT.md`
(29 projects). Reconcile new candidates against it before adding dependencies.
Decisions: REUSE / INTEGRATE / ADAPT / REPLACE / SUPPLEMENT / PRESERVE /
DEFER / REJECT — exactly one primary decision per candidate.

---

## 8. Historical capability report (not current evidence)

`macubuntu/docs/audit-reports/full-1000-report.md`:
PASS 282 / WARN 682 / MANUAL 36 / avg latency 40.6s / 170 backend-error previews.
Excessive openrouter/free routing, HTTP 429s, screen/GUI/document/file-ops
needing verification, possible prompt-injection in file processing.
**Historical only** — rerun after P0 fixes; store actual evidence.

---

## 9. Implementation priority

P0 Stability: CI import/installer path, Gear 0 tokenizer/ONNX, SQLite lock
lifetime, SQLite helper standardization, approval broker enforcement,
model signing/pinning.
P1 Architecture: tools monolith split (done), model/router unification,
resource management consolidation, D-Bus/systemd hardening, Rust FFI safety.
P2 Performance: resource manager, model-loading/residency benchmarks,
memory-pressure scheduling, voice streaming, Rust-vs-Python benchmarks.
P3 Capabilities: specialist agents, browser/desktop automation, cross-device,
memory/continuity, evidence-based skills.
P4 Release: reproducible builds, automated VM install tests, hardware matrix,
atomic update/rollback, signed artifacts, release gates.

---

## 10. Master engineering directive (verbatim)

Do not replace architecture wholesale. Preserve Celina, Gear 0/0.5, Main Brain,
specialists, provider integrations, Linux integrations, working features.

Phase 1 — Establish real baseline: fetch latest main SHA, read docs, inventory,
classify features (implemented-and-verified / implemented-but-unverified /
partially-implemented / documentation-only / missing / redundant / broken),
run CI + test suites, record actual failures.
Phase 2 — P0 correctness: Gear 0 tokenizer, SQLite lock+helper, CI, model
routing unification, security boundary verification.
Phase 3 — Modularize: follow SPLIT_PLAN.md, one domain at a time,
regression tests after each change.
Phase 4 — Rust engineering: selective, measured, no full rewrite.
Phase 5 — System performance: centralized resource manager, benchmarks,
remove mitigations-off from normal profiles.
Phase 6 — OSS integration: reconcile against blueprint, classify each candidate.
Phase 7 — Release quality: verified release matrix, signed artifacts,
reproducible builds, rerun 1000-capability suite.

Delivery rules: preserve working features; no giant rewrites; small independently
testable changes; docs match real implementation; don't silently disable tests;
don't claim without test evidence; no dangerous optimizations by default;
changelog + rollback instructions; no merging with failing mandatory tests;
final report with changed files, rationale, tests, benchmarks, security impact,
remaining risks, commit SHA.

---

## 11. Findings already fixed in this checkout (verified read-only)

| Roadmap item | Checkout state | Evidence |
|---|---|---|
| Gear 0 ONNX hash() token IDs | Fixed (disabled, SHA-256 fallback) | `gear0.py:91-93,144-148,223,423` |
| SQLite lock not retained | Fixed (`with _acquire_storage_lock():`) | `gear0_storage.py:168` |
| SQLite helper not standardized | Fixed (`sqlite_utils.init_production_db`) | `gear0_storage.py:88-102` + `sqlite_utils.py` |
| tools monolith 6,977 LOC | Split into domain modules | `tools/*.py` (15 files) + `SPLIT_PLAN.md` |
| Rust panic=abort defeats catch_unwind | Fixed → unwind default | `celina_rust/Cargo.toml` |
| record_backend_switch swallows errors | Fixed (logged + raised) | `gear0_storage.py:174-191` |
| `_is_tool_error` duplicated | Fixed (delegates to receipts) | `router_providers.py` + test |
| install.sh keepalive holds tee pipe | Fixed (fd9+stdout closed) | `install.sh:454` + cleanup |
| stage-32 hard-exits on Release 404 | Fixed (degrade, continue) | `stages/32-low-latency-kernel.sh` |
| stage-40 libimobiledevice6 (absent pkg) | Fixed (removed) | `stages/40-continuity-audio.sh` |

Remaining open items per roadmap: model/router consolidation (BD-6 gated),
approval broker live verification, Rust measured slice, tool duplicate
consolidation (vision helpers), historical 1000-report rerun, release gates.
