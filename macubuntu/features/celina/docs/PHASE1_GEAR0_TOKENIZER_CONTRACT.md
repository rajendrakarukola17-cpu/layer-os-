# Gear 0 ONNX tokenizer/input contract — investigation (NOT VERIFIED)

**Status: no neural Gear 0 path is verified or enabled.** Embed uses the
deterministic sha256 fallback, rerank uses the lexical scorer, and
extract is regex-only. This note records what could and could not be
determined offline on 2026-12-09, and the exact evidence required
before any of the three ONNX paths may be re-enabled. Gate: G07/G13
(also G01 correctness). Nothing here authorizes downloading models.

## What exists locally today

- **No ONNX artifacts at all:** `find` over the repo finds zero `*.onnx`
  files. `models/` contains only documentation and
  `specialists/` manifests.
- **Pinning state is BLOCKED for all three Gear 0 ONNX models**
  (`models/pins.proposed.json`, 32 entries; Gear 0 subset):

  | File | Upstream repo | SHA-256 | Revision | License |
  |---|---|---|---|---|
  | `bekko-embedding-a8m.onnx` | `code-kaito/Bekko-Embedding-v1-a8m` | `None` | `None` | NOT VERIFIED |
  | `tinybert-l2-msmarco.int8.onnx` | `cross-encoder/ms-marco-TinyBERT-L-2-v2` | `None` | `None` | NOT VERIFIED |
  | `gliner2-edge-multi.int8.onnx` | `urchade/gliner2_multi-v1` | `None` | `None` | NOT VERIFIED |

  Recorded pinning failure reason for all three: TLS connection closed
  (EOF) at pinning time. `models/README.md` nevertheless describes these
  files as already fetched and SHA-verified — that text describes the
  intended state, not the current pinning state; trust the pins file.
- **Zero tokenizer machinery in code:** searching `celina_pkg` for
  tokenizer/WordPiece/SentencePiece/special-token references finds only
  comments stating the contract is unverified. There is no vocab, no
  tokenizer config, and no reference-vector test anywhere.
- **Download manifest exists but is not provenance:**
  `download_models.py` names the same repos/files; presence in a
  manifest is not a verified digest (see `RY03_PINNING_RUNBOOK.md`).

## Why the previous code was invalid (per model)

- **Bekko embedder (was ONNX, now fallback):** inputs were synthesized
  as `(hash(token) % 30000) + 1` — Python's randomized hash — fed to
  `session.get_inputs()[0]` under an assumed name, mean-pooled over all
  positions, truncated/padded assumed to 384 dims. Every one of those
  assumptions (identity of input 0, token-id assignment, special
  tokens, attention mask semantics, pooling mode, output width) was
  unverified, and hash randomization made vectors irreproducible
  across processes (proven by hash-seed probe).
- **TinyBERT reranker (was ONNX, now lexical):** same synthesized IDs,
  no query/document pair encoding (`[CLS] q [SEP] d [SEP]`,
  token-type/mask handling unknown), no verified scoring head use.
- **GLiNER2 extractor (never actually invoked):** `extract()` has
  always been regex-only; only `backend_status()` pretended otherwise
  by opening the ONNX session for display (fixed in this increment:
  status is `fallback`, session never opened, docstring corrected).
  GLiNER-style span extraction additionally needs entity-type input
  encoding and structured span outputs — a different contract entirely
  from regex label hints.

## What cannot be determined offline

Input/output names, shapes, and dtypes; tokenizer class and vocab
artifact; special-token handling; mask/token-type requirements;
pooling; maximum sequence length; pair-scoring layout; GLiNER span
encoding/decoding; quantization runtime requirements; licenses.
None of this can be read from filenames, READMEs, or dim claims
(384-dim is asserted in docs/code, not measured from an artifact).

## Required evidence before enabling any path

1. **Pin first (G07):** immutable revision + SHA-256 + license per
   artifact via `RY03_PINNING_RUNBOOK.md`; download only into a
   disposable environment, never onto a production install.
2. **Metadata dump:** record onnxruntime input/output names, shapes,
   types, and `metadata_props` from the exact pinned bytes; diff
   against the assumptions above.
3. **Tokenizer identification:** locate the tokenizer artifact/config
   at the pinned revision (vocab/tokenizer.json/SentencePiece as
   applicable) and reproduce reference tokenizations exactly.
4. **Reference vectors:** generate expected outputs with the upstream
   reference implementation for fixed probes (empty text, single
   token, long multilingual text, query/document pairs, entity spans)
   and require candidate-builder outputs to match within stated
   tolerance — including special tokens, masking, pooling, and
   (for rerank) pair layout, and (for GLiNER) span decoding.
5. **Versioned enablement:** embedder changes ship under a *new*
   `EMBEDDER_ID` (never reuse `fallback-sha256-v1`); rerank/extract
   status labels flip only with the same evidence attached. L1
   storage consequences follow `PHASE1_GEAR0_VECTOR_REBUILD_PLAN.md`.

Until steps 1–4 exist for a given model, its backend status must
remain `fallback` and no code path may open its ONNX session.
