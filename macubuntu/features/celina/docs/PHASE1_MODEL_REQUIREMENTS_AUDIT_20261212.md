# Phase 1 — model requirements audit vs gates and actual callers (2026-12-12)

**Status: audit record. Nothing descoped. Phase 1 remains NO-GO
(0/16 gates PASS); G07/BD-7 unchanged — all 32 pins BLOCKED.**

This audit supersedes the recommendation in
`PHASE1_MODEL_NECESSITY_ANALYSIS.md` (2026-12-12), which suggested
explicitly descoping specialists, voice, and main-brain models.
**That recommendation is withdrawn per owner instruction:** no Gear 0,
Main Brain, specialist, or voice model is descoped without explicit
owner approval. The earlier file's factual catalog observations stand;
its descope conclusion does not.

## 1. Method (executed, not eyeballed)

- Enumerated every `.gguf`/`.onnx` literal under
  `macubuntu/features/celina/celina_pkg/**/*.py` and mapped each of the
  32 pin filenames to its non-catalog callers (scripted count, this
  session).
- Cross-checked the parallel catalogs programmatically:
  `models/pins.proposed.json` = **32** rows; `download_models.MANIFEST`
  = **32** entries, identical filename set and order;
  `specialist_registry.py` = **19** specialist `model_path` entries, all
  inside the pins; `models/models.yaml` = **22** `model_path` entries
  (19 specialists + 3 main-brain tiers), all inside the pins.
- Read the loading/selection code for each catalog to classify:
  *live path today*, *referenced but disabled with deterministic
  fallback*, or *existence-gated* (used only if the file is on disk).
- Mapped each model to the gates in
  `PHASE1_ACCEPTANCE_CHECKLIST_20261211.md` (G01–G16, BD items) that
  actually exercise it. Supply class (A1/A2/B/C/D) is from
  `PHASE1_MODEL_PREP_RECORD_20261211.md` §Class A–D, re-read this
  session; digests are not repeated here to avoid transcription drift —
  that record is the digest authority.

## 2. Catalog inventory (why WORKER_MODELS alone is not the requirement)

| Catalog | Location | Entries | Overlap with 32 pins |
|---|---|---|---|
| Pins file | `models/pins.proposed.json` | 32 rows, all BLOCKED/null SHA-256 | — (defines the set) |
| Download manifest | `celina_pkg/download_models.py:26-259` (`MANIFEST`, `GROUPS` at 273-303) | 32, grows `gear0`/`main-brain`/`specialists`/`all` groups | identical set (verified) |
| Gear 0.5 workers | `celina_pkg/gear05.py:65-92` (`WORKER_MODELS`) | 4 | subset |
| Gear 0 decision layer | `celina_pkg/gear0.py:54-57` | 4 filenames | subset |
| Voice backends | `celina_pkg/voice_backends.py:56-57` | 2 | subset |
| Specialist registry | `celina_pkg/specialist_registry.py` (19 `_add` model entries) | 19 | subset |
| YAML registry | `celina/models/models.yaml` | 19 specialists + 3 main-brain tiers | subset |
| Main Brain tiers | `celina_pkg/main_brain.py:48-52`; `specialist_registry.py:525-527` | 3 | subset |
| smolLM catalog | `celina_pkg/gear0_5_smolLM.py:35-61` (`SMOLLM_MODELS`); `config.py:505-508`; `gear0_5_micro.py:398,476` | 3 names, **different filenames** | **outside pins** (§5) |
| Installer preset | `celina_pkg/llm/preset_generator.py:37-119` (`TIER_LLM_CONFIGS`), driven by installer stage-70 (`macubuntu/stages/70-feature-celina.sh:104-111`) | 7 distinct files | **none in pins** (§5) |
| Neural launch plans | `celina_pkg/llm/neural_backends.py:84,112-113,161-163` | 5 literals | **outside pins** (§5) |
| Voice ONNX spread | `gear0_voice.py:104,150,158,214-216`; `voice.py:629,1615-1661`; `config.py:714` (`SILERO_VAD_MODEL`) | silero/whisper/vosk/piper/kokoro/wakeword | **outside pins** (§5) |

Registry docstring drift (minor, noted not fixed here):
`specialist_registry.py:15-16` claims "20 model specialists"; the
executed count of `model_path` entries is 19 (the 20th slot appears to
be `memory_daemon`, which has `model_path: ''` in YAML and no registry
`_add` with a path).

## 3. Per-model requirement vs gates and callers

"Live" = code loads/serves the file today when present. Absent
behaviour is what the code does with no file on disk — a fallback is
**not** evidence the model is unneeded; it is evidence the feature
degrades (see middle column notes). No row below is descoped.

### 3.1 Gear 0 decision layer — `download_models` group `gear0`; `gear0.py:54-57`

| Model | Class | Caller / live status | Gates exercising it | Absent behaviour |
|---|---|---|---|---|
| `bekko-embedding-a8m.onnx` | D (HTTP 401) | `gear0.py:54`; `_onnx_session` exists but `embed()` (`gear0.py:141-156`) **always** uses the deterministic SHA-256 fallback; neural path disabled pending tokenizer contract | Backlog 1 (Gear0 tokenizer/reference vectors); G07; G13 (L1 vector versioning `EMBEDDER_ID=fallback-sha256-v1`, `gear0.py:423`) | No behaviour change today (fallback already authoritative); enabling the neural embedder is blocked on reference vectors + this artifact |
| `tinybert-l2-msmarco.int8.onnx` | C (pinned file absent upstream; qint8 variants exist) | `gear0.py:55`; `rerank()` (`gear0.py:188-197`) **always** lexical | Backlog 1; G07 | No behaviour change today; neural rerank blocked on quant-flavour decision + vectors |
| `arch-router-1.5b-q3_k_m.gguf` | D (HTTP 401) | `gear0.py:57`; `route()` (`gear0.py:285-326`) **live**: tries llama-server GBNF JSON when the file exists, else `_heuristic_route`; `backend_status()` reports `gguf` iff file exists (`gear0.py:94`) | G01 (routing decision feeding dispatch); Backlog 1; G07; G03 (`--gear0` group) | Deterministic heuristic router (task-shape rules + keyword hits) — routing quality evidence (any future G01 Real claim over routing) cannot be made with the heuristic standing in for the router |
| `gliner2-edge-multi.int8.onnx` | D (HTTP 401) | `gear0.py:56`; `extract()` (`gear0.py:355-404`) **always** regex NER/PII; ONNX never invoked | Backlog 1; G07; G09 (PII extraction surface) | Regex-only extraction today; zero-shot NER claim would be false without it |

### 3.2 Gear 0.5 owned workers — `gear05.WORKER_MODELS` (`gear05.py:65-92`)

Owned-per-request lifecycle (`_llama_generate`, `gear05.py:807-948`):
spawn → `start_ready` → running check → strict served-model identity →
chat → post-chat identity re-check → confirmed cleanup (latch on
uncertain cleanup) → observe-only binding/memory evidence.

| Model | Class | Role/shapes | Gates | Absent behaviour |
|---|---|---|---|---|
| `qwen3.5-0.8b-q5_k_m.gguf` | A1 | general {short_gen, extract, translate_short}, ctx 8192 | G01, BD-5 (binding/memory per worker), G08, G07, G12 | `model_unavailable` empty-text `L3_failed` response (`_unavailable`); shape unserved locally |
| `botpsy-0.8b-q4_k_m.gguf` | D (HTTP 401) | tools {single_tool}, ctx 4096 | G01, BD-5, G07 | single_tool shape unserved by Gear 0.5 |
| `smollm2-135m-q4_k_m.gguf` | A1 | cleanup {short_gen}, ctx 2048 | G01, BD-5 (**real binding evidence exists** for this artifact class in quarantine VM test — consistency only, pin still BLOCKED), G07 | cleanup shape falls to other short_gen workers / unavailable |
| `lfm2.5-1.2b-thinking-q4_k_m.gguf` | A2 (LFM Open License v1.0 — owner/legal decision) | reasoning, shapes = ∅ (on-demand only, never auto-selected) | G01 (on-demand path), G07 (license decision gates any download) | reasoning worker unavailable on demand; no auto-selection impact |

### 3.3 Voice senses — `voice_backends.py:56-57` (Agent 3)

No G01–G16 gate names voice models explicitly; voice is Gear 0.5 scope
in-tree and would enter G12 (UAT/pilot) if voice is in pilot scope.
**Owner scope confirmation required — not descoped by this audit.**

| Model | Class | Caller / live status | Absent behaviour |
|---|---|---|---|
| `sensevoice-small-q8_0.gguf` | D (HTTP 401) | `SENSEVOICE_GGUF`; `get_asr_backend()` selects real backend only if file + executable present, else deterministic mock (`voice_backends.py` module docstring: selection rule) | Mock ASR (1 s sine WAV encoding emotion; contract-testable, not hearing) |
| `svara-tts-v1.gguf` | D (HTTP 401) | `SVARA_GGUF`; same selection rule for TTS | Mock TTS (sine WAV) |

### 3.4 Main Brain tiers — `main_brain.py:48-52`, `specialist_registry.py:525-527`, `models.yaml:573-606`

Tier-selected by detected RAM (8/16/32 GB), `keep_alive` 0/600/-1.
Dispatch sleeps/wakes the Main Brain around specialists
(`dispatch.py:380-454`) and falls back to it on specialist failure
(`dispatch.py:559-574`); it is the fallback destination, so its
absence degrades the fallback too.

| Model | Class | Tier | Gates | Absent behaviour |
|---|---|---|---|---|
| `qwen3.5-9b-q4_k_m.gguf` | D (HTTP 401) | 8 GB | G01, G08, Backlog 5 (tier matrix), G12 (supported config), G07, G03 | `reason()` returns empty Response with machine-readable error, never fabricates (`main_brain.py` docstring); 8 GB config has no brain |
| `qwen3.5-9b-q6_k.gguf` | D (HTTP 401) | 16 GB | same | 16 GB config brain unavailable |
| `qwen3.5-32b-q4_k_m.gguf` | D (HTTP 401) | 32 GB | same | 32 GB config brain unavailable |

### 3.5 Specialists (19) — `specialist_registry.py` + `models.yaml`; dispatch-selected

Dispatch (`dispatch.py:249-598`): registry entry → file/RAM/conflict/
latch checks → sleep Main Brain if needed → load specialist via owned
llama-server (GGUF only on the default runner; ONNX entries report
unsupported on that path, `dispatch.py:345-349`) → strict identity →
chat → cleanup/latch → wake brain; failure falls back toward Main
Brain unless cleanup is uncertain (`can_retry_main_brain=False`).

| Model (specialist) | Class | Gates incl. | Absent behaviour |
|---|---|---|---|
| `qwen3.5-coder-7b-q4.gguf` (coder) | D | G01 dispatch, G08 (min_ram 8 GB), G07 | coding/debug shapes unserved by specialist; Main Brain fallback |
| `phi-4-mini-3.8b-q4.gguf` (debugger) | D | G01, G08, G07 | debug shape fallback |
| `qwen2.5-coder-3b-q4.gguf` (diagram) | A2 research-only license — **must not ship as production component** under recorded terms | G01, G07 (license decision) | diagram shape fallback; license blocks production use regardless of digest |
| `skywork-or1-math-7b-q4.gguf` (math) | D | G01, G08, G07 | math shape fallback |
| `llama-3.2-3b-sql-instruct-q4.gguf` (sql) | B (pinned SQL variant absent upstream; general file ≠ SQL fine-tune; license unverified) | G01, G07 | sql shape fallback; substitution requires explicit owner decision |
| `tablegpt2-7b-q4.gguf` (csv) | D | G01, G08, G07 | data shape fallback |
| `nuextract-1.5-q4.gguf` (extract) | D | G01, G07 | extraction fallback |
| `qwen3.5-2b-vision-q4.gguf` (vision) | D | G01, G07; needs mmproj companion (not in pins — §5) | vision shape fallback |
| `paddleocr-vl-0.9b-q4.gguf` (ocr) | D | G01, G07 | ocr shape fallback |
| `lfm2.5-vl-3b-q4.gguf` (gui) | A2 (LFM v1.0) | G01, G07 (license) | gui shape fallback |
| `yolov11-nano.onnx` (yolo) | C (zero `.onnx` upstream) | G01 registry, G07; ONNX runtime "dispatch only reports present" (YAML note) | detection unavailable; no nameable artifact to pin |
| `speechbrain-ecapa.onnx` (biometric) | C (zero `.onnx` upstream) | G01 registry, G07 | speaker-id unavailable; conversion/source decision needed |
| `hy-mt3-1.8b-q5_k_m.gguf` (translate) | D | G01, G07 | translate shape fallback (distinct from gear05 translate_short) |
| `granite-4.2-8b-q4.gguf` (citation_rag) | A1 | G01, G08, G07 | research/citation fallback |
| `readerlm-v2-1.5b-q5.gguf` (html_clean) | D | G01, G07 | html_cleanup fallback |
| `llama-guard-3-1b-q4.gguf` (safety) | D | G01, G06 (safety surface), G07; `keep_alive=-1` by design | safety shape fallback — a guard that must cold-load is skipped (YAML note), so absence removes the guard path entirely |
| `graft-1b-agentic-q6.gguf` (agentic) | D | G01, G07 | agentic shape fallback |
| `granite-4.2-3b-q4.gguf` (json) | A1 | G01, G07 | json shape fallback |
| `knowledge-moe-32b-q4.gguf` (knowledge_moe) | D | G01, G08 (32 GB tier only, min_ram 24 GB), G12, G07 | broad_knowledge unavailable off the 32 GB tier by design |

### 3.6 llama.cpp binary (no pin row — Class E)

Every GGUF path above (gear05, dispatch, Main Brain, Arch-Router,
smolLM) executes an external `llama-server`/`llama-cli` binary.
The prep record §Class E records nightly b13171 digests as
single-source, no build named/pinned. Quarantine evaluation bytes for
b13171 were hash-verified locally (consistency only). G01/G07 cannot
pass production evidence without an owner-named, locally re-hashed
build (build-naming approval G5 in the prep record).

## 4. Requirements conclusion (pins)

- **All 32 pin rows remain required-by-catalog.** Removing any row
  requires either (a) removing/rewriting its caller in an
  owner-approved code change, or (b) an explicit owner descope
  decision recorded against that row. Neither has happened.
- Requirement ≠ live-today for 3 Gear-0 ONNX models (disabled neural
  paths) and ≠ shipped-usable for A2/Class B/C rows (license/variant/
  existence decisions pending). Those are approval blockers on G07,
  not grounds for agent descope.
- The two quarantine hash matches (smollm2 artifact, llama-server
  b13171) are consistency-with-source evidence for evaluation only;
  they do not satisfy any pin row (pins file unchanged, null digests).

## 5. Caller-referenced models OUTSIDE the 32 pins (new finding)

G07/BD-6 cannot close on the 32 pins alone; the following live
callers reference files that `download_models` will never fetch and
no pin row covers:

| Files | Caller | Why it matters |
|---|---|---|
| `smollm-135m.Q4_K_M.gguf`, `smolLM/smollm-360m.gguf`, `smolLM/smollm-1.7b.gguf` | `gear0_5_smolLM.py:35-61` (`SMOLLM_MODELS`); `gear0_5_micro.py:398,476` (home-path `smollm-135m.Q4_K_M.gguf`); `config.py:505-508` builds yet a third spelling `f"{SMOLLM_MODEL}.gguf"` (e.g. `SmolLM2-135M-Instruct.gguf`) | G01 explicitly names smolLM lifecycle. Three spellings for the 135M artifact across catalogs — BD-6 must canonify (filename-case/spelling corrections already flagged in checklist §D). Note pin `smollm2-135m-q4_k_m.gguf` (gear05 cleanup) is a *fourth* spelling/path for a same-class artifact. |
| `BitNet-b1.58-3B-ternary-Q4_K_M.gguf`, `LFM2-1.2B-Q4_K_M.gguf`, `LFM2-3B-Q4_K_M.gguf`, `gemma-4-E4B-it-Q4_0.gguf`, `Qwen3-14B-Q4_K_M.gguf`, `Qwen3.6-35B-A3B-Q4_K_M.gguf`, `Qwen3.8-27B-Q4_K_M.gguf` (7 distinct, verified) | `llm/preset_generator.py:37-119`; generated into `~/.config/celina/models.ini` by installer stage-70; checked by stage-99 verify | Installer now emits a Router Mode preset naming 7 files that are neither in `MANIFEST` nor pinned. Either BD-6 adopts a preset lineup (with pins) or the preset lineup is changed by owner-approved code change; today install-time config and download-time manifest disagree. |
| `BitNet-b1.58-2B-4T-i2_s.gguf`; `LFM2.5-8B-A1B-Q4_K_M.gguf` + `LFM2.5-8B-A1B-DSpark-Q4_K_M.gguf`; `Qwen3.5-4B-Q4_K_M.gguf`; `gemma-4-E4B-it-Q4_0.gguf` | `llm/neural_backends.py:84,112-113,161-163` (existence-gated launch plans) | Second parallel hardware-adaptive lineup, also unpinned; overlaps preset lineup only at gemma. |
| `silero_vad.onnx`; `whisper-tiny/ggml-tiny.bin`; `vosk-small/`; `piper/en_US-lessac-medium.onnx`, `en_US-amy-medium.onnx`, `en_GB-alba-medium.onnx`; `kokoro-v1.0.onnx`; wakeword `*.onnx` | `gear0_voice.py:104,150,158,214-216`; `voice.py:629,1615-1661`; `config.py:714` | The gear0_voice/voice.py stack is a second voice implementation beside `voice_backends` (sensevoice/svara). Its ONNX/bin artifacts have no pin rows at all. Which stack is Phase-1 canonical is a BD-6/scope decision for the owner. |
| mmproj companion for `qwen3.5-2b-vision-q4.gguf` | `models.yaml` vision note ("needs the mmproj companion file") | Pin names the GGUF only; vision verify would fail without the projector file definition. |

## 6. What BD-6 must therefore unify (unchanged blockers)

BD-6 remains blocked on (a) BD-5 real criteria completion **and**
(b) G07 trusted pins — and, per §5, on a catalog decision covering
the smolLM spellings, the preset/neural lineup, and the second voice
stack. This audit changes no pins, no catalogs, and no gate status:
**G07 remains BLOCKED 32/32; Phase 1 remains NO-GO.**
