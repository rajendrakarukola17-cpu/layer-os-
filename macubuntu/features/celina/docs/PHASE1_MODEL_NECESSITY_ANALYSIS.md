# Phase 1 — Model Necessity Analysis (2026-12-12)

> **SUPERSEDED (2026-12-12):** This file's descope recommendation
> (specialists/voice/main-brain "explicitly descopeable") is withdrawn
> per owner instruction — Gear 0, Main Brain, specialists, and voice
> must NOT be descoped without explicit owner approval. See
> `PHASE1_MODEL_REQUIREMENTS_AUDIT_20261212.md` for the gate/caller
> requirements audit that replaces this analysis. Factual catalog
> observations below are retained for history; conclusions are not.

**Purpose: Identify which of the 32 proposed model pins are actually needed
for Phase 1 vs. future features. Do not assume all 32 are necessary.**

## Models referenced by actual code

### gear05.py WORKER_MODELS (4 models — actually loaded by Gear 0.5 workers)

| Filename | Class | Role | Needed for Phase 1? | Reason |
|---|---|---|---|---|
| `qwen3.5-0.8b-q5_k_m.gguf` | A1 | general {short_gen, extract, translate_short} | **YES** | Primary Gear 0.5 worker |
| `botpsy-0.8b-q4_k_m.gguf` | D | tools {single_tool} | **YES** | Gear 0.5 tools worker (HTTP 401 — access route needed) |
| `smollm2-135m-q4_k_m.gguf` | A1 | cleanup {short_gen} | **YES** | Gear 0.5 cleanup worker; verified in quarantine |
| `lfm2.5-1.2b-thinking-q4_k_m.gguf` | A2 | reasoning {set()} — on-demand only | **YES** | Gear 0.5 reasoning (on-demand, never auto-selected) |

### download_models.py MANIFEST groups

**Gear 0 decision layer** (4 models — Class D, all HTTP 401):
- `bekko-embedding-a8m.onnx` — embedding (HTTP 401)
- `tinybert-l2-msmarco.int8.onnx` — rerank (Class C — not present upstream)
- `arch-router-1.5b-q3_k_m.gguf` — router (HTTP 401)
- `gliner2-edge-multi.int8.onnx` — GLiNER slot extraction (HTTP 401)

**Main brain tiers** (3 models — Class D, all HTTP 401):
- `qwen3.5-9b-q4_k_m.gguf` (8 GB)
- `qwen3.5-9b-q6_k.gguf` (16 GB)
- `qwen3.5-32b-q4_k_m.gguf` (32 GB)

**Specialists** (remaining models — Class D/C, mostly HTTP 401):
- `qwen3.5-coder-7b-q4.gguf` — coding/debug
- `phi-4-mini-3.8b-q4.gguf` — debug
- `qwen2.5-coder-3b-q4.gguf` — diagram (Class A2 — research-only license)
- `skywork-or1-math-7b-q4.gguf` — math
- `llama-3.2-3b-sql-instruct-q4.gguf` — SQL (Class B — general≠SQL)
- `tablegpt2-7b-q4.gguf` — data/CSV
- `nuextract-1.5-q4.gguf` — extraction
- `qwen3.5-2b-vision-q4.gguf` — vision (needs mmproj)
- `paddleocr-vl-0.9b-q4.gguf` — OCR
- `lfm2.5-vl-3b-q4.gguf` — GUI (Class A2 — custom license)
- `yolov11-nano.onnx` — detection (Class C — no ONNX upstream)
- `speechbrain-ecapa.onnx` — speaker ID (Class C — no ONNX upstream)
- `hy-mt3-1.8b-q5_k_m.gguf` — translate
- `granite-4.2-8b-q4.gguf` — citation/RAG research (Class A1)
- `readerlm-v2-1.5b-q5.gguf` — HTML cleanup
- `llama-guard-3-1b-q4.gguf` — safety
- `graft-1b-agentic-q6.gguf` — agentic
- `granite-4.2-3b-q4.gguf` — JSON (Class A1)
- `knowledge-moe-32b-q4.gguf` — broad knowledge

**Voice** (2 models — Class D, HTTP 401):
- `sensevoice-small-q8_0.gguf` — ASR + emotion
- `svara-tts-v1.gguf` — TTS

## Summary: What's actually needed for Phase 1

### Minimally needed (Phase 1 gates G01/G05 binding evidence)

| Model | Class | Status | Why needed |
|---|---|---|---|
| `smollm2-135m-q4_k_m.gguf` | A1 | ✅ Quarantine verified | Gear 0.5 cleanup worker; used in real-server binding test |
| `qwen3.5-0.8b-q5_k_m.gguf` | A1 | ⬜ Not downloaded | Gear 0.5 primary worker |
| `llama-server b13171` | E | ✅ Quarantine verified | Real llama-server for binding tests |

### Needed but blocked (access route or license decision)

| Model | Class | Blocker |
|---|---|---|
| `botpsy-0.8b-q4_k_m.gguf` | D | HTTP 401 — access route needed |
| `lfm2.5-1.2b-thinking-q4_k_m.gguf` | A2 | Custom license (LFM v1.0) — owner/legal review |
| Gear 0 models (4) | C/D | HTTP 401 or not present upstream |
| Main brain models (3) | D | HTTP 401 |

### NOT needed for Phase 1 (future features / specialists)

All specialist models, voice models, and main-brain tiers are for features beyond Phase 1 gates. They should be explicitly descoped/deferred rather than left BLOCKED-open.

## Recommendation

1. **Approve Class A1 pins** (smollm2, qwen3.5-0.8b, granite ×2) for download to quarantine
2. **Approve Class A2 license decisions** (LFM ×2 custom terms, Qwen research-only scope)
3. **Decide on Class B** (brittlewis SQL variant — source elsewhere, accept substitution, or descope)
4. **Decide on Class C** (TinyBERT quant, SpeechBrain conversion, YOLO11 export)
5. **Request access routes for Class D** (20 repos, HTTP 401) or descopes
6. **Explicitly descopespecialists, voice, main brain** — not needed for Phase 1 gates
