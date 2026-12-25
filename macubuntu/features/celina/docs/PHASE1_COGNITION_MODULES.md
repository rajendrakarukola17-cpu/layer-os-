# Phase 1 — Cognition specialists: per-module verification (2026-12-09)

The registry carries 9 cognition specialists (`specialist_registry._COGNITION`),
all `status="execution"` with empty `model_path`. This document records, per
specialist, its backing module, manifest classification, production importers,
and fallback behavior verified by fixture execution. Guard:
`macubuntu/tests/test_phase1_cognition_modules.py`. Registry-level facts
(`cognition_stubs() == []`, symmetric-conflict invariant) are pinned by the
same test. Registry status and trigger metadata do not establish that a model
can be selected or run.

## Production reachability (traced; not a readiness claim)

- Router `ask()` calls `_agent4_maybe_escalate()` only after Tier 1, Tier 2,
  and Tier 3 decline. `CELINA_ESCALATION` defaults to `"none"`, so neither
  escalation branch runs on the default path. `CELINA_ESCALATION=orchestrator`
  opts into `MetaOrchestrator.orchestrate()` at that final fallback point;
  exceptions and ordinary failure degrade to the no-match reply. This is
  implemented opt-in wiring, **not** a default-enabled or hardware-validated
  cognition pipeline.
- In that opt-in path the orchestrator directly uses `WorldModel`,
  `SymbolicVerifier`, `CausalDebate`, `TheoryOfMind`, `NarrativeAgent`, and a
  lazily imported `ReAcTree`; it also receives the specialist dispatcher.
  Direct module use is distinct from selecting those registry entries as
  standalone models.
- `dispatch.select_specialist()` excludes entries with empty `model_path` from
  its default pool. Therefore the nine registry cognition entries are not
  independently model-dispatched merely because their status is `execution`.
  The registry's `candidates_for()` helper is not the dispatch selection path.
- `world_model.py` hosts two classes: the cognition `WorldModel`
  (used by the orchestrator) and `OSWorldModel` (hardware/headroom context
  the router briefing builds). They are easy to conflate; only the former is a
  cognition specialist.
- `evolution_daemon` and `embodied` have **zero** importers in `celina_pkg`:
  they are not reachable from these production paths today, whatever their
  registry status says.

## Per-module table

| Specialist | Backing module (class) | Manifest class | Production importers | Verified fallback (no optional deps/models) |
|---|---|---|---|---|
| `world_model` | `world_model.py` (`WorldModel`) | core | `autonomy.engine`, `meta_orchestrator`, `router` | `awpredict` absent → `predict(state, action) == (state, 0.0)` identity, surprise 0.0 |
| `causal_debate` | `causal_debate.py` (`CausalDebate`) | core | `meta_orchestrator` | No debaters → `{confidence: 0.5, counterfactual: None}`; fake debaters combine deterministically (sequential under 12 GB) |
| `tom` | `tom_agent.py` (`TheoryOfMind`) | core | `meta_orchestrator` | No backend / empty input / raising backend → all-`None` (never fabricates mental states) |
| `evolution` | `evolution_daemon.py` (`EvolutionDaemon`) | optional | — none — | Outside 02:00–03:59 window → `[]`; inside window below threshold → `[]`; safety gate rejects destructive/empty diffs |
| `planner` | `planner/reactree.py` (`ReAcTree`) | experimental | `meta_orchestrator` (lazy), `planner` pkg | Pure decomposition: builds pending tree, executes nothing |
| `symbolic_verifier` | `symbolic_verifier.py` (`SymbolicVerifier`) | core | `meta_orchestrator` | Default-deny: unknown actions denied; hard-denied patterns (`rm -rf /`, DROP TABLE, …) denied; read-only allowlist allowed; z3 used only for budget arithmetic when installed |
| `embodied` | `embodied.py` (`EmbodiedCoordinator`) | optional | — none — | Refuses without `CELINA_EMBODIED=1` (`embodied_disabled`); then wrong-shape and no-backend refusals, in that order |
| `meta_orchestrator` | `meta_orchestrator.py` (`MetaOrchestrator`) | core | `router` (env-gated, lazy) | No main brain/dispatcher → `L5_failed`/`model_unavailable` with honest cognition metadata; high-stakes action → `L5_blocked`/`symbolic_verification_failed` before any dispatch |
| `narrative` | `narrative.py` (`NarrativeAgent`) | core | `meta_orchestrator` | No backend, empty text, or non-`creative` briefing → prompt unchanged |

## NOT VERIFIED

- Behavior with the optional components actually installed (`awpredict`,
  `z3-solver`, `apscheduler`): fallback paths only were exercised here.
- `orchestrate()` against a real main brain/dispatcher (only `None`
  collaborators and the verifier block path were exercised).
- `OSWorldModel` hardware-probe accuracy on real machines (router-used,
  separate from the cognition `WorldModel` above).
- `planner.task_graph` / `planner.tree_planner` (used by `dbus_service` /
  `state_ops`): sibling modules, not the cognition `planner` entry.
- `evolution_daemon.schedule()` (starts a real APScheduler if installed;
  deliberately never called here) and `embodied` with a real GUI executor
  behind both guards.
