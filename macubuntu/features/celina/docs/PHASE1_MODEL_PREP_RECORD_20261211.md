# Phase 1 — Model preparation record (2026-12-11, metadata only)

**Status: preparation only. No model bytes downloaded, no token
requested or stored, `models/pins.proposed.json` UNCHANGED (32/32
BLOCKED, null SHA-256, `NOT VERIFIED` license).** This record groups
every per-artifact fact needed for a future pin/download approval.
BD-6 (canonical manifest wiring) remains conditional on completed
BD-5 real criteria **and** trusted supply-chain evidence — none of
the rows below is trusted evidence yet.

Sources: `models/pins.proposed.json` (32 rows), Dec 9 research in
`PHASE1_PINNING_RESEARCH.md`, and an independent unauthenticated
recheck on 2026-12-11 (HF API `?blobs=true` + GitHub releases API;
license card fields/texts for the non-SPDX rows). HTTP 401 is
recorded verbatim; it is **not** treated as proof that a token is
required or would suffice.

## Recheck outcome (2026-12-11)

- **8/8 resolved rows still MATCH** upstream SHA-256, size, repo
  SHA, and license tag exactly as researched Dec 9.
- **20/20 unresolved repos still return HTTP 401** unauthenticated.
- Not-present confirmations stand: TinyBERT ships
  `onnx/model_qint8_*.onnx` variants (arm64/avx512/…); SpeechBrain
  repo has **zero** `.onnx` files; YOLO11 repo has **zero** `.onnx`.
- llama.cpp latest release `v1.1.1` still ships only
  `nightly-tag.txt` (no binary assets).

## Class A1 — resolved, SPDX license tag (ready for pin approval)

| Local filename | Upstream repo | Actual upstream file | SHA-256 | Size (B) | Immutable revision (repo SHA) | License |
|---|---|---|---|---|---|---|
| `smollm2-135m-q4_k_m.gguf` | `bartowski/SmolLM2-135M-Instruct-GGUF` | `SmolLM2-135M-Instruct-Q4_K_M.gguf` | `2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d` | 105,454,432 | `09816acd5d99df7be770d85ea30822623dab342c` | apache-2.0 |
| `qwen3.5-0.8b-q5_k_m.gguf` | `unsloth/Qwen3.5-0.8B-GGUF` | `Qwen3.5-0.8B-Q5_K_M.gguf` | `c3ef5827b322c4be08a3a26ce424460d8b37daf593356c2cc1f4e40a7ab0581b` | 590,057,728 | `6ab461498e2023f6e3c1baea90a8f0fe38ab64d0` | apache-2.0 |
| `granite-4.2-3b-q4.gguf` | `ibm-granite/granite-4.2-3b-GGUF` | `granite-4.2-3b-Q4_K_M.gguf` | `e0406663965846ae22a403456eb826ccce5f450840491f71952f18a7cb78e7d5` | 2,244,011,552 | `c40945d71cd90f249a56985e8155551a9188dc30` | apache-2.0 |
| `granite-4.2-8b-q4.gguf` | `ibm-granite/granite-4.2-8b-GGUF` | `granite-4.2-8b-Q4_K_M.gguf` | `16a9369d0805f80b7377d25d87f937a90c05dc04ad79173a52001e42c9aab311` | 5,347,917,952 | `40810e10af3567962da08f06a982d795f4238bd5` | apache-2.0 |

Note: pins' current `hf_path` values differ in case/quant naming
from the actual upstream names above; applying a pin must correct
`hf_path` in the same change (HF paths are case-sensitive).

## Class A2 — resolved digest, non-SPDX license (needs license decision)

| Local filename | Upstream repo | Actual upstream file | SHA-256 | Size (B) | Repo SHA (short) | License record |
|---|---|---|---|---|---|---|
| `lfm2.5-1.2b-thinking-q4_k_m.gguf` | `LiquidAI/LFM2.5-1.2B-Thinking-GGUF` | `LFM2.5-1.2B-Thinking-Q4_K_M.gguf` | `4a1e1824f71091f368137b6966094461019f6af3a5aadd96033bee59fc9eaeea` | 730,899,072 | `b71945805f7d4d87dabd73e26098d44bcad6c35f` | card `license_name=lfm1.0`; LICENSE text = "LFM Open License v1.0", SHA-256 `5188f2b355da20647257a3156db5834c794e5fb5e6d8dc4d4cdbb3180e75b85b` — custom terms, owner/legal review required |
| `lfm2.5-vl-3b-q4.gguf` | `LiquidAI/LFM2.5-VL-3B-GGUF` | `LFM2.5-VL-3B-Q4_K_M.gguf` | `2436cf4bbac9a16e5dfc7799a140e583c2bc15958f4b24a391f8a8b10ecb8884` | 1,674,455,072 | `6f730e9a2c454e8af9adc29db58e638e01e5957f` | card `license_name=lfm1.0`; LICENSE text SHA-256 `30adf9d6478191fb87f2424f63ba0728598335aaf99cd2848ef17e8e545fe94b` — custom terms, owner/legal review required |
| `qwen2.5-coder-3b-q4.gguf` | `Qwen/Qwen2.5-Coder-3B-Instruct-GGUF` | `qwen2.5-coder-3b-instruct-q4_k_m.gguf` | `724fb256bec1ff062b2f65e4569e871ad2e95ab2a3989723d1769c54294730b7` | 2,104,932,800 | `f74adce6aa16316c625447af059dbebe4983757c` | card `license_name=qwen-research`; LICENSE = Qwen RESEARCH LICENSE AGREEMENT (SHA-256 `ef52482bb785733093dc9a2e8edd8e764c77d12d8e9d8f10a80c9b547d32d0f9`): **non-commercial research/evaluation only; commercial use requires a separate license from Alibaba Cloud** |

## Class B — general file resolved, pinned variant absent

| Local filename | Upstream repo | Situation | Digest on record | License |
|---|---|---|---|---|
| `llama-3.2-3b-sql-instruct-q4.gguf` | `brittlewis12/Llama-3.2-3B-Instruct-GGUF` | Pin wants the **SQL-instruct** fine-tune; upstream ships only general `llama-3.2-3b-instruct.Q4_K_M.gguf` (SHA-256 `a8e4c3e7d90a7c9022b3215c046c5a9b1a5b82e42107466dd38771b3210399d1`, 2,019,377,440 B, repo SHA `2f58b68d3e03562aedf5761dc3b88ee4ad402787`). Substituting changes the model — **do not silently substitute**. | general-file digest above; SQL-variant digest unknown | none in card (no license fields; README fetch 404 on 2026-12-11) — unverified |

## Class C — pinned file does not exist upstream as-is

| Local filename | Upstream repo | Pin wants | Upstream actually has | Decision needed |
|---|---|---|---|---|
| `tinybert-l2-msmarco.int8.onnx` | `cross-encoder/ms-marco-TinyBERT-L-2-v2` | `tinybert-l2-msmarco.int8.onnx` | `onnx/model.onnx`, `onnx/model_qint8_{arm64,avx512,avx512_vnni,…}.onnx` | quant flavour + exact reference-vector choice |
| `speechbrain-ecapa.onnx` | `speechbrain/spkrec-ecapa-voxceleb` | `ecapa-tdnn.onnx` | zero `.onnx` (`.ckpt` only) | conversion step vs different source |
| `yolov11-nano.onnx` | `ultralytics/yolo11` | `yolo11n.onnx` | zero `.onnx` (`.pt` only) | export step vs different source |

## Class D — unresolved upstream access (21 rows / 20 repos, HTTP 401)

Digest/revision/license for every row below are **unknown — not
invented**. Unauthenticated status on 2026-12-11: HTTP 401 for all
20 repos. Cause (gated/private/renamed/auth-gated) undetermined.

| Local filename | Upstream repo (`hf_path` in pin) |
|---|---|
| `bekko-embedding-a8m.onnx` | `code-kaito/Bekko-Embedding-v1-a8m` |
| `arch-router-1.5b-q3_k_m.gguf` | `LemonadeTile/Arch-Router-1.5B-GGUF` |
| `gliner2-edge-multi.int8.onnx` | `urchade/gliner2_multi-v1` |
| `botpsy-0.8b-q4_k_m.gguf` | `botpsy/BotPsy-0.8B-GGUF` |
| `sensevoice-small-q8_0.gguf` | `lovemefan/SenseVoice-gguf` |
| `svara-tts-v1.gguf` | `svara/svara-tts-v1-gguf` |
| `qwen3.5-9b-q4_k_m.gguf`, `qwen3.5-9b-q6_k.gguf` | `Qwen/Qwen3.5-9B-GGUF` (2 rows, 1 repo) |
| `qwen3.5-32b-q4_k_m.gguf` | `Qwen/Qwen3.5-32B-GGUF` |
| `qwen3.5-coder-7b-q4.gguf` | `Qwen/Qwen3.5-Coder-7B-GGUF` |
| `skywork-or1-math-7b-q4.gguf` | `Skywork/Skywork-OR1-Math-7B-GGUF` |
| `tablegpt2-7b-q4.gguf` | `TableGPT/TableGPT2-7B-GGUF` |
| `nuextract-1.5-q4.gguf` | `numind/NuExtract-1.5-GGUF` |
| `qwen3.5-2b-vision-q4.gguf` | `Qwen/Qwen3.5-VL-2B-GGUF` |
| `paddleocr-vl-0.9b-q4.gguf` | `PaddlePaddle/PaddleOCR-VL-GGUF` |
| `hy-mt3-1.8b-q5_k_m.gguf` | `Tencent-Hunyuan/HY-MT3-1.8B-GGUF` |
| `readerlm-v2-1.5b-q5.gguf` | `jinaai/ReaderLM-v2-GGUF` |
| `llama-guard-3-1b-q4.gguf` | `meta-llama/Llama-Guard-3-1B-GGUF` |
| `graft-1b-agentic-q6.gguf` | `graft/Graft-1B-Agentic-GGUF` |
| `knowledge-moe-32b-q4.gguf` | `knowledge/moe-32b-GGUF` |
| `phi-4-mini-3.8b-q4.gguf` | `microsoft/Phi-4-mini-instruct-GGUF` |

## Class E — llama-server binary (no pin row exists yet)

Latest release `v1.1.1` ships only `nightly-tag.txt`. Prior-session
research recorded nightly `b13171` assets carrying GitHub API
SHA-256 digests (single-source until locally re-hashed).
**No build is named here.** Naming a specific build asset +
digest is an owner decision (grouped request G5 below); any future
download must be re-hashed locally before trust.

## Intended use (in-tree catalogs: `download_models.MANIFEST`, `models.yaml`, `gear05.WORKER_MODELS`)

- **Gear0 decision layer:** `bekko-embedding-a8m.onnx` embedding ·
  `tinybert-l2-msmarco.int8.onnx` rerank · `arch-router-1.5b-q3_k_m.gguf`
  router · `gliner2-edge-multi.int8.onnx` GLiNER slot extraction.
- **Gear05 workers (owned per-request):** `qwen3.5-0.8b-q5_k_m.gguf`
  general {short_gen, extract, translate_short} ·
  `botpsy-0.8b-q4_k_m.gguf` tools {single_tool} ·
  `smollm2-135m-q4_k_m.gguf` cleanup {short_gen} ·
  `lfm2.5-1.2b-thinking-q4_k_m.gguf` reasoning (on-demand only, never
  auto-selected).
- **Voice:** `sensevoice-small-q8_0.gguf` ASR + emotion ·
  `svara-tts-v1.gguf` TTS.
- **Main brain tiers:** `qwen3.5-9b-q4_k_m.gguf` (8 GB) ·
  `qwen3.5-9b-q6_k.gguf` (16 GB) · `qwen3.5-32b-q4_k_m.gguf` (32 GB).
- **Specialists:** `qwen3.5-coder-7b-q4.gguf` coding/debug ·
  `phi-4-mini-3.8b-q4.gguf` debug · `qwen2.5-coder-3b-q4.gguf` diagram ·
  `skywork-or1-math-7b-q4.gguf` math · `llama-3.2-3b-sql-instruct-q4.gguf`
  SQL · `tablegpt2-7b-q4.gguf` data/CSV · `nuextract-1.5-q4.gguf`
  extraction · `qwen3.5-2b-vision-q4.gguf` vision (needs mmproj) ·
  `paddleocr-vl-0.9b-q4.gguf` OCR · `lfm2.5-vl-3b-q4.gguf` GUI ·
  `yolov11-nano.onnx` detection (ONNX runtime, not llama-server) ·
  `speechbrain-ecapa.onnx` speaker ID (ONNX) · `hy-mt3-1.8b-q5_k_m.gguf`
  translate · `granite-4.2-8b-q4.gguf` citation/RAG research ·
  `readerlm-v2-1.5b-q5.gguf` HTML cleanup · `llama-guard-3-1b-q4.gguf`
  safety · `graft-1b-agentic-q6.gguf` agentic ·
  `granite-4.2-3b-q4.gguf` JSON · `knowledge-moe-32b-q4.gguf` broad knowledge.

## License evidence — authoritative-terms recheck (2026-12-11)

Factual extraction from publisher texts (not legal advice):

- **Class A1 (apache-2.0 tag):** the declaration lives in the HF card
  tag + README frontmatter (`license: apache-2.0`, rechecked); **none
  of the four GGUF repos ships a LICENSE file** (README.md only among
  license-like siblings). unsloth's README links the base
  `Qwen/Qwen3.5-0.8B` LICENSE. So A1 license evidence today is a
  same-source declaration, not a captured license text — pin time must
  capture the license/NOTICE files from the approved download.
  Trust-chain note: `bartowski` (SmolLM2) and `unsloth` (Qwen3.5-0.8B)
  are third-party quantizers; `ibm-granite` repos are the publisher org.
  HF `author` fields observed 2026-12-11: `bartowski`, `unsloth`,
  `ibm-granite` ×2 — all eight resolved repos `gated=False` (observed,
  not a trust claim). Full immutable revisions are now recorded in
  the A1/A2/B tables above (repo SHA from the API, this session).
- **LiquidAI (lfm1.0):** §5 Commercial Use Limitation — commercial-use
  rights are conditioned on the legal entity **not exceeding $10M
  annual revenue**; above the threshold, commercial use is **not
  licensed** (§5(b)); qualified non-profits' non-commercial/research
  use exempt (§5(c)). Redistribution requires retaining notices (§4).
  Owner must confirm RayanOS's revenue posture against the threshold.
- **Qwen2.5-Coder (qwen-research):** "Non-Commercial" = research or
  evaluation only; commercial use requires requesting a license from
  Alibaba Cloud; attribution Notice required; no trademark grant.
  **Not usable as a shipped production component under these terms.**
- **brittlewis12:** zero license/README/NOTICE files among 26 siblings;
  license remains unverified. Do not assume the base Llama license
  covers this third-party quant upload without evidence.

## Verification-evidence semantics (digest ≠ trust)

The HF LFS SHA-256 values above are **published beside the artifact by
the same source** (publisher/quantizer). They prove integrity against
that stated value after a local re-hash; they do **not** independently
prove trust — a compromised publisher/quantizer account would publish
matching digest+artifact. No independent signature/mirror was relied
upon in this research (llama.cpp nightly digests are likewise
GitHub-published, single-source). Independent controls therefore live
at pin time: approved-channel download to quarantine, local re-hash,
license-text capture + hash, repo-revision pinning, and runtime
`verify_model_hash_strict`. Until then every row above is
*researched*, not *verified*.

## Verification procedure (per artifact, once download is approved)

1. Owner approves source repo + exact upstream filename + revision
   (repo SHA) + expected SHA-256/size/license per row above.
2. Download only via the approved channel into a quarantine
   directory outside the repo; never write hashes to match a file
   that was downloaded first.
3. Re-hash locally (`sha256sum`), compare to the approved digest
   and size; for runtime use, `model_integrity.verify_model_hash_strict`
   against the signed manifest (fail-closed on mismatch).
4. Record license text + provenance (repo, revision, URL, date,
   operator) in the pin entry.
5. Smoke-load on a disposable VM (BD-8 V5), measure; promote pin
   file + consumer catalogs together (BD-6 only when its own
   conditions are met).

**Rollback:** delete the quarantined artifact, revert the pin
commit (git revert), and clear any lifecycle latch only via the
operator CLI after a verified stop. Never edit a digest to match
an unverified download.

## Grouped approval requests (one list; nothing applied yet)

- **G1 — Class A1 pins + downloads:** approve pinning the 4
  apache-2.0 rows (correcting `hf_path`) and downloading those 4
  artifacts to quarantine for re-hash verification.
- **G2 — Class A2 license decisions:** LFM Open License v1.0 ×2
  (accept custom terms or descope); Qwen2.5-Coder research-only
  license (accept research-only scope or descope — it must not ship
  as a production component under that license).
- **G3 — Class B decision:** brittlewis SQL variant — source the
  SQL fine-tune elsewhere with its own digest/license, accept the
  general instruct substitution explicitly, or descope the pin.
- **G4 — Class C decisions:** TinyBERT quant flavour; SpeechBrain
  conversion/source; YOLO11 export/source (each changes what the
  pin names, so each needs its own digest path).
- **G5 — llama.cpp build naming:** approve a specific nightly
  build asset (tag + filename + digest) for download-to-quarantine
  and local re-hash.
- **G6 — Class D access routes:** per-repo owner decision
  (provide credentials/license acceptances through the owner's own
  channels — the agent will not request, receive, or store tokens —
  or descope). Until then these 21 rows stay BLOCKED with null
  digests; no hashes will be invented for them.
