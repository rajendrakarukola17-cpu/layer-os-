# Phase 1 — decision-ready approval package (2026-12-11)

**Purpose:** one document containing everything needed to approve or
descope each held action. Nothing here has been executed: no downloads,
no pin changes, no default-on, no D-06, no devices, no signing/pilot/push.
Evidence separation is preserved throughout (fixture / guest / real /
release). Full per-artifact research: `PHASE1_MODEL_PREP_RECORD_20261211.md`.

**Technical (non-approval) open items, for the record:** argv-exact
binding full-suite run in progress at writing; VM stage-8 live-install /
power-off-mid-publish cases prepared, not yet run; stage-00 guest finding
(post-gate Python step needs `defusedxml` in the *system* interpreter —
guest workaround prepared). These are execution queue items, **not**
approval blockers, and are tracked separately from §5 below.

## 1. Models — what Phase 1 actually requires

### Tier R1 — gate-evidence minimum (required to unblock V5/V9)

| Artifact (exact) | Source / publisher | Immutable revision | SHA-256 | License | Size | Intended use | Alternatives if descoped |
|---|---|---|---|---|---|---|---|
| llama-server binary — **specific nightly asset to be named by owner** (e.g. `llama-b<build>-bin-linux-x64.tar.gz` from `ggml-org/llama.cpp`) | GitHub `ggml-org/llama.cpp` releases | build tag (TBD by owner) | TBD at naming (GitHub-published digest is same-source until locally re-hashed) | MIT (llama.cpp) | ~50–200 MB asset-dependent | Owned lifecycle evidence (V5/V9): spawn/chat/unload/memory | Build from pinned source tag instead (heavier, needs toolchain) — still needs owner naming |
| `smollm2-135m-q4_k_m.gguf` ← `SmolLM2-135M-Instruct-Q4_K_M.gguf` | `bartowski/SmolLM2-135M-Instruct-GGUF` (third-party quantizer; base: HuggingFaceTB SmolLM2) | `09816acd5d99df7be770d85ea30822623dab342c` | `2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d` | apache-2.0 (card + README frontmatter; no LICENSE file in repo) | 105,454,432 B | Gear05 cleanup worker; smallest worker for V5 lifecycle/memory evidence | `qwen3.5-0.8b` (R2) as the single V5 worker instead |

### Tier R2 — default-runtime completeness (needed for representative default behavior)

| Artifact | Source / revision / digest | License | Size | Intended use | Alternative |
|---|---|---|---|---|---|
| `qwen3.5-0.8b-q5_k_m.gguf` ← `Qwen3.5-0.8B-Q5_K_M.gguf` | `unsloth/Qwen3.5-0.8B-GGUF` @ `6ab461498e2023f6e3c1baea90a8f0fe38ab64d0`, `c3ef5827b322c4be08a3a26ce424460d8b37daf593356c2cc1f4e40a7ab0581b` | apache-2.0 declared (README links base Qwen LICENSE) | 590,057,728 B | Gear05 default general worker | smollm2-only gear05 (reduced quality) |
| `bekko-embedding-a8m.onnx` | `code-kaito/Bekko-Embedding-v1-a8m` — **HTTP 401, revision/digest unknown** | unknown | unknown | Gear0 neural embedding | **Current deterministic SHA-256 fallback** (already default; honest label) |
| `tinybert-l2-msmarco.int8.onnx` (pin name absent upstream; variants `onnx/model_qint8_*.onnx`) | `cross-encoder/ms-marco-TinyBERT-L-2-v2` | unknown (not recorded) | unknown | Gear0 rerank | Current lexical rerank fallback |
| `gliner2-edge-multi.int8.onnx` | `urchade/gliner2_multi-v1` — **HTTP 401, unknown** | unknown | unknown | Gear0 NER/PII | Current regex fallback |
| `arch-router-1.5b-q3_k_m.gguf` | `LemonadeTile/Arch-Router-1.5B-GGUF` — **HTTP 401, unknown** | unknown | unknown | Gear0 routing (GGUF) | Current rule router fallback |
| `sensevoice-small-q8_0.gguf` / `svara-tts-v1.gguf` | `lovemefan/SenseVoice-gguf` / `svara/svara-tts-v1-gguf` — **HTTP 401, unknown** | unknown | unknown | Voice ASR+emotion / TTS | Defer voice feature (G12 stays open) |
| `qwen3.5-9b-q4_k_m.gguf` (+ q6, 32B tiers) | `Qwen/Qwen3.5-9B-GGUF` etc. — **HTTP 401, unknown** | unknown | unknown (~5–6 GB class, not recorded) | Main Brain tiers 8/16/32 GB | Smaller tiers only; or defer Main Brain feature |

### Tier R3 — specialist features (each independently descopeable)

19 specialists (coder, phi-4-mini debugger, qwen2.5-coder diagram —
**research-only license, do not ship**, skywork math, llama-3.2 SQL
(general≠SQL, license unverified), tablegpt2, nuextract, qwen3.5-vision,
paddleocr-vl, lfm2.5-vl, yolov11 (no ONNX shipped), speechbrain-ecapa
(no ONNX shipped), hy-mt3, granite-4.2-8b citation (Apache, §6),
readerlm-v2, llama-guard, graft, granite-4.2-3b json (Apache, §6),
knowledge-moe). Only the two granite specialists are approval-ready
today; all others need sourcing/license decisions in the prep record.
**Phase 1 gates do not require R3 artifacts** — they gate features, not
readiness evidence. Recommended: approve R1 now; decide R2 per-feature;
descope/defer R3 explicitly rather than leaving them BLOCKED-open.

### Provenance limitations (all tiers)

HF LFS SHA-256 values are same-source assertions (integrity reference,
not independent trust). bartowski/unsloth are third-party quantizers —
digest trust includes the quantizer. No signatures recorded. At pin time:
approved-channel download to quarantine → local re-hash → license/NOTICE
capture → `verify_model_hash_strict` runtime check. HTTP 401 rows have
**no** digest/license/size — nothing invented; each needs an access-route
decision (owner-provided credentials stay in owner channels) or descope.

## 2. BD-5 decision package

**Binding (recommendation):** enforce kernel binding at dispatch —
require `verified` (starttime-pinned owned pid + exact model/port argv
incl. spawn-argv equality + listening-socket inode ownership + strict
`/models` id) immediately pre-chat, re-verify post-chat; unverified =
refuse. Capture stays at spawn in `llama_server`; gear05 observe-only
hooks become gates in the same change. Risks: `/proc` availability variance
(hidepid/non-Linux → fail-closed refusals in odd environments — acceptable,
documented); tiny capture races (mitigated by starttime+argv+inode triple).
Tests: existing 17 binding tests + fake-server refusal tests + guest rerun.

**Memory release:** `verified` = pid absent (starttime-pinned) + no GPU
memory for pid. Global `MemAvailable` is context only (implemented).
GPU vendor absence (incl. ROCm-only) = unverified — V5 on such hosts
records "unverified", never "released".

**Runner:** recommend production entrypoints reject injected runners
unless an explicit test-only opt-in env is set (today: contract stated in
code, production callers verified `runner=None`). Risk: test harnesses
using injection must set the opt-in; mitigation is a one-line env in
fixtures. Decision needed: enforcement strictness + opt-in name.

## 3. BD-1 default-on and D-06

**BD-1 default-on (exact change when approved):** flip hook condition
from `CELINA_ADMISSION_ENROLL == "1"` to enabled unless
`CELINA_ADMISSION_ENROLL == "0"` (DRY_RUN still skips); regenerate the
single `config.py` pin in the same commit. Risks: startup failures where
gate roots are corrupt/unwritable (fail-closed by design — intended);
non-daemon tooling enrolls too (same protection). Prerequisites: guest
evidence already gathered; staged rollout via env override. **Rollback:
set `CELINA_ADMISSION_ENROLL=0`** (verified semantics in tests) or revert
commit+pin together.

**D-06 (held redesign) — reviewed 2026-12-11, draft NOT safe as-is:**
the original string defects were partially fixed in Dec commits, but
verification shows two fixes are functionally wrong/inverted
(`ydotoold.service` in uninstall vs the installed/enabled
`ydotool.service` — the enabled unit is orphaned; ebpf-sensor targets
`/etc/systemd/system` while the .deb installs to `/usr/lib/systemd/system`
and prerm already handles it). Remaining functional defects: no
system-unit disable-before-delete (hw-probe dangling wants-link),
dual-scope slices treated as user-only, broker `.socket` missing,
template instances never enumerated, four wrong-path deletions
(NetworkManager/apt-conf/firefox/chromium paths that match no installer
destination), a long missing-cleanup inventory (llama-proxy socket+unit,
tmpfiles/ananicy/snapper destinations, 8 Celina wrappers, tracker
drop-in…), unconditional deletes with no snapshot/lock/identity check,
mid-script purge confirmation, swallowed failures + unconditional
success banner. The receipt-based redesign direction is correct but
incomplete: it additionally needs post-install receipt hashes recorded
at write time (rendered/generated files can never `cmp`-match shipped
source), an installer-side receipt pass for user/plain-install sites,
uninstall-self-snapshot before first deletion, upfront confirmation,
system-unit sequencing, `dpkg-query -S` ownership pre-checks, and a
complete destination registry derived from installer sources (not from
the current uninstall lists). **Exact change when approved:** fix the
inverted/wrong-path/missing inventory, then implement the receipt
redesign per the review checklist; prove with guest drills (dry-run
hash-diff, live guest uninstall with seeded divergences, reboot
cleanliness, idempotence) before any live-host use.
**Rollback:** guest snapshot revert; production rollback = reinstall
prior generation (coordinator), never ad-hoc file edits. No live
uninstall on any real host until then — unchanged hold. (Guest-only
drill of the *current* defective script to document orphans is planned
as evidence, on the disposable overlay only.)

## 4. Real-device and remaining VM tests

- **Devices:** x86_64 machines at 8/16/32 GB (one GPU, one non-GPU),
  Secure Boot on/off variants (observe-only). Android/iOS continuity
  devices are **future-stage** (Connect), not Phase 1 gate evidence.
- **Data touched:** disposable guest images + synthetic stores only;
  production data, personal files, and existing VMs untouched (verified
  pattern in §§6–8 evidence runs).
- **Safeguards:** snapshot before each case, scratch homes/roots,
  kill-switch = destroy overlay (base image read-only backing).
- **Remaining VM cases:** live (non-dry) install completion + verify
  (stage-8 prepared), interruption→rollback (stage-8), power-off
  mid-publish (stage-8), V3 kernel, V4 destructive opt-ins, V10
  coordinated capture/restore, V5/V9 after R1 approval.

## 5. CI, review, signing, pilot, push — what each needs

| Action | Requires | Can proceed without publishing? |
|---|---|---|
| Exact-candidate CI (G10) | Frozen SHA + pinned container + retained logs (procedure drafted) | **Partly now:** local exact-tree runs already retained; hosted CI needs your push approval |
| Independent security review (G06) | Named reviewer ≠ author; package = threat models + trace + this file | **Yes** — reviewer can work from a tarball/tree-hash without any push |
| SBOM/signing (G14) | Key ceremony decision (Q13/Q14, held), SBOM from locked deps + pins | SBOM draft yes; signing **no** (keys held) |
| Pilot (G16) | Signed candidate + supported-config matrix + rollback triggers | No |
| Push to origin | Your explicit go (publishes 82+ commits) | n/a — this *is* the publishing decision |

## 6. KVM acceleration (authorized WSL root already available; no group change)

Benefit: near-native guest timing/boot (TCG startup/performance numbers
are emulator-bound). Verified 2026-12-11: `wsl -d Ubuntu -u root` gives a
root shell in the test distro and `/dev/kvm` is accessible — QEMU can run
KVM-accelerated as root **without** altering group membership or any
persistent security setting. Caveats: guest files created while root-owned
must be chowned back to `tester` for later unprivileged stages; KVM
evidence still ≠ physical hardware. An owner-run `usermod -aG kvm tester`
remains an alternative (reversal: `sudo gpasswd -d tester kvm`) but is
**not required** and the agent will not create passwordless sudo or
permanent privilege changes. Interactive sudo prompts, where a command
needs one, are completed by the owner personally.

## 7. Decision list (single grouped approval)

1. **Models:** approve R1 (name llama build; smollm2 pin+download);
   decide R2 per-feature (incl. LFM $10M-threshold posture, Qwen
   research-only descope-or-license, brittlewis SQL sourcing);
   descope/defer R3 explicitly; access routes for 20 HTTP-401 repos.
2. **BD-5:** binding enforcement point, memory-band policy (context-only
   already implemented), injected-runner strictness.
3. **BD-1 default-on** flip (+ pin regen) or keep env-gated.
4. **D-06** redesign authorization (fix → dry-run → guest live drill).
5. **VM/devices:** remaining BD-8 matrix + hardware list in §4.
6. **Release machinery:** CI hosting, reviewer assignment, key ceremony,
   pilot cohort, push go/no-go.

Until §7 items are approved, Phase 1 remains **NO-GO, 0/16 gates PASS** —
with all authorized implementation/testing above completed or in-band
technical execution (suite/VM runs), tracked separately from approvals.
