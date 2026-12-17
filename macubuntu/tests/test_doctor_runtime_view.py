"""`celina doctor` runtime view: real sources, honest gaps, fast CLI."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from celina_pkg import doctor


def _state(tmp_path: Path, monkeypatch) -> None:
    payload = {
        "schema_version": "1.0",
        "endpoints": {"ollama": "http://127.0.0.1:11434"},
        "hardware": {"vram_mb": 8192},
        "services": {},
        "security": {},
        "stages": {},
    }
    path = tmp_path / "state.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(doctor, "STATE_FILE", path)


def _telemetry(tmp_path: Path, monkeypatch):
    log = tmp_path / "requests.jsonl"
    records = [
        {"gear": "Gear 0", "model": "m1", "latency_ms": 100.0, "tokens_in": 5, "tokens_out": 10, "status": "ok"},
        {"gear": "Main Brain", "model": "m2", "latency_ms": 300.0, "tokens_in": 5, "tokens_out": 0, "status": "error"},
    ]
    log.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")

    class _Logger:
        log_path = log

        def recent(self, limit=50):
            return records[-limit:]

    from celina_pkg import request_telemetry

    monkeypatch.setattr(request_telemetry, "get_request_telemetry", lambda: _Logger())


def test_observability_reads_persisted_sources(tmp_path, monkeypatch) -> None:
    _state(tmp_path, monkeypatch)
    _telemetry(tmp_path, monkeypatch)
    monkeypatch.setattr("celina_pkg.resource_headroom.cgroup_headroom_mb", lambda *a, **k: 4096)
    monkeypatch.setattr("celina_pkg.resource_headroom.effective_available_mb", lambda *a, **k: 3072)

    view = doctor._observability()

    assert view["last"]["status"] == "error"
    assert view["failed_recent"] == 1
    assert view["avg_latency_ms"] == 100.0
    assert view["providers"] == ["ollama"]
    assert view["vram_mb"] == 8192
    assert view["cgroup_headroom_mb"] == 4096


def test_runtime_view_prints(capsys) -> None:
    doctor.print_runtime_view(
        {
            "last": {"gear": "Gear 0", "model": "m", "latency_ms": 50.0, "tokens_out": 5, "status": "ok"},
            "recent_requests": 1,
            "failed_recent": 0,
            "providers": [],
        }
    )
    out = capsys.readouterr().out
    assert "Celina Runtime View" in out
    assert "TTFT: unavailable" in out


def test_doctor_cli_is_fast() -> None:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent / "features" / "celina")
    t0 = time.monotonic()
    subprocess.run(
        [sys.executable, "-m", "celina_pkg", "doctor"], env=env, capture_output=True, timeout=30
    )
    elapsed = time.monotonic() - t0
    assert elapsed < 3.0, f"celina doctor took {elapsed:.2f}s"
