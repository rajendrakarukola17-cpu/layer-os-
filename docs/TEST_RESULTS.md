# Test Results — RayanOS / rayanos-phase1

**Candidate SHA:** `eccafde` (main)  
**Checkout:** `/tmp/opencode/rayanos-fresh` (fresh clone, clean tree)  
**Test date:** 2026-12-15  
**Environment:** Ubuntu 26.04 LTS (Resolute Raccoon), kernel 7.0.0-48-generic, 8 GiB RAM, 6 vCPUs, 98 GB free disk, VirtualBox VM, GNOME Shell 50.1 (Wayland), systemd 259, Python 3.14.4 (host), Python 3.12.16 venv (tests)

---

## VM Execution — 2026-12-18 (runtime repair + cgroup observation)

**Host:** same VirtualBox VM (Ubuntu 26.04, kernel 7.0.0-48-generic, 8 GB RAM).

| Item | Observed result |
|---|---|
| Celina runtime | Reinstalled from this checkout with `features/celina/install.sh`; `celina.service` and `celina-eventd.service` **active (running)**, `celina-daemon.service` **disabled/inactive** (residual duplicate not enabled) |
| `celina-ai.slice` (8 GB profile) | `MemoryHigh=3670016000` B (3500 MiB), `MemoryMax=4404019200` B (4200 MiB), `MemorySwapMax=2147483648` B (2 GiB) — exactly `profiles/8gb.env`; services confirmed placed under the slice |
| Slice usage right after start | `memory.current` 60,407,808 B (~57.6 MiB), `memory.peak` 75,145,216 B (~71.7 MiB), swap current 0, `memory.events` `low=0 high=0 max=0 oom=0 oom_kill=0`, memory pressure ~0 |
| L1 response cache | Default **off** in the installed runtime: store is a no-op and no DB is created. With `CELINA_L1_RESPONSE_CACHE_ENABLED=1`: same conversation+backend hits; other conversation and other backend both miss |
| Background swarm | Default **off**: `/bg` and `/jobs` return the disabled notice. With `CELINA_SWARM_BACKGROUND_ENABLED=1`: `/bg` dry-run reports the `research` worker and `/jobs` lists cleanly |
| Arch-Router | Default **off** (`GEAR0_ARCH_ROUTER_ENABLED=False`): `route(..., allow_model=True)` used the heuristic and never opened `llama-server` |

This is a short observation window on one VM, not an 8 GB memory-pressure soak:
whether the cap holds under load, and peak/swap behaviour during real model
switching, remain **NOT VERIFIED**.

## VM Execution — 2026-12-16 (tree at `51e6122`; V2 run also carried the then-uncommitted lazy-import fix)

**Host:** Ubuntu 26.04 (Resolute), kernel 7.0.0-48-generic, 8 GB RAM,
VirtualBox, GNOME 50.1 Wayland, systemd 259. CPU only (llvmpipe; no GPU).

| Item | Result |
|---|---|
| Hosted CI on `434aeb2` | **PASS** — 12 success + 1 skipped (release); Celina lint/security/test, CodeQL ×5, Codacy, ops-layer ×2, macubuntu Security |
| G07 pinned `llama.cpp` b13024 end-to-end install | **PASS** — rejected unpinned apt 8681, cloned pinned commit `2ed8d097`, built, installed (RPATH), version check `commit 2ed8d09` matches pin |
| Pinned worker GGUF (`smollm2-135m-q4_k_m.gguf`) | **PASS** — 105,454,432 bytes, SHA-256 `2e8040ce…` matches MANIFEST pin |
| V5 Gear 0.5 owned lifecycle + memory release (CPU) | **PASS** — real `LlamaServer` + pinned binary/model: strict identity, real chat, RSS 194.5 MB during, 98.2% baseline after, child gone + port free |
| V9 persistent cleanup latch across process restarts | **PASS (process-restart)** — real `gear05` latch + `gear05-latch` CLI; guest reboot NOT performed |
| V2 stage-00 hard gates (ext4 / 8 GB / Secure Boot off) | **PARTIAL PASS** — `install.sh --dry-run --only 00` exit 0 on bare `/usr/bin/python3`: gates `ubuntu=26.04 arch=x86_64 ram=8GB disk=98GB fs=ext4`, 106-tool 7-way parity gate green, fake HOME byte-empty; btrfs/16-32 GB/Secure-Boot-on and live install NOT run |
| V12 / G4-6 D-Bus cross-UID | **PARTIAL PASS** — same-UID `GetStatus` valid JSON; throwaway UID got `EACCES` at `/run/user/1000` (mode 0700) with zero service-journal entries; Tier-2 `AskPrompt` denied while the approval broker was stopped; service-level UID check and D-04 island live run NOT verified |
| Live install / upgrade (`--upgrade --profile default-8gb`) | **PARTIAL PASS** — every stage passed in upgrade mode; final `--only 35,99` = VERIFICATION HEALTHY, 0 required failures; `--doctor` 21 healthy / 7 warnings / 0 failures; ZRAM swap active and compression measured under load; Ollama + `qwen3:1.7b` installed with a verified digest. No single uninterrupted run reached exit 0 (stage 70 needs Celina services stopped; long runs were interrupted by server restarts). See `docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/VM_EVIDENCE_LIVE_INSTALL.md`. Not verified: post-reboot state, GPU/VRAM, LUKS/TPM/Secure Boot variants |

Artifacts: `docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/`.
Installer bugs found+fixed by this live run (commits `12b9583`, `434aeb2`):
7-char short-commit rejection, transient-apt-failure abort, `--target
llama-server`-only install failure, missing install RPATH. V2 additionally
found that stage 00's parity gate imported `defusedxml` at module scope, so a
clean host (requirements live in the Celina venv, installed by stage 70) aborted
before any dependency installation; the parser now imports it at call time
(no stdlib fallback).

**Local full-suite note (this checkout path only):** the two unquoted
`bash {repo_root}/install.sh` call sites and stage 99's dry-run HOME write
(telemetry DB created by the `celina --help` functional probe) are fixed in
`265a7f2` / `51e6122`; the four previously failing dry-run tests now pass from
this space-containing path. A full local run at `5bb8d38` (space-containing
checkout) finished **7,160 passed / 18 skipped / 0 failed** (exit 0), against
the earlier 7,212 / 0 / 18 at `199deba` in a space-free checkout (the count
differs because the tree has changed since). Tip for reading full-suite logs:
`pytest.ini` already passes `-q`, so adding `-q` on the CLI makes it `-qq` and
the final totals line disappears — a log ending at the warnings summary is not
an aborted run; use `-o addopts=''` (or the exit code) to see the totals.

---

## Static Gates (verify_layer.sh)

| Gate | Result |
|---|---|
| bash -n: 10 shell files | PASS |
| shellcheck -S warning | PASS |
| python: files compile | PASS |
| JSON: 2 files valid | PASS |
| imports: celina_pkg internal resolution (F-27) | PASS |
| registry: requires[] all resolve | PASS |
| registry: unit sources exist | PASS |
| secrets: none tracked in git | PASS |
| python: check_deps.py --required-only | PASS |
| preflight.sh (host gate) | PASS (0 host gates skipped) |
| self-test: stubbed install/rollback/health | PASS |
| pytest: unit↔code parity | PASS |
| pytest: embeddings HTTP retry | PASS |
| version consistency | PASS |
| tool pins sync | PASS |
| smoke tests | PASS |

**verify_layer: all gates passed (0 host gates skipped)** — latest run on this VM at `8050c4d`.

---

## Protected Hashes

| Check | Result |
|---|---|
| `update_protected_hashes.py --root macubuntu --check` | PASS — 6/6 match |

---

## Model Pinning (RY-03)

| Check | Result |
|---|---|
| `check_pins_file.py models/pins.proposed.json` | REFUSED — 26 problems (6 entries still BLOCKED + 2 unpublished licences) |
| RESOLVED entries | 26 of 32 (verified 40-hex revision + 64-hex SHA-256 + size from the HF API; see `models/PROVENANCE.md` — licence flags: ReaderLM `cc-by-nc-4.0` non-commercial, Llama-Guard `llama3.2` restricted, Skywork + llama-3.2-sql `NOT PUBLISHED IN MODEL CARD`) |
| BLOCKED entries | 6 — gliner2 (multi-file pipeline, no single ONNX), qwen3.5-32b + qwen3.5-coder-7b + knowledge-moe-32b (no such GGUF repo exists on HF), yolov11 (official repo ships `.pt` only), speechbrain-ecapa (official repo ships `.ckpt` only) |
| Status | **BLOCKED** — remaining 6 need owner model-substitution decisions; several resolved entries use unofficial quantizer publishers; 18 clear-licence pins (MIT/Apache-2.0) landed in MANIFEST; 8 flagged licences remain proposal-only (owner review); no `--allow-unpinned`, no guessed hashes |
| **Live pin verification (VM)** | **PASS** — `python -m celina_pkg.download_models --only smollm2-135m-q4_k_m.gguf --verify-sha` downloaded the 105,454,432-byte file from the pinned repo/path and validated its SHA-256 (`2e8040ce…`) against the landed MANIFEST pin (`SHA256SUMS.gear0` written). First real end-to-end check of the pinned download path from this VM. |

---

## Full pytest Suite

| Metric | Value |
|---|---|
| Tests | 7,212 |
| Passed | 7,194 |
| Failed | 0 |
| Errors | 0 |
| Skipped | 18 |

**Final candidate run (HEAD `199deba` / `d7666bd`+): fully green.**
Two durability/hygiene flakes were fixed to get here:
- `test_jsonl_rotates_at_cap` — `events._append` now flushes+fsyncs the
  JSONL mirror before returning (a returned write is complete on disk).
- `test_guard_one_hundred_foreign_connections_...` — session-binding test
  `_connect` retries transient `BlockingIOError` (listen-backlog EAGAIN
  under full-suite CPU saturation) for up to 5s.
- `test_piper_synth_killed_on_communicate_timeout` — earlier load flake,
  fixed with bounded `wait_all_dead()` grace poll.

Earlier 7,206-test run: 7,187 passed / 1 failed / 18 skipped (before the
events fsync fix). Earlier 7,199-test run: 4 environment-artifact failures
(all fixed; see table below).

### 4 Former Failures — all fixed and verified passing locally

| Test | Root cause → fix |
|---|---|
| `test_agent5_adversarial_verification.py::test_self_healing_sandbox_strips_ambient_secrets` | bwrap sandbox `execvp …/venv/bin/python: ENOENT` — `landlock_policy.build_kernel_sandbox_cmd` bound only the venv root; venv python is a symlink chain (venv → uv `cpython-3.12-…` symlink dir → `cpython-3.12.16-…`). Fix: bind every readlink hop + resolved root + symlinked ancestor components (read-only, sensitive-path filtered) |
| `test_ecosystem_hardening.py::test_sharness_ai_jail_bwrap_ro_git_and_self_healing_executor` | Same sandbox symlink-chain bind bug → same fix |
| `test_audit/unit/test_tools_coverage.py::test_set_volume` | Mock returned bare MagicMock stdout fed to `re.search` on wpctl hosts → mock now returns `CompletedProcess`-shaped `stdout="Volume: 0.50"` |
| `test_gate46_tools_backbone.py::test_open_application_searches_local_desktop_metadata` | System `/usr/share/applications` Name-match (`org.gnome.Papers`) shadowed the user-local GenericName fallback → `open_application` now honours XDG dir priority for fallback matches |

Targeted rerun of all 4 + regression subsets (`test_ecosystem_hardening`, `acceptance/`, gate46, tools coverage/batch4/hardening, code sandbox, download models, pins) — all pass.

---

## CI Check-Runs on `f51b609`

All 18 check-runs: **success** or **skipped** (path-filtered). All 7 required branch-protection checks green:
1. Celina CI / test — success
2. Celina CI / lint — success
3. Celina CI / security — success
4. macubuntu Security lint-and-security-tests — success
5. ops-layer macubuntu test suite — success
6. ops-layer install / rollback / health layer — success
7. CodeQL (5 analyzers) — all success

---

## Live Celina Verification

| Component | Result |
|---|---|
| `celina.service` | Active (running, D-Bus org.macubuntu.Celina) |
| `celina-eventd.service` | Active |
| D-Bus introspection | All methods exposed (AskPrompt, GetState, GetStatus, GetPrivacyState, Autonomy, MCP, UndoLast) |
| D-Bus GetState/GetStatus | v4.4, evidence_chain_ok=true, cpu backend |
| D-Bus GetPrivacyState | cam=false, mic=false, screen=false, ok=true |
| GetCapabilitiesSummary | 106 tools across kernel boundaries |
| Same-UID D-Bus call | Valid JSON response |
| Cross-UID D-Bus call (UID 1001 → UID 1000) | Correctly denied fail-closed |
| Tier-2 without broker | Denied (no trusted issuer, as designed) |

---

## Fixes Committed (this session)

| Commit | Fix |
|---|---|
| `f3dd368` | `uninstall.sh` executable bit; `features.registry.json` core post_install path; `smoke_test.sh` uxplay probe (`--version` → `-h`) |
| `f51b609` | `download_models.py`: 4 HF file path corrections confirmed against live HF API tree; `models/pins.proposed.json` and `models/PROVEN

ANCE.md` refreshed from HF API pinning run (4 RESOLVED / 28 BLOCKED) |

---

## Stability Certification — Experimental Features (Stable / Off by Default)

The following experimental features were **tested and verified stable** (289 tests, 0 failures). Per AGENTS.md productionization rule, they **remain off by default** — no default was changed, no code was modified to enable them. Promotion to default-on requires an explicit promotion review (8 steps in AGENTS.md).

| Feature | Config Default | Test Count | Status | Sandbox / Fail-Closed |
|---|---|---|---|---|
| External Web Comms (`web_comms.enabled`) | `enabled: False`, `allowed_hosts: []` | 10 files | STABLE | `net_policy.py`: HTTPS-only, no embedded creds, SSRF/private-IP/metadata blocking, redirect revalidation |
| MCP Servers (`mcp-servers.json`) | All 20 `enabled: false` | 10 files | STABLE | SHA-256 integrity pins; bwrap/docker sandboxes; n8n gated behind `web_comms=true` + net allowlist |
| Tier-2 Actuation (file writes, shell/sandbox, messaging, webhooks, GUI clicks) | `_trusted_issuer_available()` → `False`; no broker client wired | 14 files | STABLE | Fail-closed: denied when broker down/issuer unavailable; zero registered actions |
| Autonomy / Proactive Daemon / Main Brain Escalation | `observe_only: True`; `CELINA_ESCALATION=none` | 10 files | STABLE | Observe-only by default; escalation opt-in via `CELINA_ESCALATION=main_brain_preempt` |

**Not changed:** No config defaults were flipped. All features remain off-by-default. Promotion requires: trusted issuer integration, broker client wiring, G4 socket activation E2E (G4-7), Round 2 P1s, real hardware validation, and explicit promotion review sign-off.

---

## OS-Level Changes Audit — Duplication vs Ubuntu 26.04 Native

Every OS-level change macubuntu makes (19 stages, `system/` drop-ins) was
checked against what Ubuntu 26.04 already provides natively on this VM
(Yaru theme, `tiling-assistant@ubuntu.com`, `ubuntu-dock@ubuntu.com`,
`power-profiles-daemon`, `snapd`, PipeWire/WirePlumber, `systemd-resolved`,
AppArmor, `fprintd` — all present and active).

**17 features that duplicated Ubuntu-native functionality are now OFF by
default** (`macubuntu/core/common.sh` `init_defaults` + `profiles/{8gb,macos-only,power-user}.env`).
Each remains available as an explicit opt-in (`ENABLE_X=true`):

| Toggle (now off by default) | Ubuntu 26.04 native equivalent it duplicated |
|---|---|
| `ENABLE_SNAP_REMOVAL` | `snapd` is Ubuntu's native package format (Stage 34 was destructive-class) |
| `ENABLE_TILING` | `tiling-assistant@ubuntu.com` ships and is enabled by default |
| `ENABLE_FIREFOX_TUNING` | Ubuntu manages the Firefox snap natively |
| `ENABLE_SAFE_SLEEP` | systemd sleep handling is native |
| `ENABLE_FSTRIM` | Ubuntu ships `fstrim.timer` |
| `ENABLE_DNS_CACHE` | `systemd-resolved` provides DNS caching |
| `ENABLE_PRELOAD` | Modern page cache / NVMe makes preload redundant |
| `ENABLE_BATTERY_CHARGE_LIMIT` | Vendor firmware charge-threshold handling |
| `ENABLE_SCHED_EXT` | Ubuntu's own CPU scheduler (scx is opt-in BPF) |
| `ENABLE_WAYLAND_FRACTIONAL_SCALING` | Available natively in GNOME Settings |
| `ENABLE_MGLRU` | Kernel memory management is Ubuntu-managed |
| `ENABLE_SHADER_CACHE` | Mesa/driver-managed natively |
| `ENABLE_VAAPI_GPU_DECODE` | Mesa/Ubuntu-native VA-API stack |
| `ENABLE_NET_BBR` | Ubuntu networking defaults |
| `ENABLE_WIFI_NO_POWERSAVE` | `power-profiles-daemon`-managed |
| `ENABLE_VM_TUNING` | Ubuntu VM/sysctl defaults |
| `ENABLE_TRACKER_CAP` | `tracker-miner-fs` ships natively |

**Lean Ubuntu services (`ENABLE_LEAN_SERVICES=true`, Stage 35):** additional
idle-RAM daemons Ubuntu ships but a macubuntu host does not need are masked
at install time (existence-guarded, reversible via `systemctl unmask`):
`apport.service` + `whoopsie.service` (crash reporting),
`ModemManager.service` (only when no modem/WWAN device is present),
`cups-browsed.service` (only when no printer is configured; `cups` itself
stays socket-activated), `speech-dispatcher.service` + `brltty.service`
(only when accessibility is off), and the `fwupd-refresh.timer` is disabled
while `fwupd.service` stays D-Bus activatable for manual firmware updates.
Measured on the test VM (cgroup MemoryCurrent): snapd 88.8 MB (kept —
Ubuntu's Firefox is a snap), localsearch-3 61.3 MB (already masked by the
lightweight search backend in Stage 45), fwupd 14.2 MB, evolution trio
~19 MB total (kept — D-Bus activated by GNOME accounts), cups+cups-browsed
7.4 MB, colord 6.7 MB (kept — D-Bus activated only when used), ModemManager
2.9 MB, avahi-daemon 1.0 MB (kept — required for AirPlay/LocalSend).
Celina itself is capped by its unit `MemoryHigh/MemoryMax` (celina 128M/512M,
celina-eventd 96M/384M) and the tier-scaled Ollama QoS drop-in + ZRAM
(`zram-size = ram`) from Stage 35 remain the primary 8 GB responsiveness
mechanisms. Dry-run proof: `test_stage35_lean_services_*` (2 tests). Full-suite rerun
after the OS-level default changes: 7,199 tests, same 4 environment-artifact
failures as above, 0 new failures; `verify_layer.sh` all gates pass.

Intentional macubuntu-only changes are **kept** (not duplicates): macOS
appearance theming (Stage 20, the product's purpose), Celina AI subsystem
(Stage 70), continuity services (Stage 40, opt-in), security hardening
checks (Stage 55), and the strict verification stage (99).

Fixture tests that exercised the now-opt-in branches were updated to set
the toggle explicitly (stage 32/33/34/35/46/50 dry-run suites, stage-25
fractional-scaling echo, installer OS-parity dry-run) — no coverage lost.

---

## Real-PC Report Disposition (bare-metal campaign, commit `8cf7b5c` of `rayanos`)

Every FAIL/DEGRADED item in the attached real-PC campaign
(`REAL_PC_TEST_REPORT.md` + `results.jsonl`: 88 PASS / 6 FAIL / 28 DEGRADED /
4 BLOCKED / 1 SKIPPED-SAFETY) was re-verified against this checkout:

| Finding | Disposition |
|---|---|
| RPC-01 evidence/ 775 + ledger 664 | **Fixed here:** `EvidenceLedger.__init__` heals dirs to 0700 + ledger/anchor files to 0600 regardless of creator (umask-governed migration mkdirs were the source); regression test added. Current append path already produced 0700/0600 — verified by repro |
| RPC-06 `hw_detect.sh` f-string SyntaxError (py3.14) | **Already fixed in this repo** (heredoc rewrite with single-quoted keys + plain concat); snippet compiles and runs on Python 3.14.4 |
| RPC-03 `fail_closed_boundary` unknown mark | **Fixed:** mark registered in `pytest.ini` (dozens of test usages retained deliberately) |
| RPC-P7-07 Tier-2 map drift (`run_skill`, `autonomous_gui_task`) | **Fixed:** both added to `_APPROVAL_TOOL_MAP` with their real handlers (`skills.run_skill`, `computer_use.autonomous_gui_task`); registries now align 42/42 |
| RPC-P10-02 units disabled after reboot | **Fixed:** `features/celina/install.sh` now `systemctl --user enable celina.service celina-eventd.service` (daemon twin deliberately not enabled — same ExecStart/bus name) |
| RPC-P7-52 ZRAM inactive | **Fixed:** Stage 35 generator branch now verifies `/dev/zram0` after restart and falls back to zram-tools with a recorded warning instead of silent success |
| RPC-P6-03/07, RPC-P10-07, RPC-P11-03 ops markers missing after `install.sh` installs → health drift / rollback "nothing to roll back" | **Fixed:** `install.sh` writes `core` + `celina-ai` ops markers (same shape as `marker_write`) on repo-checkout installs |
| RPC-P7-02 chat does not route to tools (qwen3:1.7b) | **Fixed for deterministic intents:** `_deterministic_intent` gained a system-stats pattern and is now consulted in chat `ask()` before LLM tiers for read-only local tools (`get_system_stats`, `list_files`, `search_memory`); verified live: `ask("what are my system stats?")` → tool result, source `deterministic_intent`. General LLM tool-calling still depends on model capability |
| RPC-P5-01/02/04 pytest clusters (17 serial / 26 parallel on 5.2 GB host, py3.14) | **Not reproducible with pinned deps** on Python 3.12 *and* 3.14 here (gear0-memory, code-sandbox, sqlite-helper, hardware-fixture, upgrade/restore clusters all pass; 54 + 105 tests). Real-PC factors were RAM/disk below floor + parallel isolation under pressure. One unhandled-thread-exception abort path in gate47 session-binding remains a known flake source under load |
| RPC-P7-15/17/18/20/21 Gear0.5/MainBrain/Specialist "not callable" | **Naming-probe mismatch, not missing code:** `Gear05MicroRouter`/`get_gear05_router`, `SmolLMRunner`/`gear0_5_smolLM_generate`, `MainBrain.reason/sleep/wake`, `specialist_registry.candidates_for/execution_specialists` all exist and are used by `router.py`; verified callable. NLU/Gear0.5/MainBrain execution without model files honestly degrades (RY-03) |
| RPC-P10-03 llama-server vs Ollama blob format | **By design:** Gear 0.5 owns standalone GGUF via pinned models; Ollama's internal store is not a Gear 0.5 artifact. Needs RY-03 landing + step-3 review |
| RPC-05/RPC-G4 RAM/disk floor, RPC-P11-02 `--purge-data` safety skip, Tier-B WiFi, voice E2E | **External/owner-gated** — unchanged; gate behaviour correct (fail-safe abort, documented override) |

---

## Not Verified (G4 / hardware-dependent)

**Numbering note:** this table keeps the historical RC1 numbering used in the
earlier verification rounds (G4-2 reboot, G4-3 voice, G4-4 memory pressure,
G4-5 live GNOME approval card, G4-7 **socket activation**, G4-8 rollback).
`docs/VM_HARDWARE_VERIFICATION_CHECKLIST.md` uses a different runnable
G4-1…G4-8 mapping (G4-6 = cross-UID D-Bus, G4-7 = partial-install rollback,
G4-8 = uninstall), and the G11 drills use V-numbers. Do not read a "G4-7 PASS"
in older notes as rollback.

| Item | Reason |
|---|---|
| RY-03 full pinning | DONE in MANIFEST (2026-12-17, live HF API): 32/32 entries pinned with revision + SHA-256 + exact size; `check_pins_file.py` accepts 32/32. Five substitutions where no upstream exists (Qwen3-32B, Qwen2.5-Coder-7B-Instruct, Qwen3-30B-A3B, lion-ai GLiNER2, illuni YOLO11n AGPL). Licence obligations for restricted entries: `models/LICENSE_REVIEW.md` |
| G4-2 Reboot persistence | Requires VM reboot + snapshot |
| G4-3 Voice E2E | Requires real audio hardware + Ollama model |
| G4-4 Memory pressure | **PARTIAL PASS** — `celina-eventd` 60-min idle soak passed (RSS slope 0.21 MB/h ≤ 2.0, 0 restarts, 0 D-Bus drops, 0 journal warnings, MemoryPeak 96 MB). Remaining: concurrent model-load pressure (Gate 1), 16/32 GB profiles, real GPU VRAM release, fresh-user clean-HOME check |
| G4-5 Live GNOME approval UI | Requires live desktop session + screenshots |
| G4-7 (historical numbering) Socket activation | **PASS** (live `systemd-socket-activate`, fd 3/4 adopted; see RELEASE_STATUS G06) — no longer blocked. This is *not* the checklist's G4-7 rollback row, which stays unverified |
| G4-8 Rollback/uninstall | Requires live install + rollback test |
| V5/V9 GPU + reboot remainder | V5/V9 CPU/process-restart portions PASS (2026-12-16); GPU VRAM-release, live-child unconfirmed-cleanup fault injection, and guest reboot still NOT VERIFIED |
| G01/G08 GPU memory release | Emulated VMSVGA / llvmpipe — no Vulkan device; needs a real GPU host |

**Release verdict: NOT RELEASE-VERIFIED — NO-GO** (per repo docs; blocked on RY-03 and G4)

---

## WSL full suite at `5e5dc80` (2026-12-16)

**Checkout:** clean clone of `main` in WSL2 (disposable copy), no dirty tracked entries.
**Environment:** WSL Ubuntu 26.04, Python 3.14.4 (`/root/venv`), Node v22.22.1 (official tarball, SHA-256 verified), Bandit 1.9.4 (isolated `--target`), native `celina_gear0_ffi.so` built from `celina_rust` (SHA-256 `ed3492d25870a60b73381f550d853014982c8cbe0898dc1036f32a804f0308ab`).

| Item | Result |
|---|---|
| `pytest macubuntu/tests -o addopts='' -p no:cacheprovider -q` | **7211 passed, 8 skipped, 0 failed**, 4 subtests, 245.08 s, `PYTEST_RC=0` |
| Remaining skips | 5 voice real-model, 1 orchestrator real-model, 1 connector ALLOW branch (trusted issuer absent), 1 superseded wiring test |
| Archived log | `/home/tester/work/TEST_RESULTS-5e5dc80.log` |

This is a WSL-host run, not the 8 GB guest or real hardware.
