# Phase 1 — Supply-chain pinning research (Q11, metadata only)

Status: **research complete, nothing downloaded, `models/pins.proposed.json`
UNCHANGED.** Approved scope was upstream-metadata research only (no artifact
downloads — Q12 = "no downloads, period"). This report is the proposal for
sign-off: applying any of it to `pins.proposed.json` is a separate approval.

Method: Hugging Face API model metadata (`/api/models/<repo>?blobs=true`;
LFS `sha256` + size per file, repo `sha`, license tag) and the GitHub
releases API for llama.cpp. No model/binary bytes were fetched. Research
date: 2026-12-09. Raw captures were local-only scratch files, not committed.

## Resolved with digest + size + revision (8)

These can be pinned today (subject to your sign-off and license review):

| Pin (local filename) | Upstream repo | Actual upstream filename | SHA-256 | Size (B) | Repo SHA | License tag |
|---|---|---|---|---|---|---|
| `smollm2-135m-q4_k_m.gguf` | `bartowski/SmolLM2-135M-Instruct-GGUF` | `SmolLM2-135M-Instruct-Q4_K_M.gguf` | `2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d` | 105,454,432 | `09816acd…` | apache-2.0 |
| `lfm2.5-1.2b-thinking-q4_k_m.gguf` | `LiquidAI/LFM2.5-1.2B-Thinking-GGUF` | `LFM2.5-1.2B-Thinking-Q4_K_M.gguf` | `4a1e1824f71091f368137b6966094461019f6af3a5aadd96033bee59fc9eaeea` | 730,899,072 | `b7194580…` | other ⚠️ review card |
| `lfm2.5-vl-3b-q4.gguf` | `LiquidAI/LFM2.5-VL-3B-GGUF` | `LFM2.5-VL-3B-Q4_K_M.gguf` | `2436cf4bbac9a16e5dfc7799a140e583c2bc15958f4b24a391f8a8b10ecb8884` | 1,674,455,072 | `6f730e9a…` | other ⚠️ review card |
| `qwen2.5-coder-3b-q4.gguf` | `Qwen/Qwen2.5-Coder-3B-Instruct-GGUF` | `qwen2.5-coder-3b-instruct-q4_k_m.gguf` | `724fb256bec1ff062b2f65e4569e871ad2e95ab2a3989723d1769c54294730b7` | 2,104,932,800 | `f74adce6…` | other ⚠️ review card |
| `granite-4.2-3b-q4.gguf` | `ibm-granite/granite-4.2-3b-GGUF` | `granite-4.2-3b-Q4_K_M.gguf` | `e0406663965846ae22a403456eb826ccce5f450840491f71952f18a7cb78e7d5` | 2,244,011,552 | `c40945d7…` | apache-2.0 |
| `granite-4.2-8b-q4.gguf` | `ibm-granite/granite-4.2-8b-GGUF` | `granite-4.2-8b-Q4_K_M.gguf` | `16a9369d0805f80b7377d25d87f937a90c05dc04ad79173a52001e42c9aab311` | 5,347,917,952 | `40810e10…` | apache-2.0 |
| `qwen3.5-0.8b-q5_k_m.gguf` | `unsloth/Qwen3.5-0.8B-GGUF` | `Qwen3.5-0.8B-Q5_K_M.gguf` | `c3ef5827b322c4be08a3a26ce424460d8b37daf593356c2cc1f4e40a7ab0581b` | 590,057,728 | `6ab46149…` | apache-2.0 |
| `llama-3.2-3b-sql-instruct-q4.gguf` ⚠️ | `brittlewis12/Llama-3.2-3B-Instruct-GGUF` | `llama-3.2-3b-instruct.Q4_K_M.gguf` | `a8e4c3e7d90a7c9022b3215c046c5a9b1a5b82e42107466dd38771b3210399d1` | 2,019,377,440 | `2f58b68d…` | none in card ⚠️ |

Notes:

- **Filename corrections are required** for every row above: upstream names
  differ in case (and `q4` → `Q4_K_M` quant naming) from the pins' `hf_path`.
  HF paths are case-sensitive; the pins as written would 404.
- ⚠️ `brittlewis12` row: the pin wants the **SQL-instruct** fine-tune; upstream
  only ships the general instruct quant. Substituting it changes the model —
  **do not silently substitute**; needs your decision (find SQL variant
  elsewhere or drop/re-scope this pin). Its card license tag is also empty
  (Llama 3.2 Community License would apply upstream — unverified here).
- ⚠️ `license: other` (LiquidAI ×2, Qwen2.5-Coder): the tag is not a SPDX id;
  the repo card must be read before pinning. Not done here (metadata only).

## Pinned filename does not exist upstream as-is (4 repos)

| Repo | Pin wants | Upstream actually has |
|---|---|---|
| `cross-encoder/ms-marco-TinyBERT-L-2-v2` | `tinybert-l2-msmarco.int8.onnx` | No such file; ONNX variants are `onnx/model_qint8_*.onnx`, `onnx/model.onnx`, … — needs quant-flavour decision |
| `speechbrain/spkrec-ecapa-voxceleb` | `speechbrain-ecapa.onnx` / `ecapa-tdnn.onnx` | No ONNX at all (`.ckpt` checkpoints only) — pinning needs a conversion step or a different source |
| `ultralytics/yolo11` | `yolo11n.onnx` | Only `.pt` weights (`yolo11n.pt` …) — ONNX is an export product, not shipped |
| `brittlewis12/Llama-3.2-3B-Instruct-GGUF` | SQL-instruct Q4 | General instruct only (see above) |

## Unresolved access failures (20 repos, HTTP 401)

`LemonadeTile/Arch-Router-1.5B-GGUF`, `PaddlePaddle/PaddleOCR-VL-GGUF`,
`Qwen/Qwen3.5-32B-GGUF`, `Qwen/Qwen3.5-9B-GGUF`, `Qwen/Qwen3.5-Coder-7B-GGUF`,
`Qwen/Qwen3.5-VL-2B-GGUF`, `Skywork/Skywork-OR1-Math-7B-GGUF`,
`TableGPT/TableGPT2-7B-GGUF`, `Tencent-Hunyuan/HY-MT3-1.8B-GGUF`,
`botpsy/BotPsy-0.8B-GGUF`, `code-kaito/Bekko-Embedding-v1-a8m`,
`graft/Graft-1B-Agentic-GGUF`, `jinaai/ReaderLM-v2-GGUF`,
`knowledge/moe-32b-GGUF`, `lovemefan/SenseVoice-gguf`,
`meta-llama/Llama-Guard-3-1B-GGUF`, `microsoft/Phi-4-mini-instruct-GGUF`,
`numind/NuExtract-1.5-GGUF`, `svara/svara-tts-v1-gguf`,
`urchade/gliner2_multi-v1`.

These are recorded as **unresolved access failures**, nothing more:
an HTTP 401 from the unauthenticated API is consistent with a gated
repo, a private or renamed repository, or auth-required API behaviour
for that org — the research did not distinguish these, and a 401 is
**not proof that any particular credential is required or would
suffice**. No token has been requested or stored. Resolving any of
these needs a user decision on access route (or explicit descoping);
several — Qwen3.5 family, BotPsy — are also Gear 0.5 worker
candidates, so this additionally blocks endpoint-binding work.

## llama-server binary

GitHub `ggml-org/llama.cpp` latest release (tag `v1.1.1`, 2026-12-04)
carries **no binary assets** (only `nightly-tag.txt`, sha256 recorded in
research scratch). Binary pinning therefore means selecting a specific
nightly build asset (published per-build with digests) — a follow-up
research step once you approve naming a build. Nothing was downloaded.

## Proposal awaiting sign-off (not applied)

1. Update `pins.proposed.json` for the 8 resolved rows: correct `hf_path`
   to the actual upstream name, set SHA-256/size/revision/license from the
   table above — after you review the `other`/empty license rows and the
   brittlewis SQL substitution question.
2. For the 4 not-present pins: decide quant flavour (TinyBERT), conversion
   vs new source (SpeechBrain ECAPA), export step (YOLO11), SQL-variant
   sourcing (brittlewis12) — or drop those pins from the release scope.
3. For the 20 unresolved-access repos: decide an access route
   (credentials/license acceptances are yours to provide — none will be
   requested or stored by the agent), or descope them explicitly.
4. llama-server: approve naming a specific nightly build to pin by digest.

Until sign-off: all 32 entries remain BLOCKED with null hashes, and the
no-download rule (Q12=C) stands.
