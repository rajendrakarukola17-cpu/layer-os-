"""Tests for tools/uninstall_receipt_check.py (D-06 receipt classification)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path


MACUBUNTU = Path(__file__).resolve().parents[1]
_TOOL = MACUBUNTU / "tools" / "uninstall_receipt_check.py"
_spec = importlib.util.spec_from_file_location("uninstall_receipt_check", _TOOL)
rc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rc)  # type: ignore[union-attr]


def _manifest(root: Path, snap_id: str, rows: list[dict]) -> Path:
    snap = root / snap_id
    snap.mkdir(parents=True)
    (snap / "manifest.json").write_text(
        json.dumps({"id": snap_id, "files": rows}), encoding="utf-8"
    )
    return snap / "manifest.json"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_installer_created(tmp_path):
    target = tmp_path / "etc" / "new.conf"
    root = tmp_path / "snaps"
    _manifest(root, "20260101T000000Z-1", [{"path": str(target), "existed": False}])
    assert rc.classify(str(target), rc.load_manifests(root)) == "installer_created"


def test_installer_shipped_when_content_matches(tmp_path):
    target = tmp_path / "shipped.conf"
    target.write_text("installed content\n")
    root = tmp_path / "snaps"
    _manifest(
        root, "20260101T000000Z-1", [{"path": str(target), "existed": True, "sha256": _sha(target)}]
    )
    assert rc.classify(str(target), rc.load_manifests(root)) == "installer_shipped"


def test_user_modified_is_preserved(tmp_path):
    target = tmp_path / "edited.conf"
    target.write_text("user changed this\n")
    root = tmp_path / "snaps"
    _manifest(
        root, "20260101T000000Z-1", [{"path": str(target), "existed": True, "sha256": "0" * 64}]
    )
    assert rc.classify(str(target), rc.load_manifests(root)) == "user_modified"


def test_no_receipt(tmp_path):
    target = tmp_path / "unknown.conf"
    target.write_text("whatever\n")
    root = tmp_path / "snaps"
    _manifest(root, "20260101T000000Z-1", [{"path": "/some/other", "existed": False}])
    assert rc.classify(str(target), rc.load_manifests(root)) == "no_receipt"


def test_created_wins_over_later_snapshot(tmp_path):
    target = tmp_path / "was-created.conf"
    target.write_text("later changed\n")
    root = tmp_path / "snaps"
    _manifest(root, "20260101T000000Z-1", [{"path": str(target), "existed": False}])
    _manifest(
        root, "20260201T000000Z-2", [{"path": str(target), "existed": True, "sha256": "f" * 64}]
    )
    # existed:false in ANY receipt proves the installer created it.
    assert rc.classify(str(target), rc.load_manifests(root)) == "installer_created"


def test_unreadable_manifest_is_no_receipt(tmp_path):
    root = tmp_path / "snaps"
    snap = root / "20260101T000000Z-1"
    snap.mkdir(parents=True)
    (snap / "manifest.json").write_text("{not json", encoding="utf-8")
    assert rc.classify(str(tmp_path / "x"), rc.load_manifests(root)) == "no_receipt"


def test_report_only_writes_json(tmp_path, capsys):
    target = tmp_path / "new.conf"
    root = tmp_path / "snaps"
    _manifest(root, "20260101T000000Z-1", [{"path": str(target), "existed": False}])
    out = tmp_path / "report.json"
    assert (
        rc.main(
            [
                "--snapshot-root",
                str(root),
                "--report-only",
                "--classify",
                str(target),
                "--output",
                str(out),
            ]
        )
        == 0
    )
    report = json.loads(out.read_text())
    assert report["paths"][str(target)]["classification"] == "installer_created"
    assert report["manifests_read"] == 1


def test_classify_prints_lines(tmp_path, capsys):
    target = tmp_path / "new.conf"
    root = tmp_path / "snaps"
    _manifest(root, "20260101T000000Z-1", [{"path": str(target), "existed": False}])
    assert rc.main(["--snapshot-root", str(root), "--classify", str(target)]) == 0
    assert capsys.readouterr().out.strip() == f"installer_created {target}"
