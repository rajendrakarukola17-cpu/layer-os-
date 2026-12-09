"""Stage-matrix completeness: every installer stage must be in the matrix.

Scans macubuntu/stages/*.sh and asserts each basename appears in
docs/PRODUCTION_FEATURE_MATRIX.md, plus the traced orchestration
defaults (profile, continue-on-error, Stage 00 hard abort) are named.
Text-only; runs anywhere.
"""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent  # macubuntu/
MATRIX = REPO_ROOT.parent / "docs" / "PRODUCTION_FEATURE_MATRIX.md"


def test_every_stage_file_is_in_matrix():
    doc = MATRIX.read_text(encoding="utf-8")
    stages = sorted((REPO_ROOT / "stages").glob("*.sh"))
    assert stages, "no stage files found"
    missing = [p.name for p in stages if p.name not in doc]
    assert not missing, f"stages missing from feature matrix: {missing}"


def test_orchestration_defaults_are_documented():
    doc = MATRIX.read_text(encoding="utf-8")
    assert "default-8gb" in doc
    assert "CONTINUE_ON_ERROR" in doc
    assert "00-preflight.sh" in doc
    assert "hard-abort" in doc or "Hard abort" in doc or "hard abort" in doc
