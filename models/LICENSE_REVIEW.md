# Model licence review (RY-03 step 3)

Date: 2026-12-17. Reviewer: agent, on behalf of the repo owner.
Method: Hugging Face API `cardData.license` plus the repo's `LICENSE` file
(fetched from `huggingface.co/<repo>/resolve/main/LICENSE`) and, where the GGUF
publisher states none, the upstream base model's card or its GitHub licence.
No licence was inferred from memory.

**Owner decision (2026-12-17): pin all 32 entries.** Every entry in
`MANIFEST` now carries a verified HF revision, SHA-256 and exact size, and
`pins.proposed.json` passes `check_pins_file.py` (32/32). Pinning the hash is
an integrity record: it does not grant licence rights. The obligations below
still apply to anyone who downloads or redistributes these models.

This is a technical supply-chain record, not legal advice.

## Restricted licences (pinned, with obligations)

| File | Source | Licence | Obligation |
|---|---|---|---|
| `arch-router-1.5b-q3_k_m.gguf` | `katanemo/Arch-Router-1.5B.gguf` | Katanemo Community License (Llama-3.2-derived) | Commercial use needs a separate licence from DigitalOcean. |
| `lfm2.5-1.2b-thinking-q4_k_m.gguf` | `LiquidAI/LFM2.5-1.2B-Thinking-GGUF` | LFM Open License v1.0 | Commercial use only below USD 10M annual revenue; redistribution conditions apply. |
| `lfm2.5-vl-3b-q4.gguf` | `LiquidAI/LFM2.5-VL-3B-GGUF` | LFM Open License v1.0 | Same terms. |
| `qwen2.5-coder-3b-q4.gguf` | `Qwen/Qwen2.5-Coder-3B-Instruct-GGUF` | Qwen Research License | Non-commercial use is research/evaluation only; commercial use needs a Qwen licence. |
| `readerlm-v2-1.5b-q5.gguf` | `mradermacher/ReaderLM-v2-GGUF` | CC-BY-NC-4.0 (upstream `jinaai/ReaderLM-v2` is NC too) | **Non-commercial only** - do not use in commercial products. |
| `llama-guard-3-1b-q4.gguf` | `QuantFactory/Llama-Guard-3-1B-GGUF` | Llama 3.2 Community License | Meta's use restrictions and naming requirements apply. |
| `llama-3.2-3b-sql-instruct-q4.gguf` | `brittlewis12/Llama-3.2-3B-Instruct-GGUF` | Llama 3.2 Community License (GGUF card omits it; upstream `meta-llama/Llama-3.2-3B-Instruct`) | Same as above. |
| `skywork-or1-math-7b-q4.gguf` | `lmstudio-community/Skywork-OR1-Math-7B-GGUF` | Apache-2.0 (HF card omits it; upstream GitHub `SkyworkAI/Skywork-OR1` declares Apache-2.0) | Attribution notice. |

## Substitutions (local filename is an alias; the source is the real model)

| File | New source | Licence | Why |
|---|---|---|---|
| `gliner2-edge-multi.int8.onnx` | `lion-ai/gliner2-multi-v1-onnx` `model.onnx` | apache-2.0 | No single-file int8 ONNX exists; `gear0.py` loads one file and currently never invokes it. This is a single-file export of the same `fastino/gliner2-multi-v1` base model (fp32, 1.2 GB). |
| `qwen3.5-32b-q4_k_m.gguf` | `Qwen/Qwen3-32B-GGUF` `Qwen3-32B-Q4_K_M.gguf` | apache-2.0 | `Qwen/Qwen3.5-32B-GGUF` does not exist anywhere on HF. Closest real 32B main-brain tier. |
| `qwen3.5-coder-7b-q4.gguf` | `Qwen/Qwen2.5-Coder-7B-Instruct-GGUF` `qwen2.5-coder-7b-instruct-q4_k_m.gguf` | apache-2.0 | `Qwen/Qwen3.5-Coder-7B-GGUF` does not exist anywhere on HF. |
| `knowledge-moe-32b-q4.gguf` | `Qwen/Qwen3-30B-A3B-GGUF` `Qwen3-30B-A3B-Q4_K_M.gguf` | apache-2.0 | `knowledge/moe-32b-GGUF` does not exist; this is the closest real MoE. |
| `yolov11-nano.onnx` | `illuni/YOLO11.onnx11.q8` `yolo11n_q8.onnx` | **agpl-3.0** | Ultralytics hosts `.pt` only and its weights are AGPL-3.0; this is the only yolo11n ONNX with a declared licence. AGPL obligations apply - do not bundle into the Apache-2.0/GPL-2.0-or-later distribution without review. |

## Landed pins

All 32 entries in `download_models.py` `MANIFEST` carry revision + SHA-256 +
exact size, resolved from the live HF API (see `pins.proposed.json` and
`PROVENANCE.md`). `speechbrain-ecapa.onnx` uses
`vedk00/ecapa-voxceleb-speaker-embedding-onnx` - an Apache-2.0 ONNX export of
the exact upstream `speechbrain/spkrec-ecapa-voxceleb` model, with LICENSE and
NOTICE.

## Not covered

- Redistribution review for the non-permissive entries (above) before any
  model file is bundled into a release artifact.
- Runtime compatibility of substituted models (the GGUF/ONNX files were not
  executed here; `gear0` falls back gracefully when a file or contract is
  absent).
