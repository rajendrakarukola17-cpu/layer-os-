"""Agent 2 / Gear 0: L1 semantic cache (same SQLite DB as Agent 1's L0)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "features" / "celina"))

from celina_pkg import config, gear0, l0_cache  # noqa: E402


@pytest.fixture(autouse=True)
def _enable_l1(monkeypatch):
    """L1 is opt-in; these tests exercise the enabled path."""
    monkeypatch.setattr(config, "L1_RESPONSE_CACHE_ENABLED", True)


def test_l1_cache_uses_same_db_as_l0(tmp_path):
    assert gear0._l1_db_path(tmp_path / "x.db") == tmp_path / "x.db"
    # Default path equality: L1 lives in the very file L0 writes to.
    assert gear0._l1_db_path() == l0_cache._default_l0_db()


def test_paraphrase_hits_l1_within_threshold(tmp_path):
    db = tmp_path / "l0_exact.db"
    gear0.cache_store("how do I reset my password", "Use Settings > Security > Reset.", db_path=db)
    hit = gear0.cache_lookup("how can I reset my password", db_path=db)
    assert hit is not None
    assert hit.content == "Use Settings > Security > Reset."
    assert hit.source == "L1:semantic"


def test_unrelated_misses_l1(tmp_path):
    db = tmp_path / "l0_exact.db"
    gear0.cache_store("how do I reset my password", "Use Settings > Security > Reset.", db_path=db)
    miss = gear0.cache_lookup("what is the capital of France", db_path=db)
    assert miss is None


def test_l1_is_off_by_default(tmp_path, monkeypatch):
    """The semantic response cache is opt-in; disabled means no write, no hit."""
    monkeypatch.setattr(config, "L1_RESPONSE_CACHE_ENABLED", False)
    db = tmp_path / "l0_exact.db"
    gear0.cache_store("how do I reset my password", "secret answer", db_path=db)
    assert gear0.cache_lookup("how do I reset my password", db_path=db) is None
    assert not db.exists(), "a disabled cache must not even create its database"


def test_l1_is_scoped_by_conversation_and_backend(tmp_path):
    """A row from another conversation or backend is a miss, never a hit."""
    db = tmp_path / "l0_exact.db"
    gear0.cache_store(
        "how do I reset my password",
        "Use Settings.",
        db_path=db,
        conversation_id="c1",
        backend="gear0",
    )
    assert (
        gear0.cache_lookup(
            "how do I reset my password", db_path=db, conversation_id="c2", backend="gear0"
        )
        is None
    )
    assert (
        gear0.cache_lookup(
            "how do I reset my password", db_path=db, conversation_id="c1", backend="other"
        )
        is None
    )
    hit = gear0.cache_lookup(
        "how do I reset my password", db_path=db, conversation_id="c1", backend="gear0"
    )
    assert hit is not None and hit.content == "Use Settings."
