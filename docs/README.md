# Documentation index

Start here. The repository root `README.md` is the product overview; this
index maps the rest by purpose. Release verdict for this checkout is in
`STATUS.md` / `RELEASE_READINESS.md` — read those before trusting any
other document's claims.

## Release & gates

| Doc | What it is |
|---|---|
| [`STATUS.md`](STATUS.md) | Live gate truth (G0–G4), current verdict |
| [`RELEASE_READINESS.md`](RELEASE_READINESS.md) | Go/No-Go review by release track |
| [`RC1_RELEASE_CHECKLIST.md`](RC1_RELEASE_CHECKLIST.md) | Owner steps to tag `0.1.0-rc1` (branch protection → RY-03 → G4) |
| [`VM_HARDWARE_VERIFICATION_CHECKLIST.md`](VM_HARDWARE_VERIFICATION_CHECKLIST.md) | G4 live VM/hardware procedure (G4-1…G4-8) |
| [`G11_VM_EVIDENCE_MATRIX.md`](G11_VM_EVIDENCE_MATRIX.md) | V1–V15 evidence status vs fixture proof |
| [`BRANCH_PROTECTION.md`](BRANCH_PROTECTION.md) | Required-checks ruleset setup |
| [`TEST_RESULTS.md`](TEST_RESULTS.md) | Dated test evidence for the current candidate (suites, CI, fixes) |
| [`G08_RUNTIME_MEASUREMENTS.md`](G08_RUNTIME_MEASUREMENTS.md) | Runtime RAM/slice/GPU measurements (in-progress evidence) |

## Features & architecture

| Doc | What it is |
|---|---|
| [`PRODUCTION_FEATURE_MATRIX.md`](PRODUCTION_FEATURE_MATRIX.md) | Per-feature maturity/defaults/evidence inventory |
| [`PRIVACY_DATA_FLOW_ASSESSMENT.md`](PRIVACY_DATA_FLOW_ASSESSMENT.md) | Traced data stores + outbound-flow inventory (G09) |
| [`RAYANOS_MASTER_IMPLEMENTATION_PLAN.md`](RAYANOS_MASTER_IMPLEMENTATION_PLAN.md) | Phase 1/2 workstreams A–I |
| [`PHASE1_FEATURE_PRODUCTIONIZATION_BACKLOG.md`](PHASE1_FEATURE_PRODUCTIONIZATION_BACKLOG.md) | Promotion backlog (AGENTS.md 8-step rule) |
| [`PHASE1_RAYAN_CONNECT_BACKLOG.md`](PHASE1_RAYAN_CONNECT_BACKLOG.md) | Rayan Connect ecosystem backlog |
| [`../macubuntu/ARCHITECTURE.md`](../macubuntu/ARCHITECTURE.md) | macubuntu/Celina architecture |
| [`../macubuntu/LIMITATIONS.md`](../macubuntu/LIMITATIONS.md) | Honest capability ceilings |

## Operations

| Doc | What it is |
|---|---|
| [`OPERATIONS_RUNBOOK.md`](OPERATIONS_RUNBOOK.md) | Diagnose, safe mode, rollback/uninstall, backup, escalation |
| [`../macubuntu/ops/DEPLOY.md`](../macubuntu/ops/DEPLOY.md) | Staged ops-layer rollout & rollback |
| [`AGENT_HANDOFF_CURRENT.md`](AGENT_HANDOFF_CURRENT.md) | Current agent handoff / repo state |

## Phase 2 traces (historical, re-verify before trusting)

`PHASE2_BASELINE.md`, `PHASE2_P2_00_BASELINE_REVIEW.md`,
`PHASE2_P2_01_VOICE_TRACE.md`, `PHASE2_P2_05_TRUSTED_PATH_TRACE.md`,
`PHASE2_RAYAN_CONNECT_TRACE.md`, `PHASE2_OVERCLAIM_REVIEW.md`,
`PHASE2_SUPPLEMENT.md` — point-in-time traces; claims older than the
current candidate SHA must be re-verified (see `STATUS.md`).

## Decisions & baselines

`decisions/` (wave-0 decisions, licence provenance), `BASELINE_792FEB9.md`
(baseline snapshot), `LICENSE_DECISION.md`, root handoffs
(`../OPENCODE_NEXT_AGENT_HANDOFF.md`, `../PHASE1_AGENT_HANDOFF.md`).
