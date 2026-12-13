"""Model verification with TEST-ONLY trust material.

The key generated here lives only in a pytest tmp_path and is never a release
trust root. It proves the positive path and the fail-closed branches without
touching production signing or held pins.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from celina_pkg import model_integrity as mi

OPENSSL = "/usr/bin/openssl"


def _openssl(*args: str) -> bytes:
    return subprocess.run([OPENSSL, *args], capture_output=True, check=True).stdout


@pytest.fixture
def signed_fixture(tmp_path: Path, monkeypatch):
    if not Path(OPENSSL).exists():
        pytest.skip("openssl unavailable")
    priv = tmp_path / "test-ed25519.pem"
    pub = tmp_path / "test-ed25519.pub"
    _openssl("genpkey", "-algorithm", "ed25519", "-out", str(priv))
    _openssl("pkey", "-in", str(priv), "-pubout", "-out", str(pub))

    model = tmp_path / "model.gguf"
    model.write_bytes(b"test-only model bytes")
    digest = hashlib.sha256(model.read_bytes()).hexdigest()
    manifest = tmp_path / "model-digests.json"
    manifest.write_text(json.dumps({"fixture-model": digest}))
    signature = tmp_path / "model-digests.sig"
    _openssl(
        "pkeyutl",
        "-sign",
        "-rawin",
        "-inkey",
        str(priv),
        "-in",
        str(manifest),
        "-out",
        str(signature),
    )

    monkeypatch.setattr(mi, "PINNED_MODEL_PUBLIC_KEY", pub.read_bytes())
    monkeypatch.setattr(mi, "MODEL_MANIFEST", manifest)
    monkeypatch.setattr(mi, "MODEL_SIGNATURE", signature)
    return model


def test_test_only_key_verifies_positive_path(signed_fixture) -> None:
    assert mi.verify_model_hash_strict(signed_fixture, lock_id="fixture-model") is True


def test_test_only_key_rejects_tampered_model(signed_fixture) -> None:
    signed_fixture.write_bytes(b"tampered")
    with pytest.raises(mi.ModelIntegrityError, match="digest mismatch"):
        mi.verify_model_hash_strict(signed_fixture, lock_id="fixture-model")


def test_test_only_key_rejects_truncated_model(signed_fixture) -> None:
    """An interrupted download (truncated file) must fail on the digest."""
    signed_fixture.write_bytes(signed_fixture.read_bytes()[:5])
    with pytest.raises(mi.ModelIntegrityError, match="digest mismatch"):
        mi.verify_model_hash_strict(signed_fixture, lock_id="fixture-model")


def test_interrupted_download_recovers_after_completion(signed_fixture) -> None:
    """After the download completes, the same path verifies again."""
    full = signed_fixture.read_bytes()
    signed_fixture.write_bytes(full[:5])
    with pytest.raises(mi.ModelIntegrityError, match="digest mismatch"):
        mi.verify_model_hash_strict(signed_fixture, lock_id="fixture-model")
    signed_fixture.write_bytes(full)
    assert mi.verify_model_hash_strict(signed_fixture, lock_id="fixture-model") is True


def test_test_only_key_rejects_corrupt_signature(signed_fixture) -> None:
    data = bytearray(mi.MODEL_SIGNATURE.read_bytes())
    data[0] ^= 0xFF
    mi.MODEL_SIGNATURE.write_bytes(bytes(data))
    with pytest.raises(mi.ModelIntegrityError, match="invalid manifest signature"):
        mi.verify_model_hash_strict(signed_fixture, lock_id="fixture-model")


def test_test_only_key_rejects_wrong_key(signed_fixture, tmp_path, monkeypatch) -> None:
    other_priv = tmp_path / "other-ed25519.pem"
    other_pub = tmp_path / "other-ed25519.pub"
    _openssl("genpkey", "-algorithm", "ed25519", "-out", str(other_priv))
    _openssl("pkey", "-in", str(other_priv), "-pubout", "-out", str(other_pub))
    monkeypatch.setattr(mi, "PINNED_MODEL_PUBLIC_KEY", other_pub.read_bytes())
    with pytest.raises(mi.ModelIntegrityError, match="invalid manifest signature"):
        mi.verify_model_hash_strict(signed_fixture, lock_id="fixture-model")


def test_test_only_key_rejects_tampered_manifest(signed_fixture) -> None:
    manifest = mi.MODEL_MANIFEST
    manifest.write_text(json.dumps({"fixture-model": "0" * 64}))
    with pytest.raises(mi.ModelIntegrityError, match="invalid manifest signature"):
        mi.verify_model_hash_strict(signed_fixture, lock_id="fixture-model")


def test_test_only_key_rejects_unknown_lock_id(signed_fixture) -> None:
    with pytest.raises(mi.ModelIntegrityError, match="absent from signed manifest"):
        mi.verify_model_hash_strict(signed_fixture, lock_id="other")


def test_test_only_key_rejects_conflicting_expected_digest(signed_fixture) -> None:
    with pytest.raises(mi.ModelIntegrityError, match="conflicts"):
        mi.verify_model_hash_strict(
            signed_fixture, lock_id="fixture-model", expected_sha256="1" * 64
        )


def test_test_material_does_not_become_a_production_trust_root() -> None:
    # The real module default must stay None after the fixture is torn down.
    assert mi.PINNED_MODEL_PUBLIC_KEY is None
