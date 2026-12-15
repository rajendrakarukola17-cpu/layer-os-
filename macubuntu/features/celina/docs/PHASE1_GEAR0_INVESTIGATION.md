# Phase 1 — Gear 0 tokenizer / embedding fallback investigation (read-only)

Status: **investigation complete; no code, database, pin, or model changed.**
Executed 2026-12-10 in disposable subprocesses (WSL Ubuntu, venv CPython,
disposable `/tmp` HOMEs and DBs only; repo imported read-only with
bytecode writing disabled). Cosine values below are **measured**, with
float32 rounding treated as approximate (identical-text cosine measured
1.000000119 — slightly above 1.0). Runner: `gear0_investigation.py`
(scratch, not committed). Scope note: claims cover the *current* Gear 0
embed/rerank/extract code paths only. ONNX Runtime is legitimately used
elsewhere (voice VAD/TTS in `voice.py`/`gear0_voice.py`) — that is
outside Gear 0 embedding and was not assessed here; nothing here proves
neural paths could never be re-enabled elsewhere.

## Findings

### Determinism (verified)
Fallback embeddings are bit-identical across `PYTHONHASHSEED=1`, `2`,
and `random` (SHA-256-derived bucket indices, no process-randomized
`hash()`). `onnxruntime` is **not loaded** by importing `gear0`
(`'onnxruntime' in sys.modules` → False), and `backend_status()` reports
`embed/rerank/extract/route = fallback` (no Arch GGUF present).
`_onnx_session()` still exists in `gear0.py:67` but has **zero callers**
in `celina_pkg` (AST/grep-verified) — dead code retained, currently
unreachable from embed/rerank/extract.

### Measured cosine characterization (fallback embedder)
| Pair | Measured cosine |
|---|---|
| identical text | 1.000000119 (float32 overshoot >1) |
| disjoint vocabularies (sampled pair) | 0.0 |
| shared-vocabulary paraphrase | 0.577 |
| synonym-heavy pair (`car automobile vehicle` / `auto motor car`) | 0.333 |
| empty / stopword-only vs normal | 0.0 (zero vectors; norm guard → 0.0, never NaN) |
| Telugu shared-token pair | 0.707 |
| 3000-token repeat vs single token | 1.0 |

### Hash collisions are structural (measured)
2000 distinct synthetic tokens occupy 383 of 384 buckets. Distinct
words colliding into one bucket are **indistinguishable**: `tok8` and
`tok16` (bucket 171) have cosine exactly 1.0. Disjoint texts therefore
do *not* always score zero — sampled disjoint pair scored 0.0, but
single-token texts collide at rate ≈ 1 − 383/384 occupancy saturation;
collision cosine is exactly 1.0 whenever two texts' stemmed token sets
hash to the same bucket multiset profile. This is inherent to
384-bucket hashed bag-of-words, not a bug per se — but it bounds any
relevance claim: fallback scores are lexical-overlap proxies with
collision noise, never neural relevance.

### Cross-encoding compatibility is asymmetric (measured)
- JSON-encoded row (written with numpy disabled) → float32 lookup: **hit** ✓
  (JSON decode path handles list blobs; identical text scores 1.0)
- Float32-encoded row → numpy-disabled lookup: **miss** ✗ — the JSON
  decode attempt on binary float bytes fails and the row is silently
  skipped (`continue`). Same `EMBEDDER_ID`, different outcome purely
  from which process configuration wrote/read. On any host where
  numpy is present both directions decode; the asymmetry bites only
  numpy-less processes, but it is real and was invisible until measured.
  (Scope qualifiers: the “no production caller of `cache_store`”
  finding is a static source search over `celina_pkg` at investigation
  time — dynamic/plugin loading paths are not excluded by it; and no
  representative corpus measurement exists, so expected miss rates
  for any decoder policy are **unmeasured**, not estimated.)
- API contract note: `cache_store`/`cache_lookup` require `db_path`
  as `Path` (annotation-typed); passing `str` raises `AttributeError`
  (`'str' has no attribute 'parent'/'exists'`) — measured incidentally;
  current in-repo callers pass `Path` or `None`.
- **Untagged-format ambiguity (candidate policy, measured in disposable
  fixtures):** rows carry no format tag, so some blobs cannot be
  classified with certainty. A 1,536-byte blob that is *both* valid
  JSON (384 finite numbers) and finite float32 (any ASCII JSON text of
  that length unpacks to finite denormals on LE) is **selected as
  JSON** under the prefix rule — the float interpretation is never
  tried; it is not skipped. Conversely, a legitimate float row whose
  first byte is `[` (0x5B) is JSON-classified and lost as a miss.
  Byte order: writers have used numpy native-order `tobytes()` since
  introduction (`f363fb7`, verified in git history); supported arches
  are x86_64/aarch64 (both little-endian), but the byte order of every
  historical row is *not* known — only that no in-tree writer ever
  wrote big-endian. Conservative policy: prefix ⇒ JSON-only,
  exact-length ⇒ float-only, parse failure ⇒ skip+count; ambiguous
  legitimate rows may be skipped or misselected (bounded; no crash
  observed in the malformed cases tested — the no-crash claim is
  limited to those cases).

### Corrupt-row behavior (characterized, unchanged)
With garbage-blob and wrong-dimension (3-float) rows seeded into
`l1_cache_v2`, lookup of a valid text still returns the valid hit;
corrupt rows are **silently skipped** (`except: continue` + length
gate) with no counter, log line, or telemetry — storage corruption is
operationally invisible (the P2-02 surfacing gap). Legacy `l1_cache`
rows are never read (lookup miss on legacy-only text ✓) and their
count is unchanged by store/lookup ✓.

## What this does not establish

- Neural quality of anything (no ONNX path exercised; tokenizer
  contract remains NOT VERIFIED — no artifacts exist locally).
- Retrieval quality on real corpora (measurements above are probes,
  not benchmarks; no relevance judgments).
- Behavior of any *other* embedder path outside `gear0.py` current
  code (scoped claim only, per approval).

## Recommended next steps (each needs separate approval)

1. **Failure surfacing (small):** count/log skipped corrupt rows in
   `cache_lookup` (+ telemetry counter), fixture-pinned. Diff-first.
2. **Cross-encoding guard:** either decode float blobs without numpy
   (struct.unpack path) or stamp encoding in the row — design choice,
   needs compatibility review against existing stored rows.
3. **Dead-code decision:** remove or formally quarantine `_onnx_session`
   so "disabled neural path" is structural, not conventional.
4. Tokenizer verification proper: blocked on pinned artifacts (G07)
   + reference vectors; protocol already recorded in
   `PHASE1_GEAR0_TOKENIZER_CONTRACT.md`.
