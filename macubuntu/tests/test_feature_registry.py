"""Feature registry: experimental features stay off and stable ones stay on."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

CELINA_ROOT = Path(__file__).resolve().parents[1] / "features" / "celina"
if str(CELINA_ROOT) not in sys.path:
    sys.path.insert(0, str(CELINA_ROOT))

from celina_pkg import config, feature_registry as fr  # noqa: E402


def test_no_experimental_feature_defaults_on():
    """The defaults policy: only stable features may ship enabled."""
    for name, feature in fr.REGISTRY.items():
        if feature.status == fr.STABLE:
            continue
        assert feature.default_on is False, name


def test_constructing_an_experimental_default_on_feature_is_refused():
    with pytest.raises(ValueError):
        fr.Feature("bad", fr.EXPERIMENTAL, "", True)


def test_unknown_status_is_refused():
    with pytest.raises(ValueError):
        fr.Feature("bad", "proven", "", False)


def test_stable_feature_without_a_setting_is_on():
    assert fr.is_enabled("celina.routing") is True


def test_experimental_setting_off_by_default():
    assert fr.is_enabled("celina.l1_response_cache") is False


def test_experimental_setting_follows_the_config_value(monkeypatch):
    monkeypatch.setattr(config, "L1_RESPONSE_CACHE_ENABLED", True)
    assert fr.is_enabled("celina.l1_response_cache") is True
    monkeypatch.setattr(config, "GEAR05_AUTO_ENABLED", True)
    assert fr.is_enabled("celina.gear05_auto") is True


def test_gpu_feature_is_disabled_without_a_gpu(monkeypatch):
    monkeypatch.setitem(
        fr.REGISTRY,
        "gpu.test",
        fr.Feature("gpu.test", fr.STABLE, "", True, requires_gpu=True),
    )
    try:
        assert fr.is_enabled("gpu.test", gpu_available=False) is False
        assert fr.is_enabled("gpu.test", gpu_available=True) is True
    finally:
        fr.REGISTRY.pop("gpu.test", None)


def test_deprecated_feature_is_never_enabled(monkeypatch):
    monkeypatch.setitem(
        fr.REGISTRY,
        "old.test",
        fr.Feature("old.test", fr.DEPRECATED, "", False),
    )
    try:
        assert fr.is_enabled("old.test") is False
    finally:
        fr.REGISTRY.pop("old.test", None)


def test_unknown_feature_raises():
    with pytest.raises(KeyError):
        fr.get("does.not.exist")


def test_snapshot_reports_every_registered_feature():
    snap = fr.snapshot()
    assert set(snap) == set(fr.REGISTRY)
    assert snap["celina.routing"]["enabled"] is True
    assert snap["celina.l1_response_cache"]["enabled"] is False


def test_doctor_report_includes_feature_gates(monkeypatch):
    """The registry is consumed, not an island: doctor reports it."""
    from celina_pkg import doctor

    state = {
        "schema_version": "1.0",
        "security": {},
        "services": {},
        "stages": {},
        "hardware": {},
    }
    monkeypatch.setattr(doctor, "_load_state", lambda: state)
    monkeypatch.setattr(doctor, "_ollama_reachable", lambda: True)
    report = doctor.run_doctor()
    assert "celina.routing" in report["features"]
    assert report["features"]["celina.routing"]["enabled"] is True
    assert report["features"]["celina.l1_response_cache"]["enabled"] is False
