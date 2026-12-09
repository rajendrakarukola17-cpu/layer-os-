# Phase 1 continuation: feature productionization

**Status: planned / not release-verified.** This records the user's requested
feature-productionization continuation, not proof that every existing feature
has been audited or is production-ready. Work within the existing Phase 1 safety
foundation and [release gates](../PRODUCTION_READINESS.md), in parallel with
admission, writer coordination, recovery, security, model integrity, the known
release-source copy race, and the existing runtime/performance backlogs. Do not
turn the requested phases into a separate release process or silently redefine
Phase 1 as the entire production program.

## Priority list

### 1. Establish a production feature matrix

Create and maintain `docs/PRODUCTION_FEATURE_MATRIX.md` after tracing the real
installation, activation and runtime paths. For every feature, record identity,
owner module and accountable owner, entry point, authoritative configuration,
dependencies, supported hardware/RAM/session, default and actual enablement,
failure/degraded behavior, user-visible status, rollback/disable path, evidence
(including exact revision/environment) and promotion criteria. Inventory
`macubuntu/ops/features.registry.json` as an existing **ops-layer** authority;
verify how installer stages, runtime flags, units and direct callers interact
with it before treating it as a universal authority. Do not silently change
feature defaults or create another competing registry.

Use the requested classifications: **CORE** (required for normal operation),
**GA** (supported for normal users), **OPTIONAL_GA** (stable, user-enabled),
**BETA** (limited testing, explicit opt-in), **EXPERIMENTAL** (research or
unstable), **DEFERRED** (planned/not implemented), **UNAVAILABLE** (dependency,
hardware or model missing), and **DEPRECATED** (to be replaced or removed).
Also record **NOT VERIFIED** when evidence is missing. These labels overlap in
meaning: CORE is an importance/default role, GA/BETA/EXPERIMENTAL/DEFERRED/
DEPRECATED describe maturity, and UNAVAILABLE/active/degraded describe runtime
availability. Design the matrix so a core feature can still be unverified or
unavailable; an optional GA feature can remain default-off. Never equate
`CORE`, enabled or a registry entry with GA or successful operation.

Trace and reconcile at least these initial leads; their actual classification
and defaults are not approved by this backlog:

- **Tier B Apple protocol research:** `macubuntu/tools/experimental-deep-stack.sh`
  labels itself opt-in research and claims isolation from the normal installer.
  Verify all install and activation paths, permissions, dependencies, account
  safety and protocol limitations; preserve opt-in isolation unless an explicit
  promotion review is passed. Do not promise authentic Apple-only capabilities.
- **Cognition modules:** descriptions conflict. The local `models/README.md`
  and registry module docstring describe nine reserved stubs, while the current
  `specialist_registry.py` constructs nine cognition entries with
  `status="execution"` and various empty model paths and fallback descriptions.
  Trace actual registry/YAML precedence, selectors, direct and orchestrator
  paths, implementation and dependencies before deciding what is reachable or
  supported. Do not present these as verified independent operational models;
  correct stale docs and promote individual capabilities only with evidence.
- **Voice:** docs and backend source describe mock ASR/TTS fallbacks. Trace the
  actual production factory, UI and routing behavior, including any existing
  fail-closed improvements. Ensure mock behavior cannot be mistaken for real
  transcription or synthesized speech; show unavailable/degraded status and
  offer a genuinely functional or explicitly unavailable fallback. Verify real
  models and permissions separately from mock tests.
- **Live model execution:** the local `MODEL_HEALTH.md` describes integrity
  checking and explicitly says full load/inference benchmarking is not
  implemented in that documented mode. Trace current behavior; validate real
  pinned model load, inference, latency, peak host/device RAM and cleanup before
  labeling a model healthy. Coordinate with the
  [Gear runtime backlog](../macubuntu/features/celina/docs/PHASE1_RUNTIME_COORDINATION_BACKLOG.md).
- **Hardware and desktop:** existing VM/hardware checklists are not evidence
  for this dirty working tree or a future release candidate. Verify clean
  install, desktop stability and restart, networking, display, suspend/resume,
  model execution and relevant failure paths on authorized VMs and real
  supported hardware. Test 8/16/32 GB tiers where applicable; record unsupported
  combinations and exact build/model identity.
- **Optional integrations and Celina services:** the ops registry contains
  default flags, including Celina enabled and entries with default-off flags.
  Trace actual defaults and behavior for AirPlay, device mirroring, and other
  optional features rather than assuming a registry flag alone enforces them.
  Test hardware, display/audio, dependencies, clean disable and user status;
  do not turn every default-off feature on. Optional GA can remain optional.

### 2. Feature lifecycle and promotion

Define a reviewed progression: experimental → feature-complete → automated
success/failure testing → integration → VM and hardware validation → opt-in
beta → stability evidence → GA or OPTIONAL_GA, with a rollback/disable path at
any point. Feature flags must be enforceable at actual entry points, default
appropriately, and covered for missing dependencies, permission denial, crashes
and recovery. Gate risky desktop integrations and memory-heavy models.
Telemetry, if used, must have explicit privacy/consent and retention policies;
local/offline diagnostics are a valid alternative and telemetry is not required
to be enabled for promotion. The [agent rule](../AGENTS.md) applies to every
promotion; no label substitutes for release-owner review.

### 3. Production-safe normal installer

Inventory and define the intended Tier A default baseline; do not assume all
current Tier A code is stable. Normal installation should detect supported
hardware and desktop/session, install only compatible and independently
verified components, isolate experimental dependencies, verify the actual
installed services and binaries, report missing optional dependencies without
breaking the core OS, and preserve data plus a tested failure/rollback path.
Do not silently activate risky integrations or weaken checks to make an install
pass. Existing installer/update/rollback mechanisms are partial; the known
admission/quiescence, crash, transaction and source-copy gaps remain blockers.

### 4. Celina runtime productionization

Coordinate with the existing [runtime backlog](../macubuntu/features/celina/docs/PHASE1_RUNTIME_COORDINATION_BACKLOG.md):
canonical model identity, a single lifecycle owner, measured resource admission,
correct tokenizer/inference, explicit degraded status, load/unload/crash
recovery tests, and trusted provenance/digest/license validation. The design
and all integrations remain future work; existing health checks and source
presence are not real inference or production acceptance. Preserve policy and
approval boundaries and do not enable unverified artifacts.

### 5. Close the existing release gates

Require clean-install evidence, CI and security workflows on the exact release
candidate, no unresolved known critical security/data-integrity issues under an
agreed policy, VM and representative hardware results, resilient desktop and
service failure/restart behavior, tested upgrade/rollback, reviewed defaults,
and release notes synchronized with actual code. Candidate SHA, build inputs,
owners and sign-off remain unassigned; no gate is passed by this backlog. Follow
[PRODUCTION_READINESS.md](../PRODUCTION_READINESS.md), not a parallel process.

## Current limits and agent guidance

The active working checkout is dirty; its base SHA is not the tested final
candidate. Historical reports and the user-supplied repository review are
leads, not automatically verified statements about this tree. An initial source
inspection identified the documentation/registry conflict above; no full
feature inventory, installation, model execution or hardware assessment was
performed. [Root agent instructions](../AGENTS.md) and the
[current handoff](AGENT_HANDOFF_CURRENT.md) contain the requested promotion rule.
The feature matrix is a planned deliverable, not yet a comprehensive or
approved catalog. Phase 1 and overall production readiness remain incomplete.
