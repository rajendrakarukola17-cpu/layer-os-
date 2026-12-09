# Phase 1 continuation: measured desktop performance

**Status: planned / not implemented; production remains NO-GO.** The user
requested this performance workstream as part of continuing Phase 1. It builds
on existing code rather than presuming the foundations need to be replaced.
It does not replace admission, writer coordination, recovery, security, model
integrity, the known release-source copy race, or the coordinated Gear runtime
backlog. Those safety and validation tasks continue in parallel. Performance
work should be scoped and reviewed separately from unrelated changes; do not
commit, merge or deploy without the user's authorization.

## Evidence identity and existing foundations

The user's supplied review references a GitHub `main` commit `8cf7b5c` dated
December 8, 2026. That external review and commit were **not independently
verified** here. The active local project inspected for this planning update is
`/home/user/RayanOS`, branch `local/phase1-foundation`, base HEAD
`cbcac8341e8e0b751087ee135ec37735e6c4942b` with substantial uncommitted
changes. Its locally cached `main` and `origin/main` are at the same base; no
remote was contacted. Neither that base SHA nor the external review identifies
the current dirty working tree or an approved release candidate.

A brief source check located `stages/32-low-latency-kernel.sh`,
`stages/33-preload.sh`, `stages/35-memory-zram.sh`, `stages/50-power.sh`,
`system/zram` and `system/ananicy.d`. Stage 35 contains tiered ZRAM / zstd
configuration; Stage 50 contains PPD-versus-TLP selection logic; Stage 33 has a
preload enable switch and skips installation when its detected disk transport
is `nvme`. This establishes only the presence of source logic, not activation,
correctness on every disk topology, effectiveness, or a performance improvement.
Inventory the current hardware detection, ZRAM, preload, kernel, power,
scheduler/scx, desktop, Celina, systemd and diagnostics paths and deployed
configuration before designing replacements. Do not assume that a listed service
is running, that a kernel or scheduler improves app launch, or that a proposed
Guardian or benchmark framework is entirely absent without a fuller audit.

## Local arithmetic increment (fixture evidence only)

The L0 arithmetic path now avoids importing SymPy for a bounded subset of exact
integer expressions. Two existing timing assertions passed in separate fresh
sandbox processes, but this is not representative hardware benchmarking or a
latency guarantee. More complex expressions still use the old evaluation path,
which is not bounded by the new fast-path limits. See
[progress and regression results](../../../Work_Notes/PHASE_1_PROGRESS.md).

## Ordered work list

### P0 — Performance baseline and Performance Lab

- Establish an as-is benchmark on **authorized, representative target hardware**
  before applying performance tuning. For preliminary work on the dirty tree,
  identify the full tested tree and configuration; release comparisons require
  an exact candidate SHA and artifacts, not an assumed `main` revision.
- Define repeatable workload, sample count, warmup, cold/warm/repeated app
  launch methodology, power state, thermal state, background load, cache state,
  desktop/session, storage, RAM, CPU/GPU, OS/kernel and installed software.
  Record boot-to-usable desktop, app launch/switch latency, idle CPU/RAM, GNOME
  frame pacing or a documented responsiveness proxy, desktop responsiveness
  during Celina model activity, and suspend/resume reliability. Collect p50 and
  p95 with sample counts and raw data; compare baseline to each change and
  report regressions, noise, uncertainty and unsupported metrics honestly.
- Avoid disruptive cache clearing, service changes, reboot/suspend or workload
  stress on a user's real machine without explicit authorization; use suitable
  disposable test environments first. VM measurements are not proof of target
  hardware behavior. Performance tooling must not upload sensitive data by
  default. No speed claim until representative measurements support it.

### P1 — Performance Guardian, monitor first

- Inventory existing controllers and conflicts; consider a small, low-overhead
  observer for CPU load/runnable pressure, available RAM/PSI, swap/ZRAM, disk
  I/O pressure, desktop responsiveness, Celina/model process resource use,
  battery and thermals where supported. Detect unsupported or stale metrics;
  do not invent healthy readings. Avoid assuming Ollama is present or that it
  and llama-server have identical APIs.
- First provide local measurements and recommendations, not automatic changes.
  Establish overhead, opt-in/consent, privacy-safe diagnostics, retention and
  access control. Define ownership, interactions with systemd, existing power
  managers/schedulers and the Gear lifecycle manager, then independently review
  the privilege and failure model.
- Only after metrics and boundaries are reliable, consider conservative,
  reversible, opt-in policies: protect interactive work during app launches and
  AI generation; stop optional warming under memory pressure; defer indexing or
  maintenance until idle; reduce optional background work on low battery; and
  collect actionable diagnostics when the desktop stutters. Specify thresholds,
  hysteresis, resource caps, rollback, manual override, safe defaults, reboot/
  crash behavior and tests. Never compromise approvals, user data or recovery.

### P2 — Review and improve existing preload stage

- Start with `stages/33-preload.sh` and measure the existing package, storage
  detection, enable switch and NVMe skip. Do not bypass that skip or expand
  preloading to every app merely for a presumed benefit. Check SATA, NVMe,
  layered/virtual disks and unknown transport on real supported systems before
  changing the policy.
- Evaluate a RayanOS-level Launch Optimizer only if benchmarks show a real need:
  locally learn recent/frequent and post-login usage with explicit consent;
  warm only selected resources when CPU, I/O and RAM have headroom; stop under
  pressure; avoid silently launching full applications. Measure cold, warm and
  repeat launch latency and background resource cost, with a clear disable/
  cleanup path. Treat app usage history as sensitive: minimize, protect, bound
  retention, and allow inspection and deletion. Prefer adapting existing
  infrastructure over another generic preload service.

### P3 — Coordinate Celina with interactive desktop work

- Connect desktop-pressure observations and admission to the **same** model
  lifecycle ownership described in the [Gear runtime backlog](../features/celina/docs/PHASE1_RUNTIME_COORDINATION_BACKLOG.md),
  rather than adding an independent model loader or controller. Preserve lazy
  startup; do not automatically load all models at login.
- Measure desktop latency/frame pacing, peak host and device memory, swap/PSI,
  and AI latency under supported concurrent workloads across 8/16/32 GB tiers.
  Define bounded and reversible admission, concurrency or background-work
  adjustments only after observing behavior. Account for CPU/GPU allocations,
  process crashes and missing observations; snapshots are not reservations.
  Avoid killing user work, silently changing conversation state, bypassing
  approvals, or claiming desktop smoothness without hardware evidence.

### P4 — Perceived-speed polish

- After the baseline, evaluate animation timing, launcher response, window
  transitions and focus behavior against measured interaction latency and user
  feedback. Preserve accessibility and reduced-motion preferences, correct
  focus, desktop usability and reversibility. Do not add a collection of GNOME
  extensions or claim a macOS/Nothing OS equivalence without supporting data.

## Guardrails and completion criteria

- Do not disable security mitigations, force laptop performance governors,
  preload every application, auto-load Celina models at login without safe
  hardware-aware admission, or add a custom kernel without evidence that it
  addresses the measured bottleneck. Treat low-latency kernels and other tuning
  as optional experiments, not automatic improvements.
- Keep monitoring and later control changes reviewable, bounded, reversible and
  independently tested; respect existing PPD/TLP and service ownership rules,
  fail-closed security and release gates. Maintain data backup/recovery and the
  ability to disable the feature without damaging the user's desktop.
- Record baseline and per-change results with raw evidence, model/runtime and
  artifact identities, actual workload/environment, latency distributions and
  resource tradeoffs. Require safety, privacy, accessibility, regression,
  failure-injection, representative hardware and recovery sign-off before
  treating any adaptive policy as release-ready. Update the
  [production readiness tracker](../../PRODUCTION_READINESS.md) and the
  [Phase 1 progress record](../../../Work_Notes/PHASE_1_PROGRESS.md) as evidence
  is obtained. Planning or passing fixture tests alone cannot satisfy these gates.
