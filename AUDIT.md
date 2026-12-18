# AUDIT — pending work in `rayanos-phase1`

Generated 2026-12-18 against `main` (`0d9b237` plus the dependency/doc commits).
This is the audit the hardening guide asks for, adapted to the real tree. The
repository is not a `src/rayanos/` Python-ML package: it is `macubuntu/`, a
Ubuntu desktop + Celina assistant stack with a Python runtime under
`macubuntu/features/celina/`, shell stages under `macubuntu/stages/`, and ops
tooling under `macubuntu/ops/`.

## 1. Structure

- 1,392 tracked files (`git ls-files`).
- Top-level: `macubuntu/` (the OS/Celina component), `docs/`, `models/`,
  `tools/`, `.github/workflows/`, `install.sh`, `uninstall.sh`.
- Celina Python package: 327 modules under
  `macubuntu/features/celina/celina_pkg/` (module manifest:
  `macubuntu/docs/architecture/modules.manifest.json`).
- Manifest classification: **47 core, 155 optional, 125 experimental**.

## 2. Dead / unwired modules

Computed by checking whether each `celina_pkg` module is referenced anywhere
outside itself (imports, dynamic imports, docs). Four have **inbound 0**:

| Module | What it is | Decision |
| --- | --- | --- |
| `celina_pkg.artifact_studio` | Template-fidelity DOCX/XLSX/PPTX generator | Real feature, no caller and no tests → keep, mark experimental (see below) |
| `celina_pkg.llm.prefix_cache` | KV-cache prefix pinning / context compaction for llama-server | Real feature, no caller → keep, mark experimental |
| `celina_pkg.memory_wal` | Async WAL SQLite store (`aiosqlite`) | Abandoned draft: `aiosqlite` is not a declared dependency and `memory.py` owns WAL today → candidate for deletion after review |
| `celina_pkg.proactive.neural_preloader` | Markov/time-of-day predictive preloader | Real feature, no caller → keep, mark experimental |

Three further modules declare themselves prototypes in their own docstrings and
are not wired into any runtime path:

- `admission_gate.py` (EXPERIMENTAL admission-gate prototype)
- `admission_gate_xproc.py` (EXPERIMENTAL cross-process admission prototype)
- `install_coordinator.py` (EXPERIMENTAL journaled install-publish coordinator)

They are covered by dedicated prototype tests and design docs; they stay
default-off and are listed in `macubuntu/features/celina/docs/EXPERIMENTAL.md`.

## 3. TODO / FIXME / experimental flags

- `TODO|FIXME|HACK` in Python: **2**, both incidental strings in
  `tools/check_pins_file.py` / its test (licence placeholder text), not work items.
- `experimental` mentions in `celina_pkg`: 28, covering the prototypes above
  plus the opt-in `/dev/uinput` path (`CELINA_EXPERIMENTAL_UINPUT`, default off).
- Default-off runtime gates added/maintained in `config.py`: Arch-Router
  (`CELINA_GEAR0_ARCH_ROUTER_ENABLED`), Gear 0.5 auto
  (`CELINA_GEAR05_AUTO_ENABLED`), L1 response cache
  (`CELINA_L1_RESPONSE_CACHE_ENABLED`), background swarm
  (`CELINA_SWARM_BACKGROUND_ENABLED`), escalation (`CELINA_ESCALATION=none`),
  voice upgrade (`ENABLE_VOICE_PIPELINE_UPGRADE`).

## 4. Tests

- Full local suite on 2026-12-18: **exit 0** (log
  `~/.local/suite-logs/final-p0-20261218T141758Z.log`; 7,000+ tests, 20 skipped on
  the earlier run). Authoritative counts are CI's Python 3.12 run.
- CI on `a4af63a`: every required check green (`lint`, `test`, `security`,
  `macubuntu test suite`, `ops-layer`, CodeQL ×5, Codacy; `release` skipped).
- Focused suites re-run while making the P0 changes: routing/escalation, Gear 0,
  L1 cache, Main Brain, dispatch RAM, model health, Stage 70/99 dry-runs, ops layer.

## 5. GPU path

- `torch` is **not** a dependency of this project; there is no PyTorch device
  string to centralize.
- Compute discovery lives in `celina_hardware/compute.py` with backends under
  `celina_hardware/backends/` (Vulkan, ROCm) and an NPU worker.
- This VM has no usable GPU: VirtualBox VMSVGA + llvmpipe, no `nvidia-smi`.
  GPU/NPU memory allocation and release remain **NOT VERIFIED** and cannot be
  produced here; they need real hardware.

## 6. Config surface

- One loader: `celina_pkg/config.py` (`env > ~/.config/celina/env >
  neural-schema.json > default`), plus `config/env.template` and
  `config/neural-schema.json`.
- Runtime settings are allowlisted in `celina_pkg/control.py` (`control
  list/get/set/validate`), so the no-code surface is validated rather than
  scattered.
- Most-read environment variables in `celina_pkg` (2026-12-18): `WAYLAND_DISPLAY`
  (7), `XDG_RUNTIME_DIR` (5), `XDG_DATA_HOME` (5), `DRY_RUN` (5), `DISPLAY` (5),
  `CELINA_MODELS_DIR` (5), `TARGET_HOME` (4).
- OS-level service management already exists: `macubuntu/system/systemd/`
  user units, `install.sh`, ops markers and the `celina-ai.slice` cgroup.

## 7. Guide-to-repo mapping

| Guide item | Status in this repo |
| --- | --- |
| §1 full audit | **This file** |
| §2.1 unwired modules | Triaged above; `memory_wal` deleted, 3 real modules documented as experimental, 3 prototypes documented |
| §2.2 feature registry | `celina_pkg/feature_registry.py` (status/setting/default policy, tested) + `modules.manifest.json` + `EXPERIMENTAL.md` |
| §2.3 GPU stabilization | **NOT APPLICABLE/VERIFIED** here: no torch, no usable GPU; hardware path needs a real GPU host |
| §2.4 Celina coordinator routing | Exists (`router.py`, `dispatch.py`, `meta_orchestrator.py`); P0 fixes landed for multi-turn guard, escalation config, mode/tier policy |
| §2.5 OS-level configuration | Exists (`config.py`, neural schema, env template, systemd units, install stages) |
| §2.6 Health/observability | Exists (`events`, `telemetry`, `doctor`, Center); graceful-shutdown/watchdog work remains P1 |
| §2.7 Tests & CI | Green locally and in CI; coverage floors are enforced by the existing workflows |
| §2.8 Close dead ends | Prototypes documented as experimental; `memory_wal` deleted (no caller/test/declared dependency) |
| §3.6 Benchmark script | Existing tools run; results committed in `BENCH.md` (startup, Gear 0 latency, memory) |
| §3.3 Hot config reload | **Not implemented** (P1 candidate) |
| §3.4 Bounded queue/backpressure | **Not implemented** (P1 candidate) |
| §3.1 Route telemetry dashboard | Center exposes telemetry views; no dedicated route-distribution page verified |
| §3.2 Speculative Gear 0 drafting | **Not implemented** (experimental; would default off) |
| §3.5 LRU model cache | `cache.py` + `llama_server` lifecycle exist; model-level LRU policy not verified |
| §4 defaults policy | Enforced for the gates listed in §3 above |
| Deep drill-down §1–§15 (`rayanos.toml`, `src/rayanos/…`) | **Not applicable as written**: that layout belongs to a different project shape. The equivalent concerns already live in `config.py`, `router.py`, `celina_hardware/`, `macubuntu/system/systemd/` |

## 8. Remaining pending list (actionable)

1. `prefix_cache.py` / `neural_preloader.py` / `artifact_studio.py`: either wire
   with a default-off flag and a test, or keep documented as experimental
   (`docs/EXPERIMENTAL.md`).
2. Hot config reload (SIGHUP) is **not implemented**: config.py is a
   protected module whose constants are read at import, so a partial reload
   would silently leave some settings stale. Restart the user service instead.
3. A bounded request queue with 429 backpressure is **not applicable as
   written**: this is a desktop assistant (synchronous CLI + D-Bus), not an
   HTTP server; `events.py` already uses bounded queues.
4. GPU/VRAM release, live GNOME approval card, 8 GB pressure soak, multi-tier
   hardware and UAT remain **NOT VERIFIED** and require real hardware/owners.
