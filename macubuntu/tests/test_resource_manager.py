"""Resource manager: pressure states, whole-machine budgets and admission."""

from __future__ import annotations

import pytest

from celina_pkg.resource_manager import (
    ModelResidency,
    cpu_scheduler,
    pressure_monitor,
    ram_manager,
    resource_policy,
    task_admission,
    vram_manager,
)


@pytest.mark.parametrize(
    ("psi", "expected"),
    [
        (None, "unknown"),
        (-1, "unknown"),
        ("garbage", "unknown"),
        (0.0, "none"),
        (9.9, "none"),
        (10.0, "low"),
        (30.0, "moderate"),
        (60.0, "high"),
        (85.0, "critical"),
        (99.0, "critical"),
    ],
)
def test_pressure_levels(psi, expected) -> None:
    assert pressure_monitor.level(psi) == expected


@pytest.mark.parametrize(
    ("total_mb", "expected"),
    [(8192, 4096), (16384, 8192), (32768, 24576), (65536, 57344)],
)
def test_ai_budget_by_machine_size(total_mb, expected) -> None:
    assert ram_manager.ai_budget_mb(total_mb) == expected


def test_nine_gb_model_refused_on_16_gb() -> None:
    decision = ram_manager.can_load(9216, total_mb=16384, available_mb=12000)
    assert decision.allowed is False
    assert "AI budget" in decision.reason


def test_model_allowed_when_budget_and_headroom_cover_it() -> None:
    assert ram_manager.can_load(6144, total_mb=16384, available_mb=7000).allowed is True
    assert ram_manager.can_load(6144, total_mb=16384, available_mb=5000).allowed is False


def _reset_reservations(monkeypatch, headroom: int, pressure: str) -> None:
    monkeypatch.setattr(task_admission, "_reservations", 0)
    monkeypatch.setattr(task_admission, "effective_available_mb", lambda *a, **k: headroom)
    monkeypatch.setattr(task_admission.pressure_monitor, "current", lambda *a, **k: pressure)


def test_admission_serializes_reservations(monkeypatch) -> None:
    _reset_reservations(monkeypatch, 2048, "none")
    first = task_admission.admit(1500, priority="P1")
    assert first.allowed is True
    second = task_admission.admit(1500, priority="P1")
    assert second.allowed is False
    assert "insufficient headroom" in second.reason
    task_admission.release()
    assert task_admission.admit(1500, priority="P1").allowed is True
    task_admission.release()


def test_high_pressure_defers_background_but_allows_interactive(monkeypatch) -> None:
    _reset_reservations(monkeypatch, 8000, "high")
    assert task_admission.admit(100, priority="P3").allowed is False
    assert task_admission.admit(100, priority="P1").allowed is True
    task_admission.release()


def test_critical_pressure_pauses_all(monkeypatch) -> None:
    _reset_reservations(monkeypatch, 8000, "critical")
    assert task_admission.admit(1, priority="P0").allowed is False


def test_policy_maps_pressure_to_actions(monkeypatch) -> None:
    monkeypatch.setattr(resource_policy.pressure_monitor, "current", lambda *a, **k: "critical")
    monkeypatch.setattr(resource_policy.cpu_scheduler, "recommendation", lambda *a, **k: "idle")
    decision = resource_policy.decide()
    assert decision.action == "pause_optional"
    assert decision.max_concurrency == 1


def test_residency_never_evicts_busy_models() -> None:
    residency = ModelResidency()
    residency.register("busy-model", 2048)
    residency.register("idle-model", 1024)
    residency.mark_busy("busy-model")
    assert residency.evictable() == ["idle-model"]
    assert residency.evict_idle(limit=5) == ["idle-model"]
    assert residency.total_mb() == 2048


def test_cpu_unknown_is_reported_not_guessed() -> None:
    assert cpu_scheduler.recommendation(load1=None, cpu_count=0) == "unknown"
    assert cpu_scheduler.recommendation(load1=10.0, cpu_count=4) == "throttle"


def test_vram_absent_is_none() -> None:
    total, used = vram_manager.read_vram()
    assert (total is None) == (used is None)
