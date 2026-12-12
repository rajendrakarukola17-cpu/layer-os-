# RayanOS vs. proposed external roadmap — current-checkout audit (2026-12-11)

**Scope note:** this is an audit record only. It adds **no** new Phase 1
scope, dependencies, registries, schedulers, buses, or replacements.
The OpenJarvis/external-integration roadmap is deferred to future
stages (per owner instruction); Phase 1 (16 gates, NO-GO) finishes
first. Written against HEAD `f7c699d` (plus the in-flight
memory-band semantics fix). All existing holds remain: model
downloads/pins, BD-1 default-on, D-06, real devices, signing, pilot,
push. No branch or new project was created for this audit.

## Classification key

Implemented = code + tests in tree · Partial = code exists, evidence or
wiring incomplete · Planned = designed/documented only · Absent = no
implementation · Unverified = present but real-environment proof missing.

## Area-by-area status (current checkout evidence)

| Area | Status | Evidence in tree | Phase 1 relation / next step |
|---|---|---|---|
| Gear 0 routing/embed/rerank | **Partial (honest fallback)** | `gear0.py`: neural embed/rerank/extract **disabled by design**; deterministic SHA-256 fallback (`_fallback_embed`); cross-`PYTHONHASHSEED` determinism test; L1 rows `EMBEDDER_ID`-versioned, legacy ignored; `backend_status()` reports fallback plainly | Runtime backlog 1. Neural path stays off until trusted Bekko/TinyBERT artifacts + reference vectors (G07, held). See Gear 0 finding below |
| Model selection / registry | **Partial, fragmented** | Parallel catalogs coexist by design-record: `pins.proposed.json` (32 BLOCKED), `download_models.MANIFEST` (32), `models.yaml` (29 specialists), `gear05.WORKER_MODELS` (4); selectors in `model_selector.py`/`model_router.py`/`provider_router.py`/`config.py` | Consolidation is **BD-6**, gated on BD-5 real criteria + G07 trusted pins. No new registry now (would duplicate BD-6) |
| Inference abstraction | **Partial** | Owned `llama_server` lifecycle (spawn/cleanup/latch), Ollama routing in config/dispatch, specialist dispatch with identity gates; ONNX sessions exist but Gear0 paths never open them | Common engine contract is future Stage B/C, after BD-5 evidence. No adapter introduced now |
| Memory (Celina memory/L1) | **Partial** | Versioned L1 cache (above), hybrid memory modules, `sqlite_utils` production DBs | Benchmark-driven future work; no backend replacement without evidence |
| Resource management | **Partial (detection only)** | `config.detect_system_ram_gb` / `detect_available_ram_mb` (MemAvailable); dispatch RAM fail-closed checks; **no** resource-manager package, PSI, cgroup, or VRAM authority | Future Stage C. Global MemAvailable is context only since the `c287c60` follow-up fix — never per-model release proof (evidence §8.1) |
| Task scheduling | **Absent as a unified scheduler** | `task_graph.py` (planner graph) exists; no queue/priority/deadline scheduler package | Inventory-first future work (Stage C/D). Nothing built in Phase 1 |
| Voice | **Partial code, unverified** | `voice_backends.py` real backends gated on SenseVoice/Svara artifacts (Class D, HTTP 401); no device evidence | Blocked by G07 pins + real-device hold |
| Plugins / MCP / skills | **Partial, traced** | Gear0 plugin shim, MCP servers (230-site trusted-path trace), ponytail network fetch removed fail-closed | Permission/boundary hardening continues in trace residuals; no new plugin system |
| Event bus | **Implemented but unwired** | `event_bus.py` exists with passing unit tests (`test_agent_harness.py`); module manifest inbound **0** in production code | **Do not build a second bus.** Future decision: wire existing bus or remove it (Stage E) |
| Observability | **Partial** | `telemetry.py`, `request_telemetry.py`, TurnTrace references | Dashboard is future Stage E; first validate which metrics are real |
| Security / approvals | **Partial** | Writer gate + BD-1 enrollment (env-gated, default OFF), Tier-2 approvals, trace fixes (scx, media, os_shim PS, spotlight) | Default-on + independent review held (G02/G06) |
| Continuity (Connect) | **Planned / unverified** | Audit + STRIDE outline done; architecture options recorded (evidence §7.4); **no implementation**; external-tool references (GSConnect/LocalSend/scrcpy/…) unverified on devices | Future Stage F. Note: scrcpy is Android-only; iOS continuity has platform limits — per-integration matrix required before any claim |
| Desktop / macubuntu installer | **Partial, guest-evidenced** | Stage dry-runs, journaled coordinator prototype, snapshot/rollback tooling | Live-guest cases in evidence §§6–8; live (non-dry) install + D-06 remain held/open |

## Gear 0 `hash()` investigation (the one concrete external finding)

**Does not reproduce as a live bug in this checkout.** The older inspected
copy's ONNX embed path synthesized token IDs with Python's randomized
`hash()`. In current HEAD:

- `embed()` **always** uses the deterministic SHA-256 fallback
  (`gear0.py:141-156`); the ONNX session opener `_onnx_session` has **no
  production callers** and survives only as a test tripwire
  (`test_phase1_gear0_embed_fallback.py` monkeypatches it to fail if opened).
- Cross-process determinism is regression-tested across
  `PYTHONHASHSEED=1/2` (`test_embed_does_not_depend_on_python_hash_seed`).
- L1 cache rows are stamped with `EMBEDDER_ID` and lookup filters on it;
  legacy unversioned rows are ignored (miss), never compared.
- Honest remaining gap: the fallback is lexical, not neural. Enabling the
  real Bekko/TinyBERT contracts requires trusted artifacts (G07) **and**
  reference test vectors — availability of a vector is not semantic proof.
  `backend_status()["route"]` still keys on Arch-Router file *presence*
  only; treat as unverified until V5-class evidence exists.

## How the proposed roadmap maps onto existing work (no new scope)

- **Stage A (finish Phase 1)** = current grouped approvals: pins G1–G6 →
  BD-5 decisions → V5/V9 → BD-6 → enablements → BD-8 completion → BD-9
  CI/review/pilot. This is the only active stage.
- **Stage B (consolidate AI foundation)** ≈ BD-6 + runtime backlog 1–4.
  Starts only when its Phase 1 prerequisites land; adapters replace
  callers incrementally with rollback, never big-bang.
- **Stage C (resource-aware inference)** ≈ performance P0–P4 + a future
  resource authority built *on* existing RAM/dispatch signals (PSI/cgroup/
  VRAM measurement), not a duplicate manager.
- **Stage D (safe agent execution)** ≈ trace residuals (dbus allowlist
  decision, approval-boundary proof) + future optional OpenHands adapter
  evaluation under its own license/security review. OpenHands is an
  optional integration, never RayanOS's security boundary.
- **Stage E (voice/events/observability)** ≈ wire-or-remove decision for
  the existing `event_bus.py`, voice artifact trust (G07), telemetry
  truthfulness audit. No second bus, no competing logging pipeline.
- **Stage F (continuity)** ≈ Rayan Connect, one narrow workflow first
  (e.g. approved Android file transfer) with a per-integration
  platform/version/permissions/tested-behavior matrix. Real devices held.

## Explicit non-goals now

No OpenJarvis/OpenHands/LiteLLM/FAISS/OTel dependencies or copied code;
no Rust/C++ rewrites; no new model/task/event registries; no replacement
of working modules to resemble another project; no benchmark targets
treated as measurements (e.g. “<50 ms” remains a target until measured
on named hardware). Borrowing policy when stages open: dependency →
adapter → pattern → selective source reuse only after license review,
in that order.

**Phase 1 remains NO-GO, 0/16 gates PASS.** This audit changes no gate.

## Standing simplification rules (owner-directed, 2026-12-11)

Less code ≠ fewer lines at any cost. Target: reusable, understandable,
measured. Binding rules for all future (incl. any Rust) work:

1. Reuse existing tested functionality before writing new code; no
   duplicate implementations, registries, schedulers, buses, or
   permission systems. One responsibility, one authority.
2. Small single-purpose functions; explicit errors; stdlib before new
   dependencies; simple data structures before generic abstractions;
   borrowing over cloning; typed interfaces over loose dicts.
3. Derive macros (serde/thiserror/clap/strum) only where they remove
   boilerplate without hiding business logic; no macros hiding complexity.
4. Python: Ruff formatting/linting when adopted (not yet in the venv —
   adoption is a recorded future step, not silently added now);
   preserve public interfaces/behavior unless a migration plan approves.
5. Rust only behind measured hot paths/security boundaries (PyO3/maturin
   where a native win is proven); small stable typed API; no FFI for trivia.
6. Modules by coherent responsibility — no god files, no confetti dirs,
   no circular deps, no giant utils dumping ground.
7. Profile before optimizing; no allocation/thread/process growth
   without measured benefit; benchmark before/after on named hardware.
8. Never simplify away permission checks, validation, auth, audit,
   sandboxing, or approvals. No `unwrap/expect/panic` in production paths
   without a documented invariant; no `unsafe` without demonstrated need,
   documented invariants, and dedicated tests.
9. Pre-merge review asks: exists already? duplicated? stdlib enough?
   new dependency justified? abstraction justified? startup/RAM/thread
   cost? security weakened? independently testable? understandable?
10. Every change summary states: complexity removed, duplication
    consolidated, dependencies added/removed, benchmark deltas.

Rust-specific guidance adopted for any future slice: edition 2024,
release+LTO measured before adopting, Tokio only where async pays,
cargo fmt/clippy/test/audit/deny in CI prep, feature-minimal deps,
license verification per crate before adoption. No Rust code exists in
the tree today; the first candidate remains `proc_binding`-class
native parsing only after Phase 1 gates and a measured baseline.

## OS-ecosystem reference map (stored research, owner-directed 2026-12-11)

Study list for future stages — **reuse mature Linux subsystems; never
recreate them**. Nothing here is adopted now; classifications are
`REUSE` (keep system component) / `INTEGRATE` / `ADAPT` / `DEFER` /
`REJECT` per the roadmap rules above. Priority Rust references verified
via GitHub API 2026-12-11 (license/activity): Tokio MIT (active),
PyO3 Apache-2.0, Wasmtime Apache-2.0, Aya Apache-2.0, ripgrep
Unlicense, bottom MIT; zbus and rust-landlock report NOASSERTION via
API (dual-license crates — verify per-crate LICENSE files at adoption
time before any dependency). All six priority repos actively pushed
2026-11/12, none archived.

| Area | Reference projects | RayanOS mapping | Stance |
|---|---|---|---|
| Desktop/WM | KDE Plasma, COSMIC (Rust), GNOME Shell, KWin | macubuntu GNOME-based experience; do not swap shells casually | Study COSMIC (Rust arch) + GNOME (current base); DEFER shell decisions |
| Boot/services | systemd, ubuntu-image, osbuild, OSTree, Calamares | Installer + systemd units + snapshot rollback (not atomic OS) | REUSE systemd; DEFER image/atomic (OSTree) to P3 |
| Hardware/drivers | fwupd, udev, HW-probe, linux kernel | hw_detect/npu_detect Stage 00 contract | REUSE kernel/udev/fwupd; diagnostics layer only |
| Power/performance | TLP, power-profiles-daemon, TuneD, thermald, system76-power | Stage 35/50 profiles; one resource policy, no competing managers | REUSE ppd/TLP exclusivity as-is; coordinate, don't duplicate (P1) |
| Audio/video/graphics | PipeWire, WirePlumber, Mesa, FFmpeg, wlroots, libinput, Gamescope | Voice/audio paths, screenshot/OCR | REUSE PipeWire/WirePlumber/Mesa; no custom stack |
| Networking/devices | NetworkManager, BlueZ, KDE Connect, LocalSend, Syncthing, Deskflow | Stage 40 continuity (guest-run §8.4); Connect future | REUSE NM/BlueZ; continuity integrations per-device verified later (Stage F) |
| Security/isolation | Polkit, AppArmor, Bubblewrap, Flatpak, Firejail, Wasmtime, Landlock | Writer gate, BD‑1, broker (future), sandbox paths | P0: AppArmor+Landlock+Bubblewrap evaluation; Celina never root; OS-enforced authorization |
| Apps/updates | Flatpak, AppImageKit, PackageKit, OSTree | APT base retained; Flatpak complementary (stage 45/60 guest-proven) | REUSE APT; Flatpak supplement |
| Files/search | Nautilus, Dolphin, Tracker, Baloo, fd, ripgrep | Spotlight FTS index, tools | REUSE Tracker/ripgrep-class tools; no custom indexer duplicates |
| Complete OSes | Pop!_OS, Fedora Silverblue, KDE Linux, NixOS, Mission OS | Integration patterns only (atomicity, generations, Rust services) | Study, verify maturity claims; DEFER adoption |

Non-violation rules (owner-directed): never replace a mature subsystem
to say “Rust”; never run competing services (TLP vs TuneD vs ppd);
never cut idle RAM by disabling essential services blind; never build a
custom kernel/compositor/driver stack without evidenced reason; every
borrowed repo passes license/maintenance/compatibility/security review
first. Priorities: P0 foundation+security (systemd/D-Bus/cgroups/PSI/
Polkit, AppArmor/Landlock/Bubblewrap) → P1 performance/hardware
(COSMIC-study, PipeWire, NetworkManager, ppd, fwupd/BlueZ/udev/Mesa) →
P2 experience (KDE Connect/LocalSend/Syncthing/Flatpak) → P3 advanced
OSTree/reproducible images. All post-Phase‑1.
