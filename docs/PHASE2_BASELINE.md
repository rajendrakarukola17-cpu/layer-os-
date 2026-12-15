# RayanOS Phase 2 — baseline comparison (2026-12-10, first Phase 2 artifact)

Status: **baseline only — no Phase 2 work package is complete; Phase 2 is
not release-verified.** Companion: `PHASE2_SUPPLEMENT.md` (preserved
verbatim). Written per the supplement's instruction: compared against
current source and `Work_Notes/PHASE_1_PROGRESS.md` first; completed
Phase 1 work is not repeated; historical findings are not assumed
current. The supplement's referenced historical artifacts
(`rayanos-phase2-deep-review-and-plan.md`, file catalog, review leads,
red tests) are **not present in this workspace** (checked workspace
root and `RayanOS/`); their contents are not invented here — where the
supplement's "Current interpretation" column makes a claim, it was
re-verified against source below. **This file is uncommitted pending
owner approval, like `PHASE1_COMPLETION_AUDIT.md` and
`PHASE1_UNINSTALL_OWNERSHIP_AUDIT.md`.**

Tree identity for this baseline: `main` @ `c81d018`
(tree `7ed8435d…`), 59 ahead of `origin/main`, not pushed; working
tree clean except the uncommitted audit/supplement docs. Phase 1
blockers remain visible throughout (see `PHASE1_COMPLETION_AUDIT.md`
gate table; 0/16 PASS, NO-GO).

## P2-00 — Baseline and contract — NOT DONE (this doc is its first artifact)

- **Source:** `PRODUCTION_READINESS.md` (16 gates, owners UNASSIGNED,
  candidate UNASSIGNED), `RAYANOS_MASTER_IMPLEMENTATION_PLAN.md`
  (status header itself stale — still describes `local/phase1-foundation`
  @ `cbcac83` dirty tree; identity lines need reconciliation, not done),
  `WAYLAND`/version assumptions scattered in stage scripts
  (Ubuntu 26.04 tuned, GNOME Shell 46–51 ranges in extension metadata).
- **Evidence:** none ratified. No supported-version/hardware contract,
  no default offline/cloud decision record, no user-journey list has
  owner sign-off. Stage 00 gates *enforce* floors at install time
  (OS ≥ min, RAM/disk minima, arch/fstype allowlists, fixture-verified)
  — enforcement exists, ratified contract does not.
- **Remaining:** owner decisions (scope, supported matrix, offline/cloud
  defaults, journeys) — cannot be agent-decided. Old-work preservation:
  `Previous_Work/` untouched throughout Phase 1 ✓.

## P2-01 — Real and truthful voice — GUARD VERIFIED, REAL PATH UNVERIFIED

- **Source:** `celina_pkg/voice.py` — `transcribe_with_emotion`
  (line 1573) defaults `allow_mock=False` and raises
  `ModelNotAvailable` when the selected backend `is_real()` is false
  (1584-85); SenseVoice → faster-whisper fallback chain (1562);
  warm Whisper worker subprocess (1206+); Silero VAD ONNX (258);
  `--lang` CLI surface (1741).
- **Evidence:** `test_voice_runtime_real_guard.py` (mock absent ⇒
  raises; `allow_mock=True` is explicit test opt-in),
  `test_sensevoice_mock.py` / `test_svara_mock.py` (timeout fail-closed),
  `test_emotion_roundtrip.py` (mock-only, explicitly allow_mock=True).
  All fixture-level: **no real audio, no pinned ASR/TTS assets**
  (models BLOCKED/absent), no install-order/CLI/consent verification
  on a real install.
- **Remaining:** pinned real backends (G07), VM V13 real-audio runs
  (EN/TE/HI), consent/asset-path audit on an installed system.
  Fixture/mock speech can currently **not** be mistaken for real
  speech on the guarded path ✓ — that part of the package goal holds.

## P2-02 — Semantic memory — IDENTITY GUARDED, INDEXING STEALTH GAPS OPEN

- **Source:** `gear0.py` `embed()` (deterministic SHA-256-derived
  fallback vectors, `EMBED_DIM=384`, line 140), `cache_store`
  (float32 blob encode, `EMBEDDER_ID`-stamped v2 rows, **no try/except
  — failures propagate** ✓), `cache_lookup` (126-…: float32-or-JSON
  decode, length gate at 533, embedder-id filter at 516-518).
- **Evidence:** hash-seed determinism + L1 versioning fixture tests
  (Windows + Linux); cross-embedder comparison prevented by filter;
  legacy rows ignored untouched. **Gap found in this baseline read:**
  `cache_lookup` *silently skips* undecodable/wrong-length rows
  (`continue`, lines 525-534) with no counter/log — indexing/storage
  corruption is invisible to operators (miss telemetry records only
  best similarity). Dual-format decode (float32 vs JSON list) is
  sniffed by `blob.startswith(b"[")` heuristics.
- **Remaining:** tokenizer/neural correctness (NOT VERIFIED, no
  artifacts), failure surfacing for corrupt rows, reviewed
  reindex/rollback procedure (legacy retirement prototype exists,
  fixture-only; enablement held Q6=C). Never auto-migrate ✓ current.

## P2-03 — Installer and operations — SAFEGUARDS FIXTURE-PROVEN, TRANSACTION UNPROVEN

- **Source:** `install.sh` orchestration (19 stages, traced defaults),
  `core/common.sh` helpers + snapshot/rollback system,
  `install_coordinator.py` journaled prototype, ops layer
  (`install_features.sh` + markers + `rollback.sh`).
- **Evidence:** 19/19 stage dry-runs fixture-verified; coordinator
  crash-classification fixture/WSL-proven; snapshot restore
  hash-verified in mechanism. Uninstall preservation: **not safe**
  (see uninstall audit — receipt redesign pending, D-06 held).
- **Remaining:** whole app/venv/units/services/data transaction on a
  real VM (V1/V7/V8), repeat-install and failed-copy drills, health
  alignment (`--doctor`/verify layer vs runtime truth).

## P2-04 — Database ownership and cutover — INVENTORIED, CUTOVER DISABLED

- **Source:** `PHASE1_STORAGE_OWNERSHIP.md` (machine-checked
  inventory over the storage/export modules: every opener +
  `.db` literal **in that scope** named, incl. the two distinct
  `cache.db` files and orphan `iot.db` with no live owner),
  `gear0_storage.py` checkpoint list, `db_migration.py` (apply disabled).
- **Evidence:** inventory guards pass in the 390-test cluster;
  WAL-safe snapshot/restore-to-sandbox rehearsals pass. The two
  legacy `memory.db` stores are kept **separate by path rule**
  (config `DB_PATH` vs gear0_storage roots) — no merging anywhere.
- **Remaining:** coordinated cutover/interruption/reverse-rollback
  *execution* (design + disabled apply exist; live migration needs
  reviewed plan + backups + explicit authorization — none given);
  WAL/SHM behaviour under real concurrent writers (V10).

## P2-05 — Trusted action path — FAIL-CLOSED TODAY, TRUSTED PATH UNPROVEN

- **Source:** protected `approval.py`/`evidence.py` untouched this
  session (pins verified 6/6 previously); `approval_broker_daemon.py`
  (default-off broker, exists); D-Bus peer-UID checks in
  `dbus_service.py`; Tier-2 gating incl. files_office mutation tools
  (parity-gate enforced in Stage 00's real Python check).
- **Evidence:** extensive fail-closed fixture coverage (broker
  mandatory Tier-2, denial paths, mock-approval-is-not-a-grant tests
  in suite); **no real trusted issuer→broker→executor chain has been
  demonstrated** end-to-end (G06 BLOCKED). Token delivery design
  exists (`PHASE1_TOKEN_DELIVERY_DESIGN.md`, Q5=A design-only).
- **Remaining:** reviewed trusted integration per design + VM
  replay/cross-user/audit drills (V6/V12). Mock approval remains
  non-authoritative ✓ by construction today.

## P2-06 — Desktop and continuity — CODE EXISTS, SUPPORT UNPROVEN

- **Source:** stages 20/25/40/45/60 (appearance/dock/continuity/apps/
  extras), `system/gnome/extensions/celina-island@…`, `continuity.py`,
  `ios_ancs.py`, `macos_glue.py`, Stage 99 verification (1177+ lines
  of read-only checks).
- **Evidence:** dry-run/gate behavior fixture-verified per stage;
  Stage 99 dry-preview semantics pinned. **Zero** visual/session/
  reboot/device evidence on any supported version; existing
  VM/hardware checklist steps G4-1…G4-8 all NOT VERIFIED at an
  older baseline. Apple-protocol claims: none made (Tier B isolated,
  machine-checked reachability only).
- **Remaining:** VM plan V1/V2/V12/V13 + Rayan Connect audit
  (see §3) before any support claim.

## P2-07 — Models, performance and release — ALL BLOCKED/NOT STARTED

- **Source:** `models/pins.proposed.json` (32 BLOCKED — re-verified
  32/32 null hashes this session); `PHASE1_PERFORMANCE_CONTINUATION.md`
  (P0–P4 planned, nothing measured); no candidate, no CI-on-SHA, no
  signed artifacts.
- **Evidence:** 8 pins researched to digest level
  (`PHASE1_PINNING_RESEARCH.md`); 20 repos unresolved access failures
  (401, cause undetermined — not proof of token requirement);
  llama.cpp latest release has no binary assets (nightly selection
  needed). Performance: no baseline measurements exist anywhere.
- **Remaining:** pinning sign-off + downloads (Q11/Q12 held), small
  verified enabled model set (V5), target-hardware measurement
  (V14), exact-SHA CI/VM/sign-off/pilot (G10/G14/G16).

## P2-08 — Controlled modularization — BOUNDARY MAP EXISTS, NO SPLITS DONE

- **Source:** `macubuntu/docs/architecture/modules.manifest.json`
  (297 modules classified core/optional/experimental, 0 boundary
  violations, machine-checked) + `CELINA_MODULES.md`;
  `celina_rust/` exists (Gear-0 FFI hash/encode primitives,
  `catch_unwind`-guarded, 64 KiB input cap) — a prior Rust step,
  incomplete per supplement and **not** a verified production path
  (no evidence here of its runtime integration or benchmarks).
- **Evidence:** boundary test green in whole-repo run; no component
  split has been performed or needed for Phase 1 fixtures.
- **Remaining:** behavior/security contracts first (per package text);
  Rust expansion only on profiling evidence + reversible interface —
  none exists today. No rewrite started ✓.

## First Phase 2 increments proposed (within current approvals)

Everything currently held stays held (no wiring, downloads, VM, keys,
push, or commits without fresh approval). Proposed next, in order:

1. **P2-02 lookup failure surfacing** (small, fixture-testable): count/log
   skipped corrupt/wrong-length L1 rows in `cache_lookup` instead of
   silent `continue`. Present diff first (product code change).
2. **P2-01 voice trace** (read-only, cognition-style): factory/install
   order/asset paths/CLI/consent per backend, mock-guard coverage map.
3. **P2-00 contract questions** for the owner: supported versions/
   hardware, offline/cloud defaults, journey list, gate owners —
   recorded as decisions needed, not assumed.
