"""HMAC snapshot-key custody guards (Phase 1).

Pins the implemented custody surface of backup_validation: safe key
generation (CSPRNG, create-exclusive, no overwrite, size bounds),
key fingerprints recorded as `key_id` in single + set manifests,
wrong-key verification failure, and backward compatibility (a legacy
manifest without `key_id` still verifies). Custody *procedures*
(rotation/revocation/loss, storage separation) are documented in
PHASE1_KEY_CUSTODY.md; this suite pins every machine-enforced part.
"""
import os
import sqlite3
import stat
from contextlib import closing
from pathlib import Path

import pytest

from celina_pkg import backup_validation as bv
from celina_pkg.sqlite_utils import init_production_db


def _make_snapshot(tmp_path, name="snap.db"):
    src = tmp_path / "src.db"
    with closing(init_production_db(src)) as conn:
        conn.execute("CREATE TABLE probe (x INTEGER)")
        conn.execute("INSERT INTO probe VALUES (1)")
        conn.commit()
    dest = tmp_path / name
    bv.snapshot_database(src, dest)
    return dest


def test_generate_key_file_round_trip_and_fingerprint(tmp_path):
    key_path = tmp_path / "keys" / "signing.key"
    bv.generate_key_file(key_path)
    key = bv._load_key(key_path)
    assert len(key) == 32
    fp = bv.key_fingerprint(key)
    assert fp == bv.key_fingerprint(key) and len(fp) == 64
    other = bv.generate_key_file(tmp_path / "other.key", size=48)
    assert len(bv._load_key(other)) == 48
    assert bv.key_fingerprint(bv._load_key(other)) != fp


def test_generate_key_file_refuses_overwrite_and_bad_size(tmp_path):
    key_path = bv.generate_key_file(tmp_path / "k.key")
    before = key_path.read_bytes()
    with pytest.raises(bv.BackupValidationError, match="refusing to overwrite"):
        bv.generate_key_file(key_path)
    assert key_path.read_bytes() == before
    for bad in (15, 1025, 0, -1, True, "32"):
        with pytest.raises(bv.BackupValidationError):
            bv.generate_key_file(tmp_path / f"bad{len(str(bad))}.key", size=bad)  # type: ignore[arg-type]


@pytest.mark.skipif(os.name != "posix", reason="POSIX mode bits")
def test_generated_key_is_owner_only(tmp_path):
    key_path = bv.generate_key_file(tmp_path / "k.key")
    assert stat.S_IMODE(key_path.stat().st_mode) & 0o077 == 0


def test_manifests_carry_key_id_and_verify(tmp_path):
    key_path = bv.generate_key_file(tmp_path / "k.key")
    snap = _make_snapshot(tmp_path)
    manifest = bv.build_signed_manifest(snap, key_path, store_name="probe-store")
    expected_id = bv.key_fingerprint(bv._load_key(key_path))[:16]
    assert manifest["key_id"] == expected_id
    assert bv.verify_signed_manifest(manifest, key_path)["ok"] is True

    set_manifest = bv.build_snapshot_set({"probe-store": snap}, key_path, set_name="s1")
    assert set_manifest["key_id"] == expected_id
    assert set_manifest["members"]["probe-store"]["key_id"] == expected_id
    assert bv.verify_snapshot_set(set_manifest, key_path)["ok"] is True


def test_wrong_key_fails_verification(tmp_path):
    key_path = bv.generate_key_file(tmp_path / "k.key")
    wrong = bv.generate_key_file(tmp_path / "wrong.key")
    snap = _make_snapshot(tmp_path)
    manifest = bv.build_signed_manifest(snap, key_path, store_name="probe-store")
    result = bv.verify_signed_manifest(manifest, wrong)
    assert result["signature_valid"] is False and result["ok"] is False


def test_legacy_manifest_without_key_id_still_verifies(tmp_path):
    """Pre-key_id manifests (body has no key_id) must keep verifying."""
    key_path = bv.generate_key_file(tmp_path / "k.key")
    snap = _make_snapshot(tmp_path)
    manifest = bv.build_signed_manifest(snap, key_path, store_name="probe-store")
    legacy = dict(manifest)
    legacy.pop("key_id")
    key = bv._load_key(key_path)
    body = {k: v for k, v in legacy.items() if k != "signature"}
    legacy["signature"] = bv._signature(key, body)
    assert bv.verify_signed_manifest(legacy, key_path)["ok"] is True


def test_key_bytes_never_in_manifest(tmp_path):
    key_path = bv.generate_key_file(tmp_path / "k.key")
    snap = _make_snapshot(tmp_path)
    manifest = bv.build_signed_manifest(snap, key_path, store_name="probe-store")
    assert bv._load_key(key_path).hex() not in str(manifest)
    assert manifest["key_id"] != bv._load_key(key_path).hex()
