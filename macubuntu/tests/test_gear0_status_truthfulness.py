"""Gear 0's user-facing status must distinguish backend selection from health."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "features" / "celina"))

from celina_pkg import gear0, gear0_status  # noqa: E402


def test_status_labels_fallbacks_and_does_not_claim_residency(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Fallback selection must not be reported as loaded or resident."""
    monkeypatch.setattr(gear0, "MODELS_DIR", tmp_path)

    status = gear0_status.status_gear0()

    assert "embed=fallback" in status
    assert "rerank=fallback" in status
    assert "extract=fallback" in status
    assert "route=fallback" in status
    assert "Residency: not measured" in status
    assert "Status is diagnostic only" in status
    assert "is operational" not in status
    assert "100% local" not in status


def test_status_does_not_call_a_present_router_artifact_healthy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A file-presence status must not claim the router has loaded or run."""
    (tmp_path / "arch-router-1.5b-q3_k_m.gguf").touch()
    monkeypatch.setattr(gear0, "MODELS_DIR", tmp_path)

    status = gear0_status.status_gear0()

    assert "route=configured-unverified" in status
    assert "Router GGUF file is present; load, health, and inference were not checked." in status
