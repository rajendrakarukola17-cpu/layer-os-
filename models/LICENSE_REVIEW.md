# Model licence review (RY-03 step 3)

Date: 2026-12-17. Reviewer: agent, on behalf of the repo owner.
Method: Hugging Face API `cardData.license` plus the repo's `LICENSE` file
(fetched from `huggingface.co/<repo>/resolve/main/LICENSE`) and, where the GGUF
publisher states none, the upstream base model's card. No licence was inferred
from memory.

Policy applied: a model is pinned in `MANIFEST` only when its upstream licence
is verifiably permissive (MIT / Apache-2.0 / equivalent). Pinned entries are
downloadable by default; unpinned entries stay behind the explicit
`--allow-unpinned` opt-in. This is a technical supply-chain record, not legal
advice - the owner makes the final call per entry.

## Resolved entries with restricted or unverified licences (kept unpinned)

| File | HF repo | Licence found | Verdict |
|---|---|---|---|
| `arch-router-1.5b-q3_k_m.gguf` | `katanemo/Arch-Router-1.5B.gguf` | Katanemo Community License (Llama-3.2-derived); commercial use requires a separate licence from DigitalOcean | hold |
| `lfm2.5-1.2b-thinking-q4_k_m.gguf` | `LiquidAI/LFM2.5-1.2B-Thinking-GGUF` | LFM Open License v1.0; commercial use limited to entities under USD 10M annual revenue | hold |
| `lfm2.5-vl-3b-q4.gguf` | `LiquidAI/LFM2.5-VL-3B-GGUF` | LFM Open License v1.0 (same terms) | hold |
| `qwen2.5-coder-3b-q4.gguf` | `Qwen/Qwen2.5-Coder-3B-Instruct-GGUF` | Qwen Research License (non-commercial = research/evaluation; commercial use requires a licence) | hold |
| `skywork-or1-math-7b-q4.gguf` | `lmstudio-community/Skywork-OR1-Math-7B-GGUF` | none published in the GGUF card, and none in the upstream `Skywork/Skywork-OR1-Math-7B` card | hold - licence unverified |
| `llama-3.2-3b-sql-instruct-q4.gguf` | `brittlewis12/Llama-3.2-3B-Instruct-GGUF` | none published in the GGUF card; upstream is the Llama 3.2 Community License | hold |
| `readerlm-v2-1.5b-q5.gguf` | `mradermacher/ReaderLM-v2-GGUF` | CC-BY-NC-4.0 (upstream `jinaai/ReaderLM-v2` is also NC) | hold - non-commercial |
| `llama-guard-3-1b-q4.gguf` | `QuantFactory/Llama-Guard-3-1B-GGUF` | Llama 3.2 Community License | hold |

To pin one of these later, the owner only needs to accept the licence and
insert the already-resolved revision/SHA-256 from `pins.proposed.json`.

## Blocked entries and the verified alternatives

| File | Blocker (exact) | Verified alternative | Why not adopted |
|---|---|---|---|
| `gliner2-edge-multi.int8.onnx` | `urchade/gliner2_multi-v1` moved to `fastino/gliner2-multi-v1`, which has safetensors only; no single-file int8 ONNX exists | `dx111ge/gliner2-multi-v1-onnx` (apache-2.0, multi-file pipeline: `encoder_int8.onnx` 321 MB + 5 files); `lion-ai/gliner2-multi-v1-onnx` (apache-2.0, single `model.onnx` 1.2 GB fp32) | `gear0.py` loads ONE file (`_GLINER_FILE`); the pipeline is multi-file and the single-file export is fp32 at 4x the size. Needs a code change and an owner decision on the RAM budget. |
| `qwen3.5-32b-q4_k_m.gguf` | `Qwen/Qwen3.5-32B-GGUF` does not exist; no Qwen3.5-32B GGUF is published by anyone on HF | none | - |
| `qwen3.5-coder-7b-q4.gguf` | `Qwen/Qwen3.5-Coder-7B-GGUF` does not exist; no Qwen3.5-Coder-7B GGUF anywhere | none | - |
| `knowledge-moe-32b-q4.gguf` | `knowledge/moe-32b-GGUF` does not exist; no matching model can be identified | none | The intended model is unknown - the owner must say what this entry should be. |
| `yolov11-nano.onnx` | `ultralytics/yolo11` hosts `.pt` weights only | `aaurelions/yolo11n.onnx` (10.7 MB, no licence declared) | Upstream Ultralytics YOLO11 weights are AGPL-3.0, and the re-upload declares no licence - not safe to pin for a project distributed under Apache-2.0/GPL-2.0-or-later. |

## Landed pin from this review

- `speechbrain-ecapa.onnx` -> `vedk00/ecapa-voxceleb-speaker-embedding-onnx`
  `model/ecapa-speaker-v1.onnx`, revision `a9cb9321...`, SHA-256
  `f46380bb...`, 83,476,039 bytes. The repo declares
  `base_model: speechbrain/spkrec-ecapa-voxceleb` (the exact upstream), is
  Apache-2.0, and ships LICENSE + NOTICE.
