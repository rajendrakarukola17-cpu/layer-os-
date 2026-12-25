"""The release-gate checker refuses anything but real, SHA-pinned PASS evidence."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "macubuntu" / "tools" / "check_release_gates.py"
SHA = "13d52117677fe367b1e98c038ef7ad73bd6176e9"


def _load_tool():
    spec = importlib.util.spec_from_file_location("check_release_gates", TOOL)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


GATES = _load_tool().GATES


def _write_all(release_dir: Path, body: str) -> None:
    release_dir.mkdir(parents=True, exist_ok=True)
    for filename in GATES.values():
        (release_dir / filename).write_text(body, encoding="utf-8")


def _good(gate: str) -> str:
    return (
        f"Gate: {gate}\nStatus: PASS\nRelease SHA: {SHA}\n"
        "Evidence: /var/log/release/smoke-2026-12-19.log (attached artifact)\n"
    )


def test_missing_evidence_is_refused(tmp_path, capsys):
    tool = _load_tool()
    assert tool.main(["--sha", SHA, "--release-dir", str(tmp_path)]) == 1
    out = capsys.readouterr()
    assert "REFUSED" in out.out + out.err
    assert "missing evidence file" in out.out


def test_blocked_status_is_refused(tmp_path):
    tool = _load_tool()
    _write_all(tmp_path, f"Status: BLOCKED\nRelease SHA: {SHA}\n")
    assert tool.main(["--sha", SHA, "--release-dir", str(tmp_path)]) == 1


def test_pass_without_the_release_sha_is_refused(tmp_path):
    tool = _load_tool()
    _write_all(tmp_path, "Status: PASS\nEvidence: somewhere\n")
    assert tool.main(["--sha", SHA, "--release-dir", str(tmp_path)]) == 1


def test_placeholder_pass_is_refused(tmp_path):
    tool = _load_tool()
    _write_all(tmp_path, f"Status: PASS\nRelease SHA: {SHA}\nEvidence: <attach log>\n")
    assert tool.main(["--sha", SHA, "--release-dir", str(tmp_path)]) == 1


def test_ambiguous_status_lines_are_refused(tmp_path):
    tool = _load_tool()
    _write_all(tmp_path, f"Status: PASS\nStatus: BLOCKED\nRelease SHA: {SHA}\n")
    assert tool.main(["--sha", SHA, "--release-dir", str(tmp_path)]) == 1


def test_all_four_real_pass_files_are_accepted(tmp_path):
    tool = _load_tool()
    tmp_path.mkdir(parents=True, exist_ok=True)
    for gate, filename in GATES.items():
        (tmp_path / filename).write_text(_good(gate), encoding="utf-8")
    assert tool.main(["--sha", SHA, "--release-dir", str(tmp_path)]) == 0


def test_invalid_sha_is_refused(tmp_path):
    tool = _load_tool()
    assert tool.main(["--sha", "13d5211", "--release-dir", str(tmp_path)]) == 2


def test_current_tree_is_refused():
    """No gate evidence exists in this checkout yet: the honest answer is NO-GO."""
    tool = _load_tool()
    assert tool.main(["--sha", SHA]) == 1
