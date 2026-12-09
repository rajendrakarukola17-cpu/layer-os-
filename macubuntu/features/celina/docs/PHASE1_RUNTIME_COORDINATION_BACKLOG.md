# Phase 1 continuation: coordinated Gear and model runtime

**Status: planned / not implemented.** This is the user's requested continuation
workstream within the existing Phase 1 safety foundation, not a replacement for
it or a declaration of production readiness. The desired outcome is for Gear 0,
Gear 0.5, Main Brain and specialists to work as one coordinated runtime, with
one clearly defined lifecycle owner rather than competing independent loaders.
Continue the admission/writer, installer, recovery, security and failure-testing
work in parallel; the open release-source copy race is not superseded by this
backlog. See [production gates](../../../../PRODUCTION_READINESS.md) and the
[Phase 1 progress record](../../../../../Work_Notes/PHASE_1_PROGRESS.md).

## Guiding contract

A model listed in a catalog is not necessarily available as a validated file,
loadable by an available runtime, selected, loaded, resident, ready or able to
execute successfully. Model identity, desired policy, observed lifecycle,
resource observations and task outcomes must be represented separately, with
unknown or stale states not reported as success. A sleeping process is not
necessarily stopped or unloaded, and a sleep acknowledgment is not a memory
measurement. Runtime state and telemetry must be honest even after failure,
restart, process exit or a lost observation.

Gear 0 is intended to remain a lightweight decision/retrieval layer, with a
deterministic emergency path and no blanket load of all models at startup.
Gear 0.5 is intended as short-task execution, not a competing lifecycle owner.
Routing selects a role; the lifecycle owner decides whether its requested model
can safely run, subject to privacy, resource, security and recovery constraints.
These are targets to design and verify, not claims about the current system.

## Prioritized continuation list

Order below reflects the user's requested priority. Investigate dependencies and
safety/recovery concurrently; do not delay a critical security, data or
release-safety fix merely to preserve the ordering. No item is done solely
because a document or manifest exists.

1. **Gear 0 tokenizer and neural correctness — investigate first.** Inspect the
   current embedding path and the disabled neural reranker, their actual model
   artifacts and required tokenizers. Source inspection originally found
   `hash(t) % 30000 + 1` in both paths. The reranker now uses and reports the
   existing lexical fallback; its rankings change when an ONNX model was formerly
   used. The embedding path is unchanged and still constructs synthetic IDs.
   Python's hash may vary by process, and those IDs are not established as the
   model's expected tokenization. This is not a real-model assessment. Verify model-
   specific tokenizer/version, tensor names/types/shapes, padding, attention
   masks, special tokens, truncation, embedding pooling, pair encoding and
   reranker score interpretation. Use cross-process deterministic fixtures and
   trusted reference vectors/tests to distinguish genuine neural inference from
   lexical fallback. Measure retrieval quality and clearly report degraded mode.
   If correctness or trusted artifacts cannot be established, design a safe,
   explicitly labeled fallback rather than presenting synthetic input as valid
   neural inference. Do not download unverified models or change existing vector
   storage/indexes without a compatibility, backup and migration plan.

2. **Gear 0.5 worker selection and residency semantics.** Trace actual callers
   and distinguish `gear05.py`, `gear0_5_smolLM.py`, `gear0_5_micro.py`,
   `gear0_5_1_mirage.py` and `shortcuts/gear05_router.py`: production, fallback,
   experimental, test-only or unused must be evidenced, not assumed. Consolidate
   to one production worker-selection decision and one lifecycle owner where
   safe, preserving required behavior; clearly label experiments and prevent
   silent competition. Source currently contains a `keep_alive: 0` entry
   described as staying hot. Verify what the **actual pinned backend and call
   path** do: do not assume Ollama and llama-server share the same setting or
   zero semantics. Define/enforce `always_hot`, `warm_window`, `on_demand` and
   `never_auto_load`, including idle expiration, measured reservation,
   failure/restart behavior and tests. The proposed worker roles are Qwen3.5
   0.8B for general short tasks, BotPsy for validated tool generation, SmolLM2
   for cleanup only if it beats deterministic cleanup, and LFM2.5 for on-demand
   reasoning retry; verify availability, capability, quality and license before
   adopting any model or using tool output. Tool execution remains subject to
   existing validation and approvals.

3. **Canonical model identity and manifest.** Inventory actual selectors and
   authorities before migration: `gear0.py`, `gear05.py`, `main_brain.py`,
   `specialist_registry.py` / `models/models.yaml`, `dispatch.py`,
   `download_models.py`, `model_health.py`, `model_router.py` and historical
   architecture docs, plus installed/deployed callers. Design a versioned
   candidate such as `features/celina/models/runtime_manifest.yaml` as one
   authoritative runtime catalog, not a second competing source of truth.
   Include stable model/role IDs, artifact path/format/quantization, trusted
   provenance, digest and license, backend compatibility, context limits,
   estimated versus measured memory with environment identity, residency,
   tier eligibility and release status. Unverified values stay explicitly
   unknown/blocked; do not enable sample artifacts or infer trust from a hash.
   Define schema validation, ownership, integrity, compatibility/migration,
   rollback and which module owns each field before consumers are switched.
   Then migrate all actual selectors, downloader and health consumers together
   or through a reviewed compatibility path; reject conflicting catalogs and
   test missing, corrupt, tampered, stale and legacy inputs. Avoid a new YAML
   file that no production consumer actually enforces.

4. **Single model lifecycle manager and resource admission.** Design an owner
   for loading, readiness, residency, eviction, process health, concurrency,
   request leases and recovery. Build on the existing dispatch safety checks
   rather than adding a parallel router; identify and enroll every real loading
   path, including legacy/direct processes and child lifetimes. Model requests
   should be serialized or coordinated against actual host and device budgets;
   choose and validate safety margins and reservations using available RAM,
   measured peak weights, KV cache, buffers, tokenizer, CPU/GPU allocations,
   fragmentation, OS/desktop and other services. A free-memory snapshot is not
   a reservation, and installed RAM or declared model size is not proof of
   headroom. Cover competing loads, stale observations, low RAM, cleanup failure,
   wake failure, cancellation, crash/restart, process death, and missing or
   unsupported models; refuse or safely fall back when facts are unknown. Do
   not break Phase 1 writer/admission or user-data safeguards.

5. **8/16/32 GB residency and inference matrix.** Establish fixtures first,
   followed by authorized real pinned-runtime and supported-hardware tests.
   Measure host RSS/available RAM, GPU/device use, peak and idle behavior, swap/
   PSI, latency, concurrency, reclamation and desktop responsiveness; record
   exact artifacts, runtime, hardware and environment. Test simultaneous
   requests, cancellation, process loss, fallback, missing models and low-memory
   pressure. A tier label alone must not override real measurements or a safe
   margin. Publish supported limits only after evidence and review.

6. **Developer and agent coordination contract.** Draft and review
   `features/celina/CELINA_RUNTIME_CONTRACT.md` as a coordination contract,
   not an alternative model catalog. Specify routing and lifecycle ownership;
   tier eligibility and budget; Gear 0 minimum availability; worker residency;
   Main Brain/specialist sharing, concurrency, failures and safe fallback;
   telemetry evidence; security/privacy boundaries; migration and rollback;
   and required tests before model or routing changes ship. Align it with
   `docs/AGENT_HANDOFF_CURRENT.md`, `macubuntu/.agents/skills/macubuntu-ops/SKILL.md`,
   architecture docs and this backlog. It must describe what the actual system
   enforces, clearly separating targets and assumptions from implemented facts.

7. **Reconcile legacy catalogs and specialist count.** Trace and inventory
   current source, manifests, download rules, docs and deployed compatibility
   paths; reconcile actual runtime eligibility and specialist counts with their
   authoritative source. Mark historical material as historical rather than
   deleting it or claiming all alternatives are active. Test old configuration,
   upgrades, references and missing-artifact behavior before removing or
   redirecting any source; retain user data and previously preserved backups.

8. **Truthful model health and diagnostics.** Distinguish at least
   `file_valid`, `runtime_available`, `server_ready`, `model_loaded` and
   `inference_success`, plus explicit unknown/degraded/error states and the
   observed time/source. Report selected/resident/loaded separately, not merely
   file presence; avoid inference as a surprise side effect of ordinary status
   inspection, and require explicit authorization for live probing. Source
   inspection currently shows Gear 0 route status uses file existence; other
   Gear 0 status checks can initialize ONNX sessions, so audit side effects
   before changing semantics. Check missing, unavailable, crashed, wrong-model,
   sleeping, stale and failed-inference paths. Keep diagnostics privacy-safe and
   distinguish fixture, simulated and real hardware evidence.

## Proposed tier policy hypotheses — not approved or measured

| Tier | Gear 0 | Gear 0.5 | Main Brain and specialists |
| --- | --- | --- | --- |
| **8 GB** | Lightweight decision/extraction where validated; immediate deterministic routing; Arch-Router on demand only if it improves decisions. | General short worker by default; tool, cleanup and retry workers on demand; avoid pinning all workers. | Existing candidate 9B Q4; explore unloading after response. Do not assume brain and specialist fit together. |
| **16 GB** | Consider warm ONNX sessions and bounded Arch-Router warm window after measuring; version-aware cache invalidation. | Keep at most the measured useful worker warm; other workers on demand. | Existing candidate 9B Q6; a ten-minute window is only a hypothesis subject to measured headroom and admission. |
| **32 GB** | Consider resident lightweight ONNX and a warm Arch-Router only when measurement justifies them; retain deterministic path. | General worker may be warm; tool worker may have a separate bounded window if justified; thinking retry remains on demand. | Existing candidate 32B Q4; persistent residency only after full peak/OS/desktop measurement and explicit concurrency limits. |

These are candidate policies, not verified model availability, quality,
performance, pinned artifacts, actual backend behavior or approved resource
budgets. Gear 0 protected budget, PII extraction availability, model-specific
warm windows, cleanup quality and all coexistence claims require evidence.
Maintain lazy startup and avoid automatically loading all models.

## Intended flow and acceptance evidence

A request enters the main router; Gear 0 attempts classification, extraction
and retrieval where appropriate, and supplies confidence/complexity and reason
codes. A policy decision chooses reflex/cache, Gear 0.5, Main Brain or a
specialist; low-confidence cases may escalate or safely fail. The lifecycle
owner checks the validated manifest and current resource admission before
loading; each result is validated and either returned or safely escalated. The
manifest identifies models; the lifecycle manager owns runtime decisions; neither
is permission to bypass tool authorization or privacy controls.

Completion requires reviewed ownership and one active selector/lifecycle path,
model identity and status consistency, explicit degraded behavior, real
inference correctness and quality evidence, resource and race/failure tests,
8/16/32 GB hardware results, rollback compatibility, security review and
release-gate evidence on an exact candidate. Merely passing mocked tests or
creating the proposed contract/manifest is insufficient. Phase 1 and overall
production readiness remain incomplete / NO-GO.
