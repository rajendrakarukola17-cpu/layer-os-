# G07 model decision table

Generated from `models/pins.proposed.json` at candidate `5e5dc807ab47dae6da703409dbcb6dce3ab18740`.
No production pin, hash or licence was changed. Every unverified entry stays BLOCKED.
Metadata comes from public Hugging Face API responses; it is publisher-provided, not
independently verified. No token was requested, sent or stored.

## Summary

- 32 proposed entries, 31 repositories.
- **26 RESOLVED, 6 BLOCKED.**
- Licences: 14 apache-2.0, 4 mit, 4 "other", 2 "NOT PUBLISHED IN MODEL CARD",
  1 cc-by-nc-4.0, 1 llama3.2, 6 NOT VERIFIED.
- 20 repositories refuse unauthenticated access (HTTP 401). That is an access
  decision for the owner, not a token request.

## A. Six unresolved entries

| Artifact | Source | Cause | Decision needed |
|---|---|---|---|
| `gliner2-edge-multi.int8.onnx` | `urchade/gliner2_multi-v1` | HTTP 401 | Owner access route, or keep blocked |
| `qwen3.5-32b-q4_k_m.gguf` | `Qwen/Qwen3.5-32B-GGUF` | HTTP 401 | Owner access route, or keep blocked |
| `qwen3.5-coder-7b-q4.gguf` | `Qwen/Qwen3.5-Coder-7B-GGUF` | HTTP 401 | Owner access route, or keep blocked |
| `knowledge-moe-32b-q4.gguf` | `knowledge/moe-32b-GGUF` | HTTP 401 | Owner access route, or keep blocked |
| `yolov11-nano.onnx` | `ultralytics/yolo11` | Path not present (repo ships `.pt`) | Approve a diff-first public substitution proposal, or keep blocked |
| `speechbrain-ecapa.onnx` | `speechbrain/spkrec-ecapa-voxceleb` | Path not present (no ONNX) | Approve a diff-first public substitution proposal, or keep blocked |

## B. Eight resolved entries with flagged licences (proposal only)

| Artifact | Source | Licence | Action |
|---|---|---|---|
| `arch-router-1.5b-q3_k_m.gguf` | `katanemo/Arch-Router-1.5B.gguf` | other | Owner must review terms |
| `lfm2.5-1.2b-thinking-q4_k_m.gguf` | `LiquidAI/LFM2.5-1.2B-Thinking-GGUF` | other | Owner must review terms |
| `lfm2.5-vl-3b-q4.gguf` | `LiquidAI/LFM2.5-VL-3B-GGUF` | other | Owner must review terms |
| `qwen2.5-coder-3b-q4.gguf` | `Qwen/Qwen2.5-Coder-3B-Instruct-GGUF` | other | Owner must review terms |
| `skywork-or1-math-7b-q4.gguf` | `lmstudio-community/Skywork-OR1-Math-7B-GGUF` | NOT PUBLISHED IN MODEL CARD | Owner must obtain licence |
| `llama-3.2-3b-sql-instruct-q4.gguf` | `brittlewis12/Llama-3.2-3B-Instruct-GGUF` | NOT PUBLISHED IN MODEL CARD | Owner must obtain licence |
| `readerlm-v2-1.5b-q5.gguf` | `mradermacher/ReaderLM-v2-GGUF` | **cc-by-nc-4.0** | **Non-commercial**: accept or descope |
| `llama-guard-3-1b-q4.gguf` | `QuantFactory/Llama-Guard-3-1B-GGUF` | llama3.2 | Owner must review the Llama licence |

## C. Rule

A pin is usable only when its exact artifact has an approved source, immutable revision,
verified digest and reviewed licence. Repository-level licence metadata does not prove
per-artifact terms. The table records evidence; it does not approve any model.
