# RayanOS repository review and Phase 1 continuation plan

**Verdict: NOT PRODUCTION-READY / NO-GO.** This is an initial repository-wide
inventory and risk-directed review, not an exhaustive manual audit. It includes
new mock-only reproductions as well as earlier fixture evidence. No code fix or
production operation was made as part of this review.

## Scope and method

- Reviewed the active local working project `/home/user/RayanOS`, branch
  `local/phase1-foundation`, base HEAD `cbcac8341e8e0b751087ee135ec37735e6c4942b`.
  It contains substantial uncommitted changes; the base SHA is **not** the
  identity of the working tree. No remote was contacted. The user's previously
  cited remote SHA has not been independently verified.
- Inventoried **1,250 regular files** at scan time, excluding Git metadata and
  generated/cache directories. Checked **789 Python files** with Python 3.13
  `ast.parse`, **32 JSON files** with `json.loads`, **65 Bash scripts** with
  `bash -n`, and parsed **13 YAML** and **5 TOML** files: no syntax errors
  reported. This checks syntax only—not correctness, shell safety, dependency
  compatibility, JS/YAML/systemd semantics, runtime paths or installation. No Git LFS pointer content was
  found in the scanned files; this does not mean required model files exist.
  [Inventory](../../Work_Notes/rayanos-file-inventory.csv) ·
  [scan script](../../Work_Notes/rayanos-repository-scan.py) ·
  [scan results](../../Work_Notes/rayanos-repository-scan.log).
- Manually inspected selected high-risk code for model dispatch/lifecycle,
  retrieval, approvals, user data and recovery, installer/updates, service
  configuration, model supply chain, optional features and release evidence.
  Not every file received line-by-line human review. New behavior probes used
  disposable checkout/home directories, fake models and mocks; Internet socket
  creation was blocked. They are not real inference or hardware evidence.
- Earlier selected test results were not full CI: a broader run had **362
  passed, 1 failed, 13 deselected**; excluding that known failure and the same
  13 socket-dependent cases yielded **362 passed, 14 deselected**. After this
  review, the R01 source fix received a separate selected offline run with
  **823 passed, 1 skipped, 14 deselected**. Three pytest configuration warnings
  reflected unavailable/disabled plugins. These runs do not establish CI,
  target hardware or a candidate release.

## Findings, ordered by suggested attention

Priority here is provisional engineering triage, not an independently assigned
security severity. **Reproduced** means only the stated fixture or probe; it
must not be confused with a production-hardware reproduction.

### R01 — Invalid RAM inputs can bypass dispatch guards

**Reproduced with fake runners; subsequently fixed in current source and fixture-tested.**
At review time [`dispatch.py`](../macubuntu/features/celina/celina_pkg/dispatch.py)
validated post-sleep callback results but did not equivalently validate initial
available RAM or explicit candidates' minimums. With no real server or model,
`NaN`/positive infinity as available RAM and `NaN` as a candidate minimum led
to a fake specialist run. A `NaN` available value also bypassed the multi-turn
guard and caused fixture sleep/run/wake despite `multi_turn=True`.
[Original probe](../../Work_Notes/rayanos-dispatch-invalid-ram-probe.py) ·
[results](../../Work_Notes/rayanos-dispatch-invalid-ram-probe.log).

The subsequent fix rejects missing/non-finite/negative, boolean and non-real
RAM facts before brain lifecycle actions; valid numeric zero remains allowed.
It also applies the numeric rules to post-sleep callback results, attempting a
wake on invalid results. The direct selector now raises `InvalidRamValue` for a
matching invalid candidate, while dispatch returns an insufficient-RAM result;
numeric strings previously accepted in candidate/callback values are now
rejected. The previously tested implementation and its test later disappeared
from the workspace for an unknown reason; they were reconstructed and re-tested.
The earlier 85/823 results do not validate this reconstructed candidate. The
latest selected offline suite passed 336 with 1 skipped, 5 deselected and 3
plugin warnings; see [progress](../../Work_Notes/PHASE_1_PROGRESS.md) and
[the new log](../../Work_Notes/phase1-cleanup-ram-combined-final.log).
The visible router obtains host RAM from psutil or `/proc`, and validated YAML
registry entries have their own numeric checks; the original probe did **not**
show a normal production caller actually supplies invalid values. Snapshots are
not reservations, GPU behavior and real hardware remain unverified, and this
fixture fix is not full CI or a production release pass.

### R02 — Gear 0.5 can accept health without verifying the served model, and suppresses cleanup errors

**New; reproduced with a fake server.**
[`gear05.py`](../macubuntu/features/celina/celina_pkg/gear05.py) defaults to
port 8081, calls `health()`, and sends chat without calling `ready_for()` or
`served_model()` on that branch. A fake healthy server advertising a different
model was used for the response; no identity check occurred. In a separate fake
case `unload()` raised and the function still returned a successful response.
[Probe](../../Work_Notes/rayanos-gear05-lifecycle-probe.py) ·
[results](../../Work_Notes/rayanos-gear05-lifecycle-probe.log).

A reachable endpoint is not proof of the selected model or ownership. The probe
does not establish how the actual pinned llama-server handles a wrong model
name, nor that an external process was terminated or that real memory remained
resident. Trace port ownership, model identity, cleanup outcomes and downstream
fallback before deciding a fix. Add fake and authorized real-server tests and
coordinate this with the planned single lifecycle owner. A subsequent isolated
investigation found that a live owned child plus a model-reporting endpoint does
not itself establish that endpoint belongs to the child, and a hypothetical
cleanup-uncertainty marker did not stop mocked escalation. A later narrow
routing increment honors an explicit no-retry field in selected same-turn paths;
Gear 0.5 itself still does not emit that field or confirm cleanup. Neither test
is evidence of a real port-race exploit or real memory retention. See the
[open lifecycle findings](../macubuntu/features/celina/docs/PHASE1_GEAR05_LIFECYCLE_FINDINGS.md).

### R03 — Gear 0 ONNX input IDs vary across Python processes

**Partially mitigated; embedding path remains open.** At review time
[`gear0.py`](../macubuntu/features/celina/celina_pkg/gear0.py) fed both embedding
and reranking ONNX paths token IDs derived from Python's randomized `hash()`.
Identical fixture input produced different IDs under `PYTHONHASHSEED=1` and `2`
with a fake ONNX session. The reranker now uses the existing deterministic
lexical fallback instead of unverified synthetic ONNX tokens and reports
`rerank: fallback`; this changes rankings and does not prove relevance quality.
The embedding ONNX path still uses synthetic IDs and its backend reporting is
not established as accurate. No stored vectors or database schemas were changed.
The real model tokenizers, input shapes, pooling and relevance outputs were not
tested; varying IDs do not prove a particular retrieval loss. Verify model
artifacts and trusted reference outputs, and plan old-vector compatibility
before changing the embedding path. [Original probe](../../Work_Notes/rayanos-gear0-hash-probe.py) ·
[results](../../Work_Notes/rayanos-gear0-hash-probe.log) ·
[latest selected regression](../../Work_Notes/phase1-gear0-rerank-fallback-regression-selected.log).

### R04 — Release-preparation source copy can miss a concurrent entry

**Previously reproduced; still open.** The unintegrated
[`release_prepare.py`](../macubuntu/features/celina/celina_pkg/release_prepare.py)
prototype relies in part on metadata change checks. In a fixture, a file added
while a directory was being listed was omitted from the copied candidate, yet
`READY.json` was produced. The existing race test failed **9 of 12** isolated
reruns; directory timestamp/size samples often did not change in this test
environment. See [progress evidence](../../Work_Notes/PHASE_1_PROGRESS.md) and
`phase1-source-race-repeat-1.log` through `-12.log`. This is not proof that the
normal installer uses the prototype. Do not treat its READY marker as a
consistent/authenticated snapshot or integrate it until the design and tests
are fixed and independently reviewed.

### R05 — Optional n8n unit invokes an unversioned `npx`

**Partially mitigated (version-pinned); integrity & runtime remain open.**
At review time [`celina-mcp-n8n.service`](../macubuntu/system/systemd/celina-mcp-n8n.service)
was labeled opt-in/default-off and had `ExecStart=/usr/bin/env npx -y n8n`, with
no version or artifact integrity in that command. Depending on the environment,
`npx` may use a local/cache package or obtain a package at execution time; this
was not run or installed in this review. It is a supply-chain and repeatability
risk for this optional path, not evidence that the service is enabled. Inventory
actual package resolution, credentials, network exposure, licensing and unit
activation, then design a version- and integrity-controlled, reviewable opt-in
path or keep it disabled; do not run it to establish readiness.

Subsequent update: `ExecStart` is now version-pinned to
`npx -y n8n@2.50.14` with its npm tarball SHA-256 recorded in
[`download-locks.sha256`](../macubuntu/system/download-locks.sha256)
(`mcp-n8n`; Sustainable Use License, non-OSI; requires Node `>= 24.0.0`). The
unit remains opt-in and disabled by default; `npx` does not verify tarball
integrity or transitive npm dependencies at runtime, and live execution remains
**NOT VERIFIED**.

### R06 — Writer exclusion, installation and data recovery are incomplete

**Known source and fixture evidence.**
[`writer_gate.py`](../macubuntu/features/celina/celina_pkg/writer_gate.py) covers
cooperating writers only. The earlier pre-import experiment exposed wrong-root
and exec-descriptor gaps; normal config import can still create/chmod paths
before a writer lease, including symlink-following chmod. The exact `DRY_RUN=1`
import fix is narrow, not a production admission barrier. App, venv, units and
data are not one transaction. Review the partial
[storage ownership map](../macubuntu/features/celina/docs/PHASE1_STORAGE_OWNERSHIP.md)
and [writer coordination](../macubuntu/features/celina/docs/PHASE1_WRITER_COORDINATION.md);
maintain both distinct memory stores and operator overrides. Require a reviewed
admission/drain protocol, crash durability and tested coordinated backup/restore
before enabling dangerous migration or maintenance.

### R07 — Some recovery and upgrade functions intentionally remain disabled

**Known source observation.** Legacy standalone update apply/cleanup/rollback,
state import apply, Gear 0 checkpoint restore and DB cutover apply are disabled
in current code because safe coordination and recovery are not complete. This
is a useful safety boundary but also a functional production blocker. Old
bundles, older binaries and lower-level direct write helpers are not disabled
by changing the current CLI. The separate signed update workflow is not
certified by this finding. Do not re-enable these paths for a demo; build and
validate replacements on disposable data and VMs.

### R08 — Model supply-chain, identity and status are not fully established

**Known source observation.** `models/pins.proposed.json` contains 32 proposed
entries marked BLOCKED, with missing SHA-256 and unverified license values;
this is not evidence that all 32 are active or that every other artifact is
unpinned. Multiple catalogs/selectors and lifecycle implementations remain.
Gear 0 `backend_status()` reports its router as `gguf` based on file existence,
and other status calls can initialize ONNX sessions. File existence, integrity,
server readiness, loaded/resident state and successful inference must be
separate observations. Provision trusted artifacts and provenance and test real
pinned runtime behavior before promotion.

### R09 — Cognition status and documentation conflict

**Known source discrepancy.** `models/README.md` and the registry module's
opening docstring describe nine cognition entries as reserved. The current
[`specialist_registry.py`](../macubuntu/features/celina/celina_pkg/specialist_registry.py)
and checked-in `models.yaml` mark corresponding entries `execution`; they have
various empty model paths and fallback descriptions. Registry status alone does
not prove an operational independent model or establish dispatch reachability.
Trace actual selectors and orchestration, then reconcile documentation and
feature status individually, without assuming either blanket claim is correct.

### R10 — Approval, clipboard and voice have important qualification limits

**Source observations; not a claim of current exploit.** The trusted-issuer and
broker-availability seams in `approval.py` currently return false, intentionally
preventing those approval paths from claiming trusted grants; this means the
complete production action flow remains unavailable/unverified, not that
security should be bypassed. `LIMITATIONS.md` documents clipboard sensitivity
and mediation risks. Voice backend factories can select mocks, but the reviewed
`voice.py` transcription path rejects mock ASR by default and its Svara playback
path rejects mock TTS before trying fallback. Those are positive safeguards; UI,
other callers and real end-to-end speech still need verification.

### R11 — The optional CPU mitigation-disabling stage is a security tradeoff

**Source observation.** `stages/49-cpu-mitigations-off.sh` can add
`mitigations=off` when explicitly enabled; local defaults examined set
`ENABLE_CPU_MITIGATIONS_OFF=false`. The script's wording about a trusted machine
being safe and an estimated speed gain is not evidence of either safety or
performance on a target host. Keep this off by default, review user-facing
wording and require explicit risk review; never disable mitigations to chase
benchmark results.

## What is already useful

RayanOS has substantial foundations: hardware-aware configuration, ZRAM and
power/preload stages, desktop assets, Celina routing and fallbacks, model and
feature inventories, fail-closed approval seams, diagnostics, fixtures, and a
16-gate readiness tracker. Source includes safeguards such as disabled unsafe
legacy operations and mock-ASR rejection on the reviewed voice path. These are
valuable starting points—not proof of a clean install, supported hardware,
complete security, effective rollback or production readiness.

## Recommended implementation order

1. **Stabilize immediate runtime boundaries:** R01 now has a narrow source fix
   and fixture regression evidence as described above; continue with R02 using
   isolated regression tests and a reviewed fix, covering valid and invalid
   paths, downstream fallback and process ownership. Do not claim memory
   reservations or real GPU proof.
2. **Correct Gear 0 inference:** verify the real model/tokenizer contracts and
   reference outputs; keep degraded behavior honest and protect legacy vector
   compatibility. If trusted artifacts are unavailable, fail safely and label
   this as blocked, rather than inventing model semantics.
3. **Repair release-source consistency and recovery foundations in parallel:**
   reproduce R04 deterministically and design a safe source snapshot, not just
   a timestamp patch. Continue complete writer inventory, admission, interrupted
   installation and coordinated data backup/restore with fault injection.
   Preserve the existing disabled operations and the old project/backups.
4. **Secure and reconcile feature/supply-chain paths:** review opt-in n8n and
   mitigation stage, model pins, approval/clipboard boundaries, feature defaults,
   voice status and cognition registry/documentation. Create the planned feature
   matrix only from verified entry paths; optional features may stay off.
5. **Integrate one runtime lifecycle owner:** canonical model identity,
   explicit states, policy and concurrency with measured host/device headroom;
   Gear 0/0.5/Main Brain/specialists must not compete as independent owners.
   Preserve lazy startup and user consent. See the
   [runtime backlog](../macubuntu/features/celina/docs/PHASE1_RUNTIME_COORDINATION_BACKLOG.md).
6. **Validate before performance tuning or release:** baseline with honest
   p50/p95 measurements; then clean-install, systemd, crash/recovery, security,
   model inference, desktop and 8/16/32 GB supported hardware tests. Follow the
   [performance plan](../macubuntu/docs/PHASE1_PERFORMANCE_CONTINUATION.md),
   [feature backlog](PHASE1_FEATURE_PRODUCTIONIZATION_BACKLOG.md) and existing
   [16 release gates](../PRODUCTION_READINESS.md). Finalize scope, accountable
   owners, exact candidate and artifact identity, independent review and sign-off.

These streams overlap; data safety, security and recovery should not wait for
model optimization. The user must authorize any real system changes or live
hardware testing. No commit, push, deployment, service change, real model
execution or user-data migration is authorized by this report.
