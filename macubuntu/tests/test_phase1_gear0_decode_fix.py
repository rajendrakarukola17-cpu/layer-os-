"""A2 fixture tests (disposable copies only): JSON-shaped rows are JSON-only.

A JSON-looking row that fails JSON validation (invalid syntax,
non-finite values, wrong dimensions) at exactly 1536 bytes must be
SKIPPED — never reinterpreted as float32 — even when its bytes unpack
as finite floats. Legitimate float rows beginning with '[' are the
accepted loss (safe miss). All DBs are tmp fixtures.
"""
import json
import math
import struct
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from celina_pkg import config, gear0

TEXT = "cross encoding probe text here"


@pytest.fixture(autouse=True)
def _enable_l1(monkeypatch):
    """L1 is opt-in; these tests exercise the enabled path."""
    monkeypatch.setattr(config, "L1_RESPONSE_CACHE_ENABLED", True)


@pytest.fixture(autouse=True)
def _reset_skip_counts():
    with gear0._SKIP_COUNTER_LOCK:
        gear0._SKIPPED_ROW_COUNTS.clear()
        gear0._SKIPPED_ROW_COUNTS.update({"decode": 0, "shape": 0, "nonfinite": 0, "ambiguous": 0})
    yield
    with gear0._SKIP_COUNTER_LOCK:
        gear0._SKIPPED_ROW_COUNTS.clear()
        gear0._SKIPPED_ROW_COUNTS.update({"decode": 0, "shape": 0, "nonfinite": 0, "ambiguous": 0})


def _raw_insert(db: Path, blob, response: str = "RAW"):
    conn = gear0.init_production_db(db)
    try:
        gear0._ensure_l1_v2_table(conn)
        conn.execute(
            "INSERT INTO l1_cache_v2 (input_hash, embedding, response_json, created_at, embedder_id)"
            " VALUES ('raw', ?, ?, 1.0, ?)",
            (blob, json.dumps({"content": response}), gear0.EMBEDDER_ID),
        )
        conn.commit()
    finally:
        conn.close()


def _json_exact(total: int, items: list[str]) -> bytes:
    """Join string items as a compact JSON array padded to exactly total bytes."""
    for zeros in range(0, 4000):
        last = "0." + "0" * zeros + "1"
        blob = ("[" + ",".join(items + [last]) + "]").encode()
        if len(blob) == total:
            return blob
    raise AssertionError("could not construct exact-length JSON")


def _assert_float_finite(blob: bytes):
    vals = struct.unpack(f"<{gear0.EMBED_DIM}f", blob)
    assert all(math.isfinite(v) for v in vals), "precondition: floats must be finite"


def test_json1536_invalid_syntax_skipped_not_float(tmp_path):
    db = tmp_path / "l1.db"
    gear0.cache_store(TEXT, "VALID-RESPONSE", db_path=db)
    blob = bytearray(_json_exact(1536, ["0"] * (gear0.EMBED_DIM - 1)))
    _assert_float_finite(bytes(blob))
    blob[10] = ord("x")  # corrupt the JSON syntax, keep length + finite floats
    _raw_insert(db, bytes(blob), response="CORRUPT-JSON")
    hit = gear0.cache_lookup(TEXT, threshold=0.99, db_path=db)
    assert hit is not None and hit.content == "VALID-RESPONSE"
    assert gear0.l1_skip_counts()["decode"] == 1


def test_json1536_nonfinite_skipped_not_float(tmp_path):
    db = tmp_path / "l1.db"
    gear0.cache_store(TEXT, "VALID-RESPONSE", db_path=db)
    items = ["Infinity"] + ["0"] * (gear0.EMBED_DIM - 2)
    blob = _json_exact(1536, items)
    _assert_float_finite(blob)
    _raw_insert(db, blob, response="NONFINITE-JSON")
    hit = gear0.cache_lookup(TEXT, threshold=0.99, db_path=db)
    assert hit is not None and hit.content == "VALID-RESPONSE"
    assert gear0.l1_skip_counts()["nonfinite"] == 1


def test_json1536_wrong_dim_skipped_not_float(tmp_path):
    db = tmp_path / "l1.db"
    gear0.cache_store(TEXT, "VALID-RESPONSE", db_path=db)
    blob = _json_exact(1536, ["0"] * (gear0.EMBED_DIM - 2))  # only 383 numbers
    _assert_float_finite(blob)
    _raw_insert(db, blob, response="WRONG-DIM")
    hit = gear0.cache_lookup(TEXT, threshold=0.99, db_path=db)
    assert hit is not None and hit.content == "VALID-RESPONSE"
    assert gear0.l1_skip_counts()["shape"] == 1


def test_dual_valid_blob_skipped_as_ambiguous(tmp_path):
    """Valid JSON at exactly 1536 bytes that also finite-float-decodes:
    ambiguous untagged row -> SKIPPED, never selected either way."""
    blob = _json_exact(1536, ["0"] * (gear0.EMBED_DIM - 1))
    _assert_float_finite(blob)
    cand, reason = gear0._decode_l1_blob(blob)
    assert cand is None and reason == "ambiguous"
    db = tmp_path / "l1.db"
    _raw_insert(db, blob, response="DUAL")
    assert gear0.cache_lookup("anything", threshold=-1.0, db_path=db) is None
    assert gear0.l1_skip_counts()["ambiguous"] == 1


def test_bracket_starting_float_row_is_safe_miss(tmp_path, monkeypatch):
    """Accepted loss: legit float row whose first byte is '[' is skipped."""
    db = tmp_path / "l1.db"
    gear0.cache_store(TEXT, "VALID-RESPONSE", db_path=db)
    vec = list(gear0.embed(TEXT))
    blob = bytearray(struct.pack(f"<{gear0.EMBED_DIM}f", *vec))
    blob[0] = 0x5B
    _raw_insert(db, bytes(blob), response="BRACKET-FLOAT")
    hit = gear0.cache_lookup(TEXT, threshold=0.99, db_path=db)
    assert hit is not None and hit.content == "VALID-RESPONSE"  # never BRACKET-FLOAT
    assert gear0.l1_skip_counts()["decode"] == 1


def test_float_row_found_without_numpy(tmp_path, monkeypatch):
    db = tmp_path / "l1.db"
    gear0.cache_store(TEXT, "FLOAT-RESPONSE", db_path=db)
    monkeypatch.setattr(gear0, "_np", None)
    hit = gear0.cache_lookup(TEXT, threshold=0.99, db_path=db)
    assert hit is not None and hit.content == "FLOAT-RESPONSE"
    assert all(v == 0 for v in gear0.l1_skip_counts().values())


def test_json_row_found_with_and_without_numpy(tmp_path, monkeypatch):
    db = tmp_path / "l1.db"
    monkeypatch.setattr(gear0, "_np", None)
    gear0.cache_store(TEXT, "JSON-RESPONSE", db_path=db)
    import numpy as np
    monkeypatch.setattr(gear0, "_np", np)
    hit = gear0.cache_lookup(TEXT, threshold=0.99, db_path=db)
    assert hit is not None and hit.content == "JSON-RESPONSE"


def test_sqlite_type_junk_never_crashes_lookup(tmp_path):
    db = tmp_path / "l1.db"
    gear0.cache_store(TEXT, "VALID-RESPONSE", db_path=db)
    conn = gear0.init_production_db(db)
    try:
        for junk in ("text-not-blob", 42, 1.5, b""):
            conn.execute(
                "INSERT INTO l1_cache_v2 (input_hash, embedding, response_json, created_at, embedder_id)"
                " VALUES ('junk', ?, '{}', 1.0, ?)",
                (junk, gear0.EMBEDDER_ID),
            )
        conn.commit()
    finally:
        conn.close()
    hit = gear0.cache_lookup(TEXT, threshold=0.99, db_path=db)
    assert hit is not None and hit.content == "VALID-RESPONSE"
    counts = gear0.l1_skip_counts()
    assert counts["decode"] == 3, counts
    assert counts["shape"] == 1, counts


def test_extreme_json_numbers_counted_not_crashing(tmp_path):
    db = tmp_path / "l1.db"
    gear0.cache_store(TEXT, "VALID-RESPONSE", db_path=db)
    _raw_insert(db, json.dumps([float("inf")] * gear0.EMBED_DIM).encode())
    huge = ("[" + ",".join(["1" + "0" * 400] * gear0.EMBED_DIM) + "]").encode()
    _raw_insert(db, huge)
    hit = gear0.cache_lookup(TEXT, threshold=0.99, db_path=db)
    assert hit is not None and hit.content == "VALID-RESPONSE"
    assert gear0.l1_skip_counts()["nonfinite"] == 2


def test_skip_counters_exact_under_concurrent_lookups(tmp_path):
    db = tmp_path / "l1.db"
    gear0.cache_store(TEXT, "VALID-RESPONSE", db_path=db)
    _raw_insert(db, b"\x00\xff")
    def _lookups(_n):
        return gear0.cache_lookup(TEXT, threshold=0.99, db_path=db)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_lookups, range(200)))
    assert all(r is not None and r.content == "VALID-RESPONSE" for r in results)
    assert gear0.l1_skip_counts()["shape"] == 200
