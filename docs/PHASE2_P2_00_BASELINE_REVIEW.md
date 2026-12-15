# Phase 2 — P2-00 baseline review (read-only, 2026-12-10)

Status: **read-only baseline review — no decisions taken, no code/config
changed, nothing committed.** P2-00 asks for an *agreed* contract
(supported versions/hardware, offline/cloud defaults, user journeys,
exact evidence identity, per-capability labels). This review establishes
what the code currently *enforces or claims* by default, where those
claims contradict each other or outrun evidence, and which decisions
only the owner can ratify. Phase 1 blockers remain visible throughout
(`PHASE1_COMPLETION_AUDIT.md`: 0/16 gates PASS, NO-GO).

## De-facto support contract in code today (verified by reading)

**These installer checks are refusal thresholds observed in code — they
are NOT a supported-hardware promise.** Ubuntu/GNOME compatibility,
disk requirements, and the 8/16/32 GB profiles below are recorded as
**UNVERIFIED** until tested per the VM plan; nothing in this table
ratifies them. Cloud access stays **off by default** in code, and any
future engagement requires explicit user consent first (stated here as
the requirement to ratify, not as a ratified contract).

| Dimension | Enforced/claimed in source | Source |
|---|---|---|
| Ubuntu | ≥ 24.04 hard gate; "26.04 recommended" | `core/common.sh:523,589-595` |
| Architectures | `x86_64 aarch64` only (hard gate) | `common.sh:524` |
| RAM | ≥ 8 GB hard gate; tiers 8/16/32 GB profiles | `common.sh:527`; `profiles/{8gb,16gb,32gb}.env` |
| Disk free | ≥ 5 GB hard gate; <20 GB advisory notice | `common.sh:531,629` |
| Root filesystem | ext4 / btrfs / xfs / zfs allowlist (hard gate) | `common.sh:533,653` |
| GNOME Shell | Island extension declares shell 46–51 | `celina-island@…/metadata.json` |
| Profiles | `default-8gb` (installer default), `macos-only`, `power-user` | `install.sh` + `profiles/*.env` |
| Cloud | Off by default: `WEB_COMMS` schema default `enabled: false`; cloud keys optional env settings, empty by default; cloud tier reachable only with a configured key/route | `config.py:409-424,458-459,588` |
| Local-first | Gear 0 fallback + Gear 0.5 owned-per-request; no model loads at login by default in tested paths | dynamic/trace evidence in Phase 1 audits |

## Contradictions and overclaims found (need owner decision, not silent edits)

1. **Ubuntu floor vs tuning target:** gates accept 24.04+, but stage
   notices and hardware detection are tuned/documented for 26.04
   (Stage 00 notice says exactly this). Is 24.04 *supported* or merely
   *not refused*? Undecided in any ratified record.
2. **GNOME shell-version claim vs code:** metadata declares 46–51,
   but pre-existing audit finding D-04 (VM checklist) documents a
   GNOME 50-specific API call (`card.easeAsync`) that will throw on
   GNOME 46. The declared range is currently **false evidence** —
   either narrow the metadata or fix the call; neither done.
3. **Disk floor vs real footprint:** 5 GB gate vs multi-GB models /
   flatpaks / backups the installer itself places — the gate measures
   installability, not operability. The 20 GB advisory exists but is
   not a gate; the contract should state which is the support promise.
4. **Tier labels vs measured tiers:** 8/16/32 profiles exist and are
   parsed, but no tier policy has measured evidence on hardware
   (runtime backlog §8/16/32 GB tiers remain hypotheses).
5. **Offline default is code-true but scope-ambiguous:** web comms off
   and cloud keys empty by default ✓, yet router Tier-3 cloud routing
   exists in code paths — "default offline behavior" needs a ratified
   statement of when/if cloud may engage (key presence? per-request
   consent? routing confidence?) before it can be promised.

## Capability labels (proposed vocabulary per supplement, current best fit)

| Capability | Label | Basis |
|---|---|---|
| Installer stages (dry-run/gates) | implemented + fixture-tested; **unverified** live | 19/19 fixture sweep; zero VM runs |
| Gear 0 decision layer | implemented (fallbacks), neural **blocked** | tokenizer NOT VERIFIED, no artifacts |
| Gear 0.5 worker | implemented (fixture), real runtime **blocked** | no binary/model in checkout |
| Main Brain / specialists | implemented (fallback paths), execution **unverified** | fake/no collaborators only |
| Cognition pipeline | implemented (default-off), **experimental** | env-gated orchestrator; fakes only |
| Voice | guard implemented, real backend **blocked** | mock-rejection fixture-verified; no assets |
| Desktop/continuity | implemented (code), support **unverified** | D-04 contradiction above |
| Rayan Connect | **not implemented** (proposal) | backlog only |
| Performance Lab/Guardian/Optimizer | **not implemented** | planning docs only |
| Admission/install transaction | prototype, **experimental** | default-off, unwired |
| Backup/sign/restore drills | prototype, sandbox-verified | in-place restore disabled by design |

## Decisions needed from owner (P2-00 cannot close without these)

1. Ratify or narrow the support matrix: Ubuntu (24.04 floor vs 26.04
   only), GNOME range (fix D-04 API use or declare 50/51 only in
   metadata), arches, RAM tiers actually supported, disk promise.
2. Offline/cloud default statement (when cloud may engage, consent,
   key handling) — code default is off; contract should say so.
3. User journeys list for Phase 2 verification (install → first run →
   voice/text → update/rollback → recovery), each mapped to VM-plan steps.
4. Named accountable owners per gate (all currently UNASSIGNED) and
   release-scope decision (which optional tracks are in first release).

## Evidence identity going forward (carried from VM plan, restated)

Every Phase 2 claim must record: candidate SHA + tree, clean-tree
proof, environment descriptor, snapshot-before-run, operator +
reviewer, retained logs. Fixture/WSL results are labeled as such and
never upgraded to VM/hardware evidence. **Phase 2 is not complete**
without the supplement's real integration + hardware evidence; this
review deliberately changes no defaults and claims no support level
beyond what the gate constants above literally enforce.
