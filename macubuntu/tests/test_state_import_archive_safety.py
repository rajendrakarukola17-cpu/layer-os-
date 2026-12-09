"""Untrusted archive inspection with small disposable fixtures only."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import tarfile

import pytest

from celina_pkg import state_ops


def write_archive(path: Path, entries: list[tuple[str, bytes]]) -> None:
    with tarfile.open(path, "w:gz") as archive:
        for name, data in entries:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))


def manifest_for(names: list[str], payload: bytes = b"hello") -> bytes:
    items = [{"arcname": name, "sha256": hashlib.sha256(payload).hexdigest()} for name in names]
    encoded = json.dumps(items, sort_keys=True, separators=(",", ":")).encode()
    return json.dumps(
        {"files": items, "manifest_sha256": hashlib.sha256(encoded).hexdigest()}
    ).encode()


def inspect(archive: Path, tmp_path: Path):
    return state_ops.import_state(
        archive, dry_run=True, base_dir=tmp_path / "dest", config_dir=tmp_path / "config"
    )


@pytest.mark.parametrize("second", ["data/a.db", "data/./a.db", "data//a.db"])
def test_duplicate_or_aliased_tar_members_are_rejected(tmp_path, second):
    archive = tmp_path / "duplicate.tgz"
    write_archive(
        archive,
        [
            ("MANIFEST.json", manifest_for(["data/a.db"])),
            ("data/a.db", b"hello"),
            (second, b"hello"),
        ],
    )
    with pytest.raises(ValueError, match="[Dd]uplicate"):
        inspect(archive, tmp_path)
    assert not (tmp_path / "dest").exists()
    assert not (tmp_path / "config").exists()


def test_duplicate_manifest_entries_are_rejected(tmp_path):
    archive = tmp_path / "duplicate-manifest.tgz"
    write_archive(
        archive,
        [
            ("MANIFEST.json", manifest_for(["data/a.db", "data/a.db"])),
            ("data/a.db", b"hello"),
        ],
    )
    with pytest.raises(ValueError, match="[Dd]uplicate"):
        inspect(archive, tmp_path)
    assert not (tmp_path / "dest").exists()


def test_per_member_limit_rejects_before_extracting_large_member(tmp_path, monkeypatch):
    archive = tmp_path / "large.tgz"
    write_archive(archive, [("data/a.db", b"0123456789")])
    monkeypatch.setattr(state_ops, "_IMPORT_MAX_FILE_BYTES", 9, raising=False)
    monkeypatch.setattr(state_ops.tempfile, "tempdir", str(tmp_path))

    def no_extract(_self, _member):
        raise AssertionError("oversized member must not be extracted")

    monkeypatch.setattr(tarfile.TarFile, "extractfile", no_extract)
    with pytest.raises(ValueError, match="limit"):
        inspect(archive, tmp_path)
    assert not (tmp_path / "dest").exists()
    assert not list(tmp_path.glob("celina-import-*"))


def test_total_limit_rejects_before_extracting_too_much(tmp_path, monkeypatch):
    archive = tmp_path / "total.tgz"
    write_archive(archive, [("data/a", b"123456"), ("data/b", b"123456")])
    monkeypatch.setattr(state_ops, "_IMPORT_MAX_TOTAL_BYTES", 10, raising=False)
    with pytest.raises(ValueError, match="limit"):
        inspect(archive, tmp_path)


def test_member_count_limit_rejects_many_entries(tmp_path, monkeypatch):
    archive = tmp_path / "count.tgz"
    write_archive(archive, [("data/a", b""), ("data/b", b""), ("data/c", b"")])
    monkeypatch.setattr(state_ops, "_IMPORT_MAX_MEMBERS", 2, raising=False)
    with pytest.raises(ValueError, match="limit"):
        inspect(archive, tmp_path)


def test_manifest_limit_is_separate_from_payload_limit(tmp_path, monkeypatch):
    archive = tmp_path / "manifest.tgz"
    write_archive(archive, [("MANIFEST.json", b"x" * 10)])
    monkeypatch.setattr(state_ops, "_IMPORT_MAX_MANIFEST_BYTES", 9, raising=False)
    with pytest.raises(ValueError, match="limit"):
        inspect(archive, tmp_path)


def test_sidecar_is_bounded_and_empty_sidecar_is_rejected(tmp_path, monkeypatch):
    archive = tmp_path / "archive.tgz"
    write_archive(archive, [("MANIFEST.json", manifest_for([]))])
    sidecar = Path(f"{archive}.sha256")
    monkeypatch.setattr(state_ops, "_IMPORT_MAX_SIDECAR_BYTES", 4)
    sidecar.write_text("x" * 5)
    with pytest.raises(ValueError, match="limit"):
        inspect(archive, tmp_path)
    sidecar.write_text("")
    with pytest.raises(ValueError, match="empty"):
        inspect(archive, tmp_path)
    assert not (tmp_path / "dest").exists()


def test_valid_archive_is_inspected_incrementally(tmp_path, monkeypatch):
    archive = tmp_path / "valid.tgz"
    write_archive(
        archive,
        [
            ("MANIFEST.json", manifest_for(["data/a.db"])),
            ("data/a.db", b"hello"),
        ],
    )

    def no_getmembers(_self):
        raise AssertionError("unbounded member enumeration is not allowed")

    monkeypatch.setattr(tarfile.TarFile, "getmembers", no_getmembers)
    report = inspect(archive, tmp_path)
    assert report["verified"] is True
    assert report["file_count"] == 1
    assert not (tmp_path / "dest").exists()
