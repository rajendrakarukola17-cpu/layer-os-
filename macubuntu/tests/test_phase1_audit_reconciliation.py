"""Phase-1 audit reconciliation (live-GitHub findings re-verified locally).

Each test pins one defect found by re-checking external review claims
against this checkout:
- test_artemis_bridge.py built a macubuntu/macubuntu path (cwd/order bug).
- gear0_storage._shared_conn bypassed sqlite_utils (duplicate busy_timeout
  PRAGMA, 3s timeout, no foreign_keys) despite the single-helper policy.
- gear0_storage.record_backend_switch swallowed every exception silently.
- celina_rust release profile panic="abort" defeats its catch_unwind FFI
  guards (an aborting panic cannot be caught).
- gear0_utils.gear0_md5 carried no non-security warning.
"""

from __future__ import annotations

import pytest

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_artemis_bridge_test_path_has_no_double_macubuntu():
    src = (ROOT / "tests" / "test_artemis_bridge.py").read_text(encoding="utf-8")
    assert 'parents[1] / "macubuntu"' not in src
    assert (ROOT / "features" / "celina").is_dir()


def test_gear0_storage_shared_conn_uses_production_helper(tmp_path, monkeypatch):
    from celina_pkg import gear0_storage

    monkeypatch.setattr(gear0_storage, "SHARED_DB", tmp_path / "shared.db")
    conn = gear0_storage._shared_conn()
    try:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        busy = conn.execute("PRAGMA busy_timeout").fetchone()[0]
        fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
    finally:
        conn.close()
    assert mode == "wal"
    assert busy == 30000  # sqlite_utils.DEFAULT_BUSY_TIMEOUT_SECONDS, single knob
    assert fk == 1


def test_record_backend_switch_failure_is_observable(monkeypatch):
    from celina_pkg import gear0_storage

    def boom():
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(gear0_storage, "_shared_conn", boom)
    with pytest.raises(RuntimeError, match="disk on fire"):
        gear0_storage.record_backend_switch("ollama", "edge0", True)


def test_celina_rust_release_profile_allows_catch_unwind():
    try:
        import tomllib
    except ModuleNotFoundError:  # pragma: no cover
        import tomli as tomllib

    cargo = tomllib.loads(
        (ROOT / "features" / "celina" / "celina_rust" / "Cargo.toml").read_text(encoding="utf-8")
    )
    panic = cargo.get("profile", {}).get("release", {}).get("panic")
    assert panic != "abort", "panic=abort makes catch_unwind dead code in release FFI"


def test_gear0_md5_docstring_warns_non_security():
    from celina_pkg import gear0_utils

    doc = (gear0_utils.gear0_md5.__doc__ or "").lower()
    assert "not" in doc and "secur" in doc
