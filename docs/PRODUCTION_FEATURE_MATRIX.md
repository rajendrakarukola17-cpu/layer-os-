# RayanOS production feature matrix (initial traced inventory, v1)

**Status: initial inventory — not a promotion decision and not release
evidence.** Overall release verdict remains **NO-GO**
([readiness tracker](../PRODUCTION_READINESS.md)); candidate SHA and
owners are unassigned. Every row's runtime availability is **NOT VERIFIED**
on real hardware unless its evidence cell says otherwise (fixture evidence
is labeled as such). Per `AGENTS.md`, a registry entry, manifest, or this
matrix never implies production readiness.

**Method / coverage limits:** traced on 2026-12-09 from the dirty working
tree (base `cbcac83`, not a candidate): `macubuntu/ops/features.registry.json`,
`specialist_registry.py`, `gear0.py`, `gear05.py`, `router.py` gear05_status,
voice progress records, installer/unit listings, and Phase 1 progress logs.
This v1 covers the Celina runtime + ops features below; it does **not**
audit every installer stage, GNOME extension, or desktop tweak individually.
Dimensions follow the backlog: importance (CORE/optional), maturity
(GA/BETA/EXPERIMENTAL/DEFERRED/UNAVAILABLE/DEPRECATED), runtime
availability, and NOT VERIFIED are recorded separately.

| Feature | Importance / maturity | Entry point & config authority | Default | Failure / degraded behavior (traced) | Evidence | Next evidence needed |
|---|---|---|---|---|---|---|
| Celina core package (`core` ops feature) | CORE / maturity NOT VERIFIED | Ops registry `core`; installer stages under `macubuntu/stages/`; venv under `~/.local/share/celina/app` | Installed by installer (no `default_enabled` flag) | Installer partial; legacy updater disabled fail-closed; no transactional upgrade | Fixture tests only (installer safety suite, Linux, earlier increments) | Clean-install + interrupt/rollback runs in disposable VMs on a candidate |
| Celina AI services (`celina-ai`) | CORE / NOT VERIFIED | Registry `celina-ai` (`default_enabled: true`, `enable_flag: ENABLE_CELINA`); units `celina.service`, `celina-daemon`, `celina-eventd` etc. rendered by installer | **On** (registry default) | Broker/approval seams fail closed when trusted issuer unavailable | Fixture tests (broker fail-closed, launch wrappers); live systemd NOT VERIFIED | Live systemd clean-install/restart evidence on candidate |
| Gear 0 decision layer (embed/rerank/route/extract) | CORE / degraded-by-design | `celina_pkg/gear0.py`; `CELINA_MODELS_DIR`, `CELINA_L1_THRESHOLD` | Always active (fallbacks) | Embed/rerank: deterministic lexical/hash fallbacks, status reports `fallback`; ONNX neural paths disabled (unverified token contracts). L1 cache versioned by `EMBEDDER_ID` (`l1_cache_v2`; legacy rows ignored/untouched). Route: GGUF if present else heuristic. Extract: regex (ONNX path unverified) | Fixture tests incl. hash-seed determinism + L1 versioning (Windows + earlier Linux); neural quality NOT VERIFIED | Verified tokenizer/reference vectors (separate approval); admission-coordinated legacy-table retirement per `PHASE1_GEAR0_VECTOR_REBUILD_PLAN.md` |
| Gear 0.5 short-task worker | CORE-adjacent / BETA-candidate | `celina_pkg/gear05.py` via `router.execute_gear05`/`escalate`; worker files in `MODELS_DIR` (manifest `WORKER_MODELS`) | Active when a worker file is present; else honest `model_unavailable` | Owned-per-request llama-server; identity-checked; confirmed cleanup or latched refusal (`cleanup_uncertain_models` in `gear05_status`) | Fake-server fixture tests (326/331-pass combined runs, Windows); real server/GPU NOT VERIFIED | Pinned llama-server runs on authorized hardware (load/chat/cleanup, memory measured) |
| Main Brain + specialists + dispatch | CORE / NOT VERIFIED | `main_brain.py`, `dispatch.py`, `specialist_registry.py`, `meta_orchestrator.py`; RAM measured via OS callback | Active | RAM inputs validated fail-closed; unknown post-sleep RAM not counted as reclaimed; cleanup-uncertain blocks same-turn retry | Fixture tests (dispatch RAM, routing); real model/GPU NOT VERIFIED | Real pinned-model load/switch measurements on 8/16/32 GB tiers |
| Cognition specialists (9 entries) | EXPERIMENTAL / NOT VERIFIED — traced 2026-12-09 | Registered `execution` with `model_path=""` + triggers/shapes (YAML and hardcoded agree; `cognition_stubs()` = []); dispatch default pool excludes empty paths, explicit candidates fail `model_absent`; `candidates_for` returns them but has no production caller; helpers reached via router/meta_orchestrator imports | **Off** (never dispatched by default) | Bench fallbacks claimed in notes; per-module behavior NOT VERIFIED | Characterization tests (`test_phase1_cognition_reachability.py`, 5 passed); stale docs corrected in registry/dispatch/README | Decide per-module promotion path (wire a real caller with empty-model handling, or keep inert descriptors); verify each bench module individually |
| Voice (ASR/TTS) | OPTIONAL / UNAVAILABLE-until-verified | `voice_backends.py` factory via router; Stage 70 optional pip (unpinned) | Mock fallbacks must never be presented as real speech (normal transcription rejects mock backend) | Degraded/unavailable status required; real mic/models NOT VERIFIED | Mock/security fixture tests only | Real microphone + real ASR/TTS model validation, permissions, hardware |
| Approval broker / trusted execution | CORE security boundary / fail-closed | `approval.py` (protected), broker units/socket; `_trusted_issuer_available()` | **Fail-closed by default**; no trusted path enabled | Denied/unconfirmed actions do not execute; legacy in-process seams opt-in for tests only | Security fixture tests; independent review NOT VERIFIED | Trusted issuer integration + independent security review (G06) |
| LocalSend transfer (`airdrop` registry) | OPTIONAL_GA-candidate / NOT VERIFIED | Registry `airdrop` (no `enable_flag`/`default_enabled` — selection-driven); Flatpak `org.localsend.localsend_app` | Not default-on via flag; installed only if selected | Transfer automation NOT VERIFIED; no programmable-interface claim | Registry/install-check trace only | Verified LocalSend interface + transfer tests on real devices (Connect backlog) |
| AirPlay receiver (`airplay`) | OPTIONAL / EXPERIMENTAL | Registry `airplay` (`default_enabled: false`, `ENABLE_AIRPLAY_VIDEO`); `shairport-sync-user` (enable) + `uxplay-user` (disabled in registry units) | **Off** | Missing binaries fail install check | Registry trace only | Real display/audio device validation before any default change |
| Device mirroring (`iphone-mirror`) | OPTIONAL / EXPERIMENTAL | Registry `iphone-mirror` (`default_enabled: false`, `ENABLE_ANDROID_MIRROR`); scrcpy/libimobiledevice/v4l2loopback; check `/dev/video10` | **Off** | Fails closed when device/kernel pieces missing | Registry trace only | Real-device validation; keep off until promoted |
| Installer stages & desktop customization | CORE / NOT VERIFIED | `macubuntu/install.sh`, `stages/00..70`, `features/celina/install.sh` (journal, venv copy, atomic app publish) | Tier A baseline intended; exact defaults per stage NOT VERIFIED | Partial failure recovery; publishing-phase states require manual review; legacy update path disabled | Extensive Linux fixture evidence (earlier increments); VM/power-loss NOT VERIFIED | Disposable-VM install/upgrade/rollback on candidate (G03/G05/G11) |
| Tier B Apple protocol research | EXPERIMENTAL (research) | `macubuntu/tools/experimental-deep-stack.sh` (self-labeled opt-in) | **Opt-in only; must stay out of normal install** | Isolation **machine-checked** 2026-12-09: no reference from installers/stages/registry/units/launcher, packaging deletes it, CI references are `--dry-run` only, script self-guards pinned | `test_phase1_tierb_isolation.py` (6 tests) + existing dry-run suite | Keep isolated, no Apple capability claims; never wire into install paths |
| n8n MCP unit | OPTIONAL / EXPERIMENTAL | `system/systemd/celina-mcp-n8n.service` (default-off per earlier review) | Off (to re-verify on candidate) | Uses unversioned `npx -y n8n` — supply-chain risk flagged | Source trace (earlier review) | Pin/version the command or keep disabled; independent review |
| Models (all shipped/enabled artifacts) | CORE dependency / BLOCKED | `models/pins.proposed.json` (32 BLOCKED, null SHA-256, unverified licenses); `populate_models.sh` | Nothing may be downloaded/enabled from the proposed manifest | Fail-closed expectation; presence of a file ≠ verified healthy model | Manifest inspection only | Trusted source + digest + license per artifact (G07), then real load/inference evidence |

## How to maintain this matrix

- Update a row only with traced entry-point/config changes or new evidence;
  record revision + environment for every evidence claim.
- Never raise maturity (→GA/OPTIONAL_GA) or change a default from this
  document alone — that requires the promotion review in `AGENTS.md`.
- When Gear 0 vector rebuild, admission, or installer transactions land,
  update the corresponding rows and link the progress entry.
