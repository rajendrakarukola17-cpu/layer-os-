# VM evidence — pinned llama.cpp `b13024` + Gear 0.5 owned lifecycle (2026-12-16)

**Candidate commit:** `434aeb2` (main) — llama.cpp pin enforcement, live-build
fixes, exec bits
**Host:** Ubuntu 26.04 (Resolute), kernel 7.0.0-48-generic, 8 GB RAM, VirtualBox,
GNOME 50.1 Wayland, systemd 259. **CPU only** (emulated VMSVGA / llvmpipe, no
Vulkan device) — no GPU-offload claim is made here.
**Pinned binary:** `llama-server` built from llama.cpp tag `b13024`
= commit `2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737`.
Binary self-reports `version: 1.1.1-dev (build 1, commit 2ed8d09)`.
**Pinned model:** `smollm2-135m-q4_k_m.gguf`, 105,454,432 bytes,
SHA-256 `2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d`
(matches the landed MANIFEST pin).

## 1. Pinned `llama-server` end-to-end install (G07)

`macubuntu/ops/bin/install_llama_cpp.sh --prefix /tmp/opencode/llama-e2e`
ran the full real path on this VM (no stubs):

- Detected the **unpinned** distro binary on PATH
  (`Found an unpinned llama-server at /usr/bin/llama-server`, Ubuntu 8681)
  and **refused** to treat it as installed.
- apt `llama.cpp` (8681+dfsg-1) did not match the pin →
  `apt llama.cpp does not match pin b13024; continuing with pinned source build.`
- Cloned tag `b13024`, verified `HEAD == 2ed8d097…` before building.
- Built (Release, AVX2, RPATH `<prefix>/lib`), installed, ran `ldconfig`.
- Post-install version check passed:
  `Verified llama-server version matches pin: version: 1.1.1-dev (build 1, commit 2ed8d09)`.

Install footprints: `/tmp/opencode/llama-e2e` ≈ 32 MB; binary carries
`RUNPATH=/tmp/opencode/llama-e2e/lib` and starts with no `LD_LIBRARY_PATH`.

This run also exposed four installer bugs now fixed in `434aeb2`:
(1) the pin check only accepted an 8-char commit / tag digits but b13024
prints a **7-char** short commit + `build 1`, so it would have rejected a
correctly-pinned binary; (2) a transient apt failure (dpkg lock held by
`unattended-upgrades`) hit `set -e` and aborted before the source build —
apt is now best-effort with fall-through to the authoritative source build;
(3) a `--target llama-server`-only build broke `cmake --install` (upstream
installs every configured target) — the installer now builds all targets;
(4) no install RPATH → the installed binary could not find
`libllama-server-impl.so` — now `CMAKE_INSTALL_RPATH=<prefix>/lib` + ldconfig.
A regression test encodes the real b13024 version string.

## 2. V5 — Gear 0.5 owned lifecycle + memory release (**PASS, CPU**)

`v5_gear05_owned_lifecycle.json`. Drives the **real**
`celina_pkg.llama_server.LlamaServer` owned-worker class (no mocks) with the
pinned binary + pinned model through one load → identity → chat → unload cycle:

| Check | Result |
|---|---|
| `load_error` | `null` (started cleanly) |
| `running_after_start` | `true` |
| owned child pid / starttime | `111096` / `610969` |
| `model_in_argv` (owned child argv) | `true` |
| strict served-model identity | matches model path, `identity_ambiguity=""` |
| `identity_matches_model` | `true` |
| `port_open_during` | `true` (127.0.0.1:8091) |
| `chat_error` | `null` — real completion served |
| child RSS during load | **194.5 MB** |
| `unload_confirmed` | `true` |
| after unload: child gone | `true` |
| after unload: port free | `true` (still free after settle) |
| system MemAvailable baseline → during → after | 4072 → 3983 → 4000 MB (**98.2% of baseline**) |

**V5 owned-lifecycle: PASS** (CPU). This satisfies the G11 P2 prerequisite
(trusted `llama-server` binary + ≥1 worker GGUF with recorded SHA-256) that
previously blocked V5/V9. GPU offload remains **NOT VERIFIED** (no GPU).

## 3. V9 — persistent cleanup latch across process restarts (**PASS, CPU**)

`v9_gear05_latch_persistence.json`. Uses the **real** `gear05` persistent-latch
primitives and the **real** `gear05-latch` operator CLI, each step in a
**separate python process** (fresh interpreter) to prove the latch record is
read back from disk across restarts:

| Step | Result |
|---|---|
| A. induce unconfirmed cleanup (`_latch_cleanup_uncertain`) | latched, `is_latched=True` |
| B. fresh process: latch still present | `is_latched_after_restart=True` |
| C. `gear05-latch status` | exit 1, model listed |
| D. `gear05-latch check` | `port_free=true`, `stopped=true` |
| E. `gear05-latch recover --verified-stopped` | exit 0, cleared |
| F. `gear05-latch status` | exit 0, empty |

**V9 (process-restart persistence): PASS.** A full guest **reboot** is NOT
performed here (needs the hypervisor snapshot); the claim is limited to the
file-record property across process restarts.

## Scope / not claimed

- CPU-only; no VRAM/GPU memory-release measurement (G01/G08 still NOT VERIFIED).
- 135 MB model: RSS/memory band demonstrates the mechanism, not production
  headroom for the larger qwen/botpsy workers.
- V9 reboot sub-claim, and V5's "unconfirmed-cleanup force" fault-injection
  on a live child, are fixture/VM-gated per the G11 matrix.
