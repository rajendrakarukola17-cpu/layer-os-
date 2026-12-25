"""Celina Gear 0 — the always-hot decision layer (Agent 2).

Gear 0 does NOT generate text. It performs four functions:
  * semantic cache lookup (L1, on top of Agent 1's L0 exact cache)
  * reranking of retrieval results
  * intent / task-shape routing
  * zero-shot entity extraction (NER / PII)

Models (see models/README.md, fetched by download_models.py):
  * Bekko-Embedding-v1-a8m       ONNX INT8  — 384-dim multilingual embedder
  * ms-marco-TinyBERT-L-2-v2     ONNX INT8  — cross-encoder reranker
  * Arch-Router-1.5B             GGUF Q3_K_M — via llama_server (GBNF JSON)
  * GLiNER2 Edge                 ONNX INT8  — zero-shot NER / PII

Warm-at-all-times policy: ONNX sessions are created lazily once and cached
for the process lifetime (never re-loaded per call). If a model file or
onnxruntime is unavailable, functions can degrade to local fallbacks (hashed
embeddings / lexical rerank / rule router / regex NER). The unverified neural
reranker, embedder, and extractor are disabled regardless of model
presence; their deterministic fallbacks are always used. (The embedder's ONNX path built
token IDs from Python's randomized ``hash()``, so its vectors differed per
process and are not comparable to fallback vectors; see ``embed()``.)
`backend_status()` reports the selected paths, not model quality.
The deterministic fallbacks are NOT the tiny models — HANDOFF_AGENT2.md
records which path was exercised.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import struct
import threading
import time
from pathlib import Path
from typing import Any, Optional

from . import l0_cache, telemetry
from .sqlite_utils import init_production_db

try:  # numpy is the normal path; gear0 still imports without it
    import numpy as _np
except Exception:  # pragma: no cover
    _np = None

EMBED_DIM = 384
MODELS_DIR = Path(
    os.environ.get("CELINA_MODELS_DIR", Path(__file__).resolve().parents[4] / "models")
)
_BEKKO_FILE = "bekko-embedding-a8m.onnx"
_RERANK_FILE = "tinybert-l2-msmarco.int8.onnx"
_GLINER_FILE = "gliner2-edge-multi.int8.onnx"
_ARCH_GGUF = "arch-router-1.5b-q3_k_m.gguf"

_lock = threading.Lock()
_sessions: dict[str, Any] = {}
_llama: Any = None

# --------------------------------------------------------------------------
# Model session management (warm, load-once)
# --------------------------------------------------------------------------


def _onnx_session(filename: str) -> Any | None:
    """Returns a cached ONNX session for `filename`, or None if unavailable."""
    if filename in _sessions:
        return _sessions[filename]
    with _lock:
        if filename in _sessions:
            return _sessions[filename]
        session = None
        path = MODELS_DIR / filename
        if path.exists():
            try:
                import onnxruntime as ort  # type: ignore[import-not-found]

                session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
            except Exception:
                session = None
        _sessions[filename] = session
        return session


def backend_status() -> dict[str, str]:
    """Report backend indicators; session or file presence is not successful inference.

    File presence or a configuration flag is reported as ``configured-unverified``,
    never as ``real``; only an explicitly verified backend may be labelled ``real``.
    """
    # Arch-Router (GGUF) is configured-unverified when the file exists but has not
    # been verified through a successful inference call.
    route_status = "configured-unverified" if (MODELS_DIR / _ARCH_GGUF).exists() else "fallback"
    return {
        "embed": "fallback",  # tokenizer/input contract is not verified; session not opened
        "rerank": "fallback",  # tokenizer and model contract are not verified
        "extract": "fallback",  # regex-only path; GLiNER2 ONNX is never invoked
        "route": route_status,
    }


# --------------------------------------------------------------------------
# embed — Bekko 384-dim
# --------------------------------------------------------------------------

_TOKEN_RE = re.compile(r"[\w']+", re.UNICODE)


_STOPWORDS = frozenset(
    "the a an is are was were be been on in at of to for with and or "
    "how do does did i you he she it we they can could my your his her "
    "this that please me him them us am".split()
)


def _stem(token: str) -> str:
    for suffix in ("ing", "edly", "ed", "es", "ly", "s"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            stem = token[: -len(suffix)]
            if len(stem) >= 2 and stem[-1] == stem[-2] and stem[-1] not in "aeiou":
                stem = stem[:-1]  # sitting -> sitt -> sit
            return stem
    return token


def _fallback_embed(text: str) -> list[float]:
    """Deterministic hashed token embedding (384-dim, L2-normalized).

    Used only when the Bekko ONNX model is not present. Semantic quality is
    lexical, not neural — paraphrases with shared (stemmed, stopword-free)
    vocabulary score high.
    """
    vec = [0.0] * EMBED_DIM
    tokens = [
        _stem(tok) for tok in _TOKEN_RE.findall((text or "").lower()) if tok not in _STOPWORDS
    ]
    for feat in tokens:
        digest = hashlib.sha256(feat.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "little") % EMBED_DIM
        vec[idx] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def embed(text: str) -> Any:
    """Embeds `text` into a 384-dim vector (np.ndarray when numpy is present).

    Always uses the deterministic sha256-hashed fallback. The previous ONNX
    path synthesized token IDs with Python's randomized ``hash()``, so the
    same text embedded differently in every process and its vectors are not
    comparable to fallback vectors stored in the (unversioned) L1 cache.
    Replacing the hash alone would not establish a valid tokenizer/input
    contract, so -- like the reranker -- the neural path stays disabled
    until verified against reference vectors. No stored vector is migrated
    or deleted here; a reviewed rebuild/rollback plan is still required.
    """
    vec = _fallback_embed(text)
    if _np is not None:
        return _np.asarray(vec, dtype=_np.float32)
    return vec


def _cosine(a: Any, b: Any) -> float:
    if _np is not None:
        av = _np.asarray(a, dtype=_np.float32)
        bv = _np.asarray(b, dtype=_np.float32)
        denom = float(_np.linalg.norm(av) * _np.linalg.norm(bv)) or 1.0
        return float(_np.dot(av, bv) / denom)
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


# --------------------------------------------------------------------------
# rerank — TinyBERT cross-encoder
# --------------------------------------------------------------------------


def _lexical_score(query: str, doc: str) -> float:
    q = set(_TOKEN_RE.findall((query or "").lower()))
    d = _TOKEN_RE.findall((doc or "").lower())
    if not q or not d:
        return 0.0
    dset = set(d)
    overlap = len(q & dset)
    coverage = overlap / len(q)
    density = sum(1 for t in d if t in q) / len(d)
    return 0.8 * coverage + 0.2 * density


def rerank(query: str, docs: list[str]) -> list[tuple[str, float]]:
    """Rank lexically until the neural reranker's tokenization is verified.

    Scores are lexical overlap, not neural relevance or calibrated confidence.
    The previous ONNX path generated token IDs from Python's randomized hash;
    replacing that hash alone would not establish a valid model input contract.
    """
    scored = [(doc, _lexical_score(query, doc)) for doc in docs]
    scored.sort(key=lambda kv: kv[1], reverse=True)
    return scored


# --------------------------------------------------------------------------
# route — Arch-Router via llama_server, GBNF-constrained JSON
# --------------------------------------------------------------------------

_ROUTE_GBNF = r"""
root   ::= "{" ws "\"intent\"" ws ":" ws string "," ws "\"task_shape\"" ws ":" ws string "," ws "\"confidence\"" ws ":" ws number ws "}"
string ::= "\"" [^"\\]+ "\""
number ::= [0-9]+ ("." [0-9]+)?
ws     ::= [ \t\n]*
"""

_TASK_SHAPE_RULES: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"\b(debug|error|traceback|python|code|coding|bug|function|compile|stack trace|exception)\b",
            re.I,
        ),
        "coding",
    ),
    (
        re.compile(
            r"\b(calculate|math|equation|integral|derivative|probability|algebra|geometry|sum of|percent)\b",
            re.I,
        ),
        "math",
    ),
    (
        re.compile(
            r"\b(email|write|draft|essay|letter|poem|story|rewrite|summarize|summarise)\b", re.I
        ),
        "writing",
    ),
    (
        re.compile(r"\b(search|find|research|compare|latest|news|who|what is|when did)\b", re.I),
        "research",
    ),
    (re.compile(r"\b(csv|json|table|data|dataset|spreadsheet|chart|plot)\b", re.I), "data"),
    (re.compile(r"\b(hi|hello|hey|chat|talk|joke|how are you)\b", re.I), "chat"),
]

_INTENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "coder": ("code", "debug", "python", "bug", "error", "function", "compile", "exception"),
    "math": ("math", "calculate", "equation", "integral", "probability", "algebra"),
    "chat": ("chat", "talk", "hello", "hi", "joke", "conversation"),
    "writer": ("write", "essay", "draft", "email", "letter", "story", "poem"),
    "research": ("search", "research", "find", "compare", "news", "latest"),
    "data": ("data", "csv", "json", "table", "chart", "dataset"),
}


def _heuristic_route(user_input: str, candidates: list[str]) -> dict[str, Any]:
    text = (user_input or "").lower()
    task_shape = "general"
    for pat, shape in _TASK_SHAPE_RULES:
        if pat.search(text):
            task_shape = shape
            break
    best_intent = candidates[0] if candidates else "chat"
    best_hits = -1
    for cand in candidates:
        keys = _INTENT_KEYWORDS.get(cand.lower(), (cand.lower(),))
        hits = sum(1 for k in keys if k in text)
        # Map generic candidate names onto task shapes too (coder->coding ...)
        if cand.lower().startswith(task_shape[:4]) and task_shape != "general":
            hits += 2
        if hits > best_hits:
            best_hits, best_intent = hits, cand
    confidence = 0.55
    if best_hits > 0:
        confidence = min(0.95, 0.7 + 0.08 * best_hits)
    if task_shape != "general" and best_hits > 0:
        confidence = max(confidence, 0.8)
    return {"intent": best_intent, "task_shape": task_shape, "confidence": round(confidence, 2)}


def _get_llama() -> Any:
    global _llama
    if _llama is None:
        from .llama_server import LlamaServer

        gguf = MODELS_DIR / _ARCH_GGUF
        _llama = LlamaServer(model_path=str(gguf) if gguf.exists() else None, timeout=10.0)
    return _llama


def route(user_input: str, candidates: list[str], *, allow_model: bool = False) -> dict[str, Any]:
    """Routes `user_input` to {intent, task_shape, confidence}.

    Prefers Arch-Router on llama-server (GBNF grammar forces strict JSON) when
    `allow_model` is True and `config.GEAR0_ARCH_ROUTER_ENABLED` is set;
    falls back to a deterministic heuristic otherwise. Never raises.
    """
    # Arch-Router is gated behind config.GEAR0_ARCH_ROUTER_ENABLED and allow_model.
    # When either is false, we skip the GGUF path entirely and use the heuristic.
    use_arch_router = allow_model
    if use_arch_router:
        try:
            from . import config

            use_arch_router = config.GEAR0_ARCH_ROUTER_ENABLED
        except Exception:
            use_arch_router = False

    server = None
    if use_arch_router:
        try:
            server = _get_llama()
        except Exception:
            server = None

    if server is not None:
        try:
            if server.health():
                prompt = (
                    "Classify the user request. Candidates: "
                    + ", ".join(candidates or ["chat"])
                    + f"\nRequest: {user_input}\n"
                    "Reply with strict JSON: "
                    '{"intent": "<one candidate>", "task_shape": "<shape>", "confidence": <0..1>}'
                )
                resp = server.chat(
                    [{"role": "user", "content": prompt}],
                    grammar=_ROUTE_GBNF,
                    temperature=0.0,
                    max_tokens=80,
                )
                content = resp.get("choices", [{}])[0].get("message", {}).get("content", "")
                parsed = json.loads(content)
                intent = str(parsed["intent"])
                if candidates and intent not in candidates:
                    intent = candidates[0]
                conf = max(0.0, min(1.0, float(parsed["confidence"])))
                return {
                    "intent": intent,
                    "task_shape": str(parsed["task_shape"]),
                    "confidence": round(conf, 2),
                }
        except Exception:
            pass  # fall through to heuristic — Gear 0 must never hard-fail
    return _heuristic_route(user_input, candidates)


# --------------------------------------------------------------------------
# extract — GLiNER2 zero-shot NER / PII
# --------------------------------------------------------------------------

_DATE_RE = re.compile(
    r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}|"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2},? \d{4})\b"
)
_AMOUNT_RE = re.compile(
    r"(?:[$€£₹]\s?\d[\d,]*(?:\.\d{2})?|\b\d[\d,]*(?:\.\d{2})?\s?(?:USD|EUR|GBP|INR|dollars|rupees)\b)"
)
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
_PHONE_RE = re.compile(r"\b(?:\+?\d[\d\s-]{7,}\d)\b")
_PERSON_RE = re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b")
_NAME_LEAD_WORDS = frozenset(
    {"Call", "Email", "Send", "Meeting", "Pay", "Paid", "Book", "Ask", "Tell", "Dear"}
)
_LABEL_HINTS: dict[str, re.Pattern[str]] = {
    "person": _PERSON_RE,
    "people": _PERSON_RE,
    "date": _DATE_RE,
    "amount": _AMOUNT_RE,
    "money": _AMOUNT_RE,
}


def extract(text: str, labels: list[str]) -> dict[str, Any]:
    """Extraction -> {entities: [{text,label}], pii: [{text,kind}]}.

    Deterministic regex NER only. The GLiNER2 ONNX file is never
    invoked: its tokenizer/span-output contract is unverified (see
    docs/PHASE1_GEAR0_TOKENIZER_CONTRACT.md), so claiming zero-shot
    ONNX extraction would be false. PII (emails, phones, amounts) is
    always separated into `pii`.
    """
    entities: list[dict[str, str]] = []
    pii: list[dict[str, str]] = []
    raw = text or ""
    for m in _EMAIL_RE.finditer(raw):
        pii.append({"text": m.group(0), "kind": "email"})
    for m in _PHONE_RE.finditer(raw):
        candidate = m.group(0)
        if _DATE_RE.fullmatch(candidate):  # dates are not phone numbers
            continue
        pii.append({"text": candidate, "kind": "phone"})
    wanted = [str(lbl).lower() for lbl in (labels or ["person", "date", "amount"])]
    for lbl in wanted:
        pat = _LABEL_HINTS.get(lbl)
        if pat is None:
            continue
        for m in pat.finditer(raw):
            val = m.group(0)
            if lbl in {"person", "people"}:
                words = val.split()
                if len(words) == 3 and words[0] in _NAME_LEAD_WORDS:
                    val = " ".join(words[1:])
            if lbl in {"amount", "money"}:
                pii.append({"text": val, "kind": "amount"})
            else:
                entities.append({"text": val, "label": lbl})
    # De-duplicate, keep order
    seen: set[tuple[str, str]] = set()
    uniq_entities = []
    for e in entities:
        key = (e["text"], e["label"])
        if key not in seen:
            seen.add(key)
            uniq_entities.append(e)
    seen_pii: set[tuple[str, str]] = set()
    uniq_pii = []
    for e in pii:
        key = (e["text"], e["kind"])
        if key not in seen_pii:
            seen_pii.add(key)
            uniq_pii.append(e)
    return {"entities": uniq_entities, "pii": uniq_pii}


# --------------------------------------------------------------------------
# L1 semantic cache — same SQLite DB as Agent 1's L0 (l0_exact.db)
# --------------------------------------------------------------------------

_L1_RECENT_LIMIT = 500


def _l1_db_path(db_path: Path | None = None) -> Path:
    return db_path or l0_cache._default_l0_db()


# Versioned L1 vectors (PHASE1_GEAR0_VECTOR_REBUILD_PLAN.md option A):
# new writes/reads use only rows stamped with the current embedder id.
# The legacy unversioned l1_cache table is left untouched and never read
# here, so ONNX-era randomized-ID vectors cannot be compared against
# fallback query vectors. Rollback is a code revert; legacy data intact.
EMBEDDER_ID = "fallback-sha256-v1"


def _ensure_l1_table(conn: sqlite3.Connection) -> None:
    """Legacy (unversioned) table definition, kept for reference/compat."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS l1_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            input_hash TEXT NOT NULL,
            embedding BLOB NOT NULL,
            response_json TEXT NOT NULL,
            created_at REAL NOT NULL
        )
        """
    )


def _ensure_l1_v2_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS l1_cache_v2 (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            input_hash TEXT NOT NULL,
            embedding BLOB NOT NULL,
            response_json TEXT NOT NULL,
            created_at REAL NOT NULL,
            embedder_id TEXT NOT NULL,
            conversation_id TEXT NOT NULL DEFAULT '',
            backend TEXT NOT NULL DEFAULT ''
        )
        """
    )
    # Migration: add columns if they don't exist (for existing databases)
    try:
        conn.execute("ALTER TABLE l1_cache_v2 ADD COLUMN conversation_id TEXT NOT NULL DEFAULT ''")
    except sqlite3.OperationalError:
        pass  # column already exists
    try:
        conn.execute("ALTER TABLE l1_cache_v2 ADD COLUMN backend TEXT NOT NULL DEFAULT ''")
    except sqlite3.OperationalError:
        pass  # column already exists
    conn.commit()


# Skipped-row surfacing for L1 lookup (in-memory only; no persistence).
# Process-local diagnostics: visible only via l1_skip_counts() in THIS
# process. cache_lookup already persists hit/miss telemetry via
# telemetry.log_event; this adds no new persistent writes.
_SKIPPED_ROW_COUNTS: dict[str, int] = {"decode": 0, "shape": 0, "nonfinite": 0, "ambiguous": 0}
_SKIP_COUNTER_LOCK = threading.Lock()


def l1_skip_counts() -> dict[str, int]:
    """Snapshot of L1 rows skipped by decode/shape/finiteness checks.

    Process-local diagnostics only; nothing is persisted."""
    with _SKIP_COUNTER_LOCK:
        return dict(_SKIPPED_ROW_COUNTS)


def _finite_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


def _try_json_blob(raw: bytes) -> tuple[Any | None, str | None]:
    """Strict JSON interpretation: list of EMBED_DIM finite numbers."""
    try:
        cand = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None, "decode"
    if not isinstance(cand, list):
        return None, "shape"
    if len(cand) != EMBED_DIM:
        return None, "shape"
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in cand):
        return None, "shape"
    if not all(_finite_number(v) for v in cand):
        return None, "nonfinite"
    return cand, None


def _try_float_blob(raw: bytes) -> tuple[Any | None, str | None]:
    """Strict float32 interpretation: exactly EMBED_DIM*4 bytes, all finite.

    Writers use numpy native-order tobytes (little-endian on every
    supported arch: x86_64/aarch64); a big-endian-written row would
    mis-decode — no such writer exists in-tree."""
    if len(raw) != EMBED_DIM * 4:
        return None, "shape"
    if _np is not None:
        cand = _np.frombuffer(raw, dtype=_np.float32)
        if not bool(_np.isfinite(cand).all()):
            return None, "nonfinite"
        return cand, None
    cand = struct.unpack(f"<{EMBED_DIM}f", raw)
    if not all(math.isfinite(v) for v in cand):
        return None, "nonfinite"
    return cand, None


def _decode_l1_blob(blob: Any) -> tuple[Any | None, str | None]:
    """Decode one stored L1 embedding blob under a conservative policy.

    Rows are UNTAGGED, so format detection is a policy, not proof:

    - A whitespace-stripped `[` prefix means JSON-only: the row is
      selected as JSON on successful strict validation, or SKIPPED
      on any JSON failure — it is never reinterpreted as float32,
      even when its bytes also unpack as finite floats. (A corrupt
      JSON row must not become a wrong-vector hit.)
    - A JSON-valid row of exactly EMBED_DIM*4 bytes whose bytes ALSO
      decode as finite float32 is AMBIGUOUS and skipped: format
      cannot be proven for untagged rows, and a safe miss beats a
      response selected by a possibly-wrong vector.
    - Otherwise, exactly EMBED_DIM*4 bytes decode as little-endian
      float32; anything else is skipped.
    - Non-bytes values (SQLite flexible typing) are skipped.

    Accepted cost: a legitimate float row beginning with `[` (or
    whitespace+`[`) is lost as a cache miss, as is any dual-valid
    row. This reduces ambiguity but cannot prove the origin of
    every untagged row."""
    if not isinstance(blob, (bytes, bytearray)):
        return None, "decode"
    raw = bytes(blob)
    if raw.lstrip(b" \t\r\n").startswith(b"["):
        cand, reason = _try_json_blob(raw)
        if cand is None:
            return None, reason
        if len(raw) == EMBED_DIM * 4:
            float_cand, _ = _try_float_blob(raw)
            if float_cand is not None:
                return None, "ambiguous"
        return cand, None
    return _try_float_blob(raw)


def cache_store(
    text: str,
    response: str,
    *,
    db_path: Path | None = None,
    conversation_id: str = "",
    backend: str = "",
) -> None:
    """Stores a response in the versioned L1 cache (same DB file as L0).

    Entries are scoped by `conversation_id` and `backend` to prevent cross-
    conversation leakage and backend mismatches. The L1 cache is gated by
    `config.L1_RESPONSE_CACHE_ENABLED` (default off).
    """
    try:
        from . import config

        if not config.L1_RESPONSE_CACHE_ENABLED:
            return
    except Exception:
        return

    target = _l1_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    vec = embed(text)
    blob = vec.astype("float32").tobytes() if _np is not None else json.dumps(list(vec)).encode()
    conn = init_production_db(target)
    try:
        _ensure_l1_v2_table(conn)
        conn.execute(
            "INSERT INTO l1_cache_v2 (input_hash, embedding, response_json, created_at, embedder_id, conversation_id, backend)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                hashlib.sha256((text or "").strip().lower().encode("utf-8")).hexdigest(),
                blob,
                json.dumps({"content": response}),
                time.time(),
                EMBEDDER_ID,
                conversation_id or "",
                backend or "",
            ),
        )
        conn.commit()
    finally:
        conn.close()


def _env_float(key: str, default: float, lo: float, hi: float) -> float:
    try:
        return min(hi, max(lo, float(os.environ.get(key, "") or default)))
    except (TypeError, ValueError):
        return default


def _env_int(key: str, default: int, lo: int, hi: int) -> int:
    try:
        return min(hi, max(lo, int(os.environ.get(key, "") or default)))
    except (TypeError, ValueError):
        return default


def cache_lookup(
    text: str,
    threshold: float | None = None,
    *,
    db_path: Path | None = None,
    conversation_id: str = "",
    backend: str = "",
) -> Optional[l0_cache.Response]:
    """Semantic L1 lookup: returns the cached Response when cosine >= threshold.

    Default threshold is user-tunable via CELINA_L1_THRESHOLD (0.50-0.99,
    default 0.92) and the scan window via CELINA_L1_RECENT_LIMIT
    (50-5000, default 500) — set with `python -m celina_pkg.control`,
    no code edit required. An explicit `threshold` argument always wins.
    Only rows stamped with the current `EMBEDDER_ID` are considered;
    legacy unversioned rows are ignored (cache miss), never compared.

    The L1 cache is gated by `config.L1_RESPONSE_CACHE_ENABLED` (default off)
    and scoped by `conversation_id` and `backend` to prevent cross-conversation
    leakage and backend mismatches.
    """
    try:
        from . import config

        if not config.L1_RESPONSE_CACHE_ENABLED:
            telemetry.log_event("L1_miss", {"reason": "disabled"})
            return None
    except Exception:
        telemetry.log_event("L1_miss", {"reason": "config_error"})
        return None

    target = _l1_db_path(db_path)
    if not target.exists():
        telemetry.log_event("L1_miss", {"reason": "no_db"})
        return None
    query_vec = embed(text)
    conn = init_production_db(target)
    try:
        _ensure_l1_v2_table(conn)
        conn.commit()
        rows = conn.execute(
            "SELECT embedding, response_json FROM l1_cache_v2"
            " WHERE embedder_id = ? AND conversation_id = ? AND backend = ?"
            " ORDER BY created_at DESC LIMIT ?",
            (
                EMBEDDER_ID,
                conversation_id or "",
                backend or "",
                _env_int("CELINA_L1_RECENT_LIMIT", _L1_RECENT_LIMIT, 50, 5000),
            ),
        ).fetchall()
    finally:
        conn.close()
    if threshold is None:
        threshold = _env_float("CELINA_L1_THRESHOLD", 0.92, 0.50, 0.99)
    best: tuple[float, str] | None = None
    for blob, response_json in rows:
        cand, skip_reason = _decode_l1_blob(blob)
        if cand is None:
            with _SKIP_COUNTER_LOCK:
                _SKIPPED_ROW_COUNTS[skip_reason] += 1
            continue
        sim = _cosine(query_vec, cand)
        if best is None or sim > best[0]:
            best = (sim, response_json)
    if best is not None and best[0] >= threshold:
        telemetry.log_event("L1_hit", {"similarity": round(best[0], 4)})
        try:
            payload = json.loads(best[1])
            content = str(payload.get("content", ""))
        except Exception:
            content = str(best[1])
        return l0_cache.Response(content=content, source="L1:semantic", latency_ms=0.0)
    telemetry.log_event("L1_miss", {"best_similarity": round(best[0], 4) if best else 0.0})
    return None
