#!/usr/bin/env python3
"""Refuse a release unless every release gate has real, SHA-pinned evidence.

Reads the four evidence files listed in ``docs/release/GATE_LEDGER.md`` and
requires each one to exist, declare ``Status: PASS``, reference the exact
release SHA, and contain no placeholder text. It never creates or modifies
evidence: a missing gate is reported as missing and the exit code is non-zero.

Usage:
    python3 macubuntu/tools/check_release_gates.py
    python3 macubuntu/tools/check_release_gates.py --sha <40-hex> --release-dir docs/release
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# gate name -> evidence file, in ledger order
GATES: dict[str, str] = {
    "Hardware smoke": "HARDWARE_SMOKE.md",
    "Owner sign-off": "OWNER_SIGNOFF.md",
    "Artifact signing": "SIGNING_VERIFICATION.md",
    "UAT": "UAT_RESULTS.md",
}

_STATUS_RE = re.compile(r"^Status:\s*(.+?)\s*$", re.MULTILINE)
_PLACEHOLDER_RE = re.compile(
    r"<[A-Za-z][A-Za-z0-9_ .-]*>|\bTODO\b|\bTBD\b|\bNOT VERIFIED\b", re.IGNORECASE
)


def _default_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"cannot determine release SHA: {exc}") from None
    return out.stdout.strip()


def check_gate(path: Path, sha: str) -> tuple[bool, str]:
    """Return (passed, detail) for one evidence file."""
    if not path.is_file():
        return False, "missing evidence file"
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return False, f"unreadable: {exc}"
    statuses = _STATUS_RE.findall(text)
    if not statuses:
        return False, "no 'Status:' line"
    if len(statuses) != 1:
        return False, f"ambiguous: {len(statuses)} 'Status:' lines"
    if statuses[0].upper() != "PASS":
        return False, f"Status is {statuses[0]!r}, not PASS"
    if sha not in text:
        return False, f"does not reference release SHA {sha}"
    placeholder = _PLACEHOLDER_RE.search(text)
    if placeholder:
        return False, f"placeholder text found: {placeholder.group(0)!r}"
    return True, "PASS"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", default=None, help="release SHA (default: git HEAD)")
    parser.add_argument(
        "--release-dir",
        default=str(REPO_ROOT / "docs" / "release"),
        help="directory holding the four evidence files",
    )
    args = parser.parse_args(argv)

    sha = (args.sha or _default_sha()).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        print(f"REFUSED: release SHA must be 40 lowercase hex chars, got {sha!r}", file=sys.stderr)
        return 2
    release_dir = Path(args.release_dir)

    print(f"Release gate check for {sha}")
    print(f"Evidence directory: {release_dir}")
    failures = 0
    for gate, filename in GATES.items():
        passed, detail = check_gate(release_dir / filename, sha)
        failures += 0 if passed else 1
        print(f"  {'PASS' if passed else 'REFUSED':8} {gate:20} {filename}: {detail}")

    if failures:
        print(
            f"\nREFUSED: {failures} of {len(GATES)} release gate(s) are not PASS. "
            "The release verdict stays NOT RELEASE-VERIFIED / NO-GO.",
            file=sys.stderr,
        )
        return 1
    print("\nAll release gates PASS for this SHA.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
