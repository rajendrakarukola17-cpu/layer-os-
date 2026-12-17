#!/usr/bin/env python3
"""Classify uninstall targets against installer receipts (D-06).

An installer receipt is the manifest a pre-change snapshot writes:
``/var/lib/macubuntu/snapshots/<id>/manifest.json`` with
``files: [{path, existed, sha256, mode, uid, gid}]`` (see
``snapshot_file`` in ``core/common.sh``).

Ownership rule (D-06): a path may be removed only when a receipt
attests macubuntu placed it AND, for pre-existing files, the current
content still matches what was shipped. Everything else is preserved
and reported - never deleted on filename or marker evidence alone.

Classifications:

* ``installer_created`` - some receipt recorded ``existed: false``
  (the installer created the path). Removable.
* ``installer_shipped`` - the newest receipt has ``existed: true`` and
  the current bytes hash to the recorded sha256. Removable.
* ``user_modified``    - newest receipt has ``existed: true`` but the
  content differs. Preserve.
* ``no_receipt``       - no manifest mentions the path (or none is
  readable). Preserve.
* ``package_owned``    - dpkg owns the path; leave it to apt.
  Preserve.

Usage:
    uninstall_receipt_check.py --snapshot-root /var/lib/macubuntu/snapshots \
        --classify /etc/sysctl.d/99-macubuntu-vm.conf ...
    uninstall_receipt_check.py --snapshot-root ... --report-only \
        --output /tmp/uninstall-receipt-report.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REMOVABLE = {"installer_created", "installer_shipped"}
CLASSIFICATIONS = (
    "installer_created",
    "installer_shipped",
    "user_modified",
    "no_receipt",
    "package_owned",
)


def _sha256(path: Path) -> str | None:
    try:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def load_manifests(snapshot_root: Path) -> list[dict[str, Any]]:
    """All readable manifests, newest snapshot first (id sorts by time)."""
    manifests: list[dict[str, Any]] = []
    try:
        entries = sorted(snapshot_root.iterdir(), reverse=True)
    except OSError:
        return manifests
    for entry in entries:
        manifest = entry / "manifest.json"
        if not manifest.is_file():
            continue
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and isinstance(data.get("files"), list):
            data["_manifest"] = str(manifest)
            manifests.append(data)
    return manifests


def _package_owned(path: Path) -> bool:
    dpkg = shutil.which("dpkg")
    if dpkg is None or not path.is_absolute():
        return False
    try:
        r = subprocess.run(
            [dpkg, "-S", str(path)],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return False
    return r.returncode == 0


def classify(path: str, manifests: list[dict[str, Any]]) -> str:
    """Return the D-06 classification for path."""
    p = Path(path)
    # A receipt that ever recorded existed:false is proof the installer
    # created it - even if a later manifest snapshotted it as present.
    newest: dict[str, Any] | None = None
    created = False
    for manifest in manifests:  # newest first
        for row in manifest.get("files", []):
            if not isinstance(row, dict) or row.get("path") != path:
                continue
            if row.get("existed") is False:
                created = True
            if newest is None:
                newest = row
    if created:
        return "installer_created"
    if newest is None:
        return "no_receipt"
    if _package_owned(p):
        return "package_owned"
    recorded = str(newest.get("sha256") or "")
    if newest.get("existed") and recorded:
        current = _sha256(p)
        if current is not None and current == recorded:
            return "installer_shipped"
        return "user_modified"
    # existed:true but the manifest has no hash (directory entry etc.)
    return "no_receipt"


def build_report(paths: list[str], snapshot_root: Path) -> dict[str, Any]:
    manifests = load_manifests(snapshot_root)
    report: dict[str, Any] = {
        "snapshot_root": str(snapshot_root),
        "manifests_read": len(manifests),
        "paths": {},
    }
    for path in paths:
        report["paths"][path] = {
            "classification": classify(path, manifests),
            "exists": Path(path).exists() or Path(path).is_symlink(),
        }
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--snapshot-root", type=Path, default=Path("/var/lib/macubuntu/snapshots"))
    ap.add_argument(
        "--manifest",
        type=Path,
        action="append",
        default=None,
        help="Use this manifest (repeatable) instead of scanning the snapshot root.",
    )
    ap.add_argument(
        "--classify",
        nargs="+",
        metavar="PATH",
        default=None,
        help="Print '<classification> <PATH>' per path.",
    )
    ap.add_argument(
        "--report-only", action="store_true", help="Write the JSON report and do nothing else."
    )
    ap.add_argument(
        "--output",
        type=Path,
        default=None,
        help="JSON report destination (default: stdout when not --classify).",
    )
    args = ap.parse_args(argv)

    if args.manifest:
        manifests = []
        for mfile in args.manifest:
            try:
                data = json.loads(mfile.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(data, dict) and isinstance(data.get("files"), list):
                manifests.append(data)
        report = {
            "snapshot_root": str(args.snapshot_root),
            "manifests_read": len(manifests),
            "paths": {},
        }
        for path in args.classify or []:
            report["paths"][path] = {
                "classification": classify(path, manifests),
                "exists": Path(path).exists() or Path(path).is_symlink(),
            }
    else:
        report = build_report(args.classify or [], args.snapshot_root)

    if args.classify is not None and not args.report_only:
        for path, row in report["paths"].items():
            print(f"{row['classification']} {path}")
        return 0

    text = json.dumps(report, indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
        print(f"receipt report written: {args.output}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
