"""Regression coverage for cache maintenance memory and ranking order."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "features" / "celina"))

from celina_pkg.cache import SmartCache  # noqa: E402
from celina_pkg import cache as cache_module  # noqa: E402


def test_byte_limit_eviction_keeps_newest_without_fetching_all_rows(tmp_path: Path) -> None:
    cache = SmartCache(tmp_path / "cache.sqlite3")
    try:
        cache._max_entries = 100
        cache._max_size_bytes = 1_000
        now = 1_900_000_000.0
        with cache._conn:
            for i in range(5):
                cache._conn.execute(
                    """INSERT INTO cache_entries
                       (cache_key, namespace, value, meta, size_bytes, created_at,
                        last_hit_at, expires_at, hit_count, prompt_vec, lang_prefix)
                       VALUES (?, 'test', 'v', '', 300, ?, ?, ?, 0, NULL, '')""",
                    (f"key-{i}", now, now + i, now + 10_000),
                )

        result = cache.offload_and_prune(force_vacuum=False)

        remaining = cache._conn.execute(
            "SELECT cache_key FROM cache_entries ORDER BY last_hit_at"
        ).fetchall()
        assert result["lru_evicted"] == 3
        assert [row["cache_key"] for row in remaining] == ["key-3", "key-4"]
        assert cache._conn.execute(
            "SELECT SUM(size_bytes) FROM cache_entries"
        ).fetchone()[0] == 600
    finally:
        cache.close()


def test_semantic_cache_returns_winner_after_narrow_candidate_fetch(
    tmp_path: Path, monkeypatch
) -> None:
    cache = SmartCache(tmp_path / "semantic.sqlite3")
    monkeypatch.setattr(cache_module.config, "CACHE_ENABLED", True)
    monkeypatch.setattr(cache_module.config, "SEMANTIC_CACHE_ENABLED", True)
    monkeypatch.setattr(cache_module.config, "SEMANTIC_CACHE_THRESHOLD", 0.9)
    monkeypatch.setattr(cache, "_embed_prompt_cached", lambda _prompt: [1.0, 0.0])
    monkeypatch.setattr(cache_module, "is_cacheable_prompt", lambda _prompt: True)
    try:
        cache._conn.execute(
            """INSERT INTO cache_entries
               (cache_key, namespace, value, meta, size_bytes, created_at,
                last_hit_at, expires_at, hit_count, prompt_vec, lang_prefix)
               VALUES (?, 'llm_fast', 'cached answer', 'fixture', 13, 1, 1,
                       4102444800, 0, ?, '')""",
            (cache_module._hash_key("llm_fast", "source prompt"),
             cache_module.embeddings.pack_vector([1.0, 0.0], 2)),
        )
        cache._conn.commit()

        result = cache.get("llm_fast", "different query prompt")

        assert result is not None
        assert result[0] == "cached answer"
        assert "semantic sim=1.00" in result[1]
    finally:
        cache.close()
