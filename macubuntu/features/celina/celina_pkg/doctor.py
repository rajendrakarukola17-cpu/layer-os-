#!/usr/bin/env python3
# ============================================================================
# celina_pkg/doctor.py — Celina Startup Contract Check (reads state.json)
#
# Reads /etc/macubuntu/state.json (written by macubuntu stage 99) and reports
# capability gaps. Never re-probes — the whole point of state.json is that
# Celina reads what macubuntu already verified.
#
# Usage:
#   python3 -m celina_pkg.doctor        # human-readable report, exit 0/1
#   python3 -c "from celina_pkg.doctor import run_doctor; print(run_doctor())"
# ============================================================================

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

STATE_FILE = Path("/etc/macubuntu/state.json")

# Security-critical gaps that make the status "degraded" (not just warnings)
SECURITY_GAP_KEYS = (
    "bwrap_userns",
    "landlock_abi",
    "apparmor_userns_restrict",
    "secure_boot",
    "ydotool_socket_acl",
)

# Services that must be "enabled" for Celina to function
REQUIRED_SERVICES = ("celina.service", "celina-eventd.service", "ollama.service")


def _load_state() -> dict[str, Any] | None:
    """Load state.json. Returns None if missing or unreadable."""
    if not STATE_FILE.exists():
        return None
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def _ollama_reachable() -> bool:
    """Best-effort check: can we reach the Ollama endpoint from state.json?"""
    state = _load_state()
    if state is None:
        return False
    endpoint = state.get("endpoints", {}).get("ollama")
    if not endpoint:
        return False
    try:
        import urllib.request

        req = urllib.request.Request(endpoint.rstrip("/") + "/api/tags")
        with urllib.request.urlopen(req, timeout=2) as resp:  # nosec B310 — local endpoint health check, scheme fixed to http
            return resp.status == 200
    except Exception:
        return False


def run_doctor() -> dict[str, Any]:
    """Run the Celina contract check against state.json.

    Returns a dict with keys:
      status   — "ok", "degraded", or "critical"
      message  — human-readable one-line summary
      gaps     — list of capability gaps (degraded status)
      warnings — list of non-critical warnings
      state    — the raw state.json dict (or None)
    """
    state = _load_state()

    if state is None:
        return {
            "status": "critical",
            "message": "state.json missing — macubuntu not installed or corrupted",
            "gaps": ["state.json"],
            "warnings": [],
            "state": None,
            "features": {},
        }

    gaps: list[str] = []
    warnings: list[str] = []

    # --- Security prerequisites (read from state.json, no re-probing) ---
    security = state.get("security", {})

    if security.get("bwrap_userns") != "ok":
        gaps.append("bwrap_userns: sandbox unavailable — bwrap missing or restricted")

    atspi = security.get("atspi_enabled", False)
    if not atspi:
        warnings.append("AT-SPI disabled — GUI automation tools unavailable")

    landlock = security.get("landlock_abi", 0)
    apparmor = security.get("apparmor_userns_restrict", False)
    if apparmor and landlock < 4:
        gaps.append(f"landlock_abi={landlock} < 4 with apparmor_userns_restrict=true")

    if not security.get("secure_boot", False):
        warnings.append("Secure Boot not enabled — disk encryption keys not hardware-bound")

    ydotool = security.get("ydotool_socket_acl", "unavailable")
    if ydotool != "0600":
        gaps.append(f"ydotool_socket_acl={ydotool} (expected 0600)")

    # --- Service health (read from state.json, no re-probing) ---
    services = state.get("services", {})
    for svc in REQUIRED_SERVICES:
        svc_status = services.get(svc, "unknown")
        if svc_status != "enabled":
            gaps.append(f"service:{svc} ({svc_status})")

    # --- Endpoint availability (check via state.json endpoint, light probe only) ---
    endpoints = state.get("endpoints", {})
    ollama_url = endpoints.get("ollama")
    if ollama_url and not _ollama_reachable():
        warnings.append(f"Ollama endpoint not reachable: {ollama_url}")

    # --- Stage degradation (read from state.json) ---
    stages = state.get("stages", {})
    for stage_num, stage_info in stages.items():
        stage_status = stage_info.get("status", "unknown")
        stage_failed = stage_info.get("failed", [])
        if stage_status != "ok":
            gap_detail = f" (failed: {', '.join(stage_failed)})" if stage_failed else ""
            gaps.append(f"stage:{stage_num} ({stage_status}{gap_detail})")

    # --- Hardware ---
    hardware = state.get("hardware", {})
    if not hardware.get("has_luks", False):
        warnings.append("No LUKS full-disk encryption detected")

    # --- Feature gates: registry policy against the live config ---
    try:
        from . import feature_registry

        features = feature_registry.snapshot()
    except Exception:  # noqa: BLE001 - diagnostics must not break the doctor
        features = {}
    experimental_on = sorted(
        name for name, item in features.items()
        if item["status"] != "stable" and item["enabled"]
    )
    if experimental_on:
        warnings.append("experimental features enabled: " + ", ".join(experimental_on))

    status = "ok" if not gaps else "degraded"
    if state.get("schema_version") != "1.0":
        status = "critical"
        gaps.insert(0, "state.json schema_version != 1.0")

    message = f"Celina contract: {status}" + (
        f" — {len(gaps)} gap(s)" if gaps else " — all capabilities verified"
    )
    if warnings:
        message += f" | {len(warnings)} warning(s)"

    return {
        "status": status,
        "message": message,
        "gaps": gaps,
        "warnings": warnings,
        "state": state,
        "features": features,
    }


def print_report(report: dict[str, Any]) -> None:
    """Print a human-readable doctor report."""
    status = report["status"]
    icon = {"ok": "✅", "degraded": "⚠️", "critical": "❌"}.get(status, "❓")

    print("============================================================")
    print("  🩺 Celina Doctor — Contract Check")
    print("============================================================")
    print(f"  {icon} Status: {status}")
    print(f"     {report['message']}")
    print()

    if report.get("state"):
        state = report["state"]
        print(f"  Installer version: {state.get('installer_version', 'unknown')}")
        print(f"  Celina version:    {state.get('celina_version', 'unknown')}")
        print(f"  Profile:           {state.get('profile', 'unknown')}")
        print(f"  Ubuntu:            {state.get('ubuntu', 'unknown')}")
        print(f"  Kernel:            {state.get('kernel', 'unknown')}")
        print(f"  Installed:         {state.get('install_timestamp', 'unknown')}")
        print()

    if report["gaps"]:
        print(f"  ❗ Capability gaps ({len(report['gaps'])}):")
        for gap in report["gaps"]:
            print(f"     • {gap}")
        print()

    if report["warnings"]:
        print(f"  ⚠️  Warnings ({len(report['warnings'])}):")
        for warn in report["warnings"]:
            print(f"     • {warn}")
        print()

    features = report.get("features") or {}
    if features:
        print("  Feature gates:")
        for name, item in features.items():
            mark = "on " if item["enabled"] else "off"
            print(f"     • {name}: {mark} ({item['status']})")
        print()

    if not report["gaps"] and not report["warnings"]:
        print("  All capabilities verified. Celina is ready to operate.")
        print()

    print("============================================================")


def _observability() -> dict[str, Any]:
    """Cheap runtime view: every value names its source or is unavailable."""
    import os

    from . import resource_headroom
    from .request_telemetry import get_request_telemetry

    view: dict[str, Any] = {}
    try:
        mem = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            key, _, rest = line.partition(":")
            mem[key] = int(rest.split()[0]) // 1024
        view["ram_total_mb"] = mem.get("MemTotal")
        view["ram_available_mb"] = mem.get("MemAvailable")
    except (OSError, ValueError):
        view["ram_total_mb"] = view["ram_available_mb"] = None
    view["cgroup_headroom_mb"] = resource_headroom.cgroup_headroom_mb()
    view["effective_available_mb"] = resource_headroom.effective_available_mb()
    view["cpu_count"] = os.cpu_count()
    try:
        view["loadavg"] = os.getloadavg()
    except OSError:
        view["loadavg"] = None

    logger = get_request_telemetry()
    records: list[dict[str, Any]] = []
    try:
        lines = logger.log_path.read_text(encoding="utf-8").splitlines()[-200:]
        import json as _json

        records = [_json.loads(line) for line in lines if line.strip()]
    except (OSError, ValueError):
        records = logger.recent(limit=50)
    view["recent_requests"] = len(records)
    view["last"] = records[-1] if records else None
    view["failed_recent"] = sum(1 for r in records if r.get("status") != "ok")
    ok = [r for r in records if r.get("status") == "ok" and r.get("latency_ms")]
    view["avg_latency_ms"] = round(sum(r["latency_ms"] for r in ok) / len(ok), 1) if ok else None

    state = _load_state() or {}
    view["providers"] = sorted((state.get("endpoints") or {}).keys())
    view["vram_mb"] = (state.get("hardware") or {}).get("vram_mb")
    view["pending_approvals"] = state.get("pending_approvals")
    return view


def print_runtime_view(view: dict[str, Any]) -> None:
    last = view.get("last") or {}
    tokens_out = last.get("tokens_out")
    latency = last.get("latency_ms")
    tps = (
        round(tokens_out / (latency / 1000.0), 1)
        if tokens_out and latency and latency > 0
        else None
    )
    print("============================================================")
    print("  🩺 Celina Runtime View (sources: /proc, cgroup, request telemetry, state.json)")
    print("============================================================")
    print(
        f"  Gear / model:      {last.get('gear', 'unavailable')} / {last.get('model', 'unavailable')}"
    )
    print("  Model loading:     unavailable (no source)")
    print(
        f"  RAM:               {view.get('ram_total_mb', '?')} MiB total, {view.get('ram_available_mb', '?')} MiB available"
    )
    print(
        f"  Cgroup headroom:   {view.get('cgroup_headroom_mb')} MiB (effective estimate {view.get('effective_available_mb')} MiB)"
    )
    print(
        f"  VRAM:              {view.get('vram_mb') if view.get('vram_mb') is not None else 'unavailable'}"
    )
    print(f"  CPU:               {view.get('cpu_count')} cores, loadavg {view.get('loadavg')}")
    print(
        f"  Last request:      latency {latency if latency is not None else 'unavailable'} ms, "
        f"tokens in/out {last.get('tokens_in', '?')}/{tokens_out if tokens_out is not None else '?'}, status {last.get('status', 'unavailable')}"
    )
    print(
        f"  Tokens/sec:        {tps if tps is not None else 'unavailable'}   TTFT: unavailable (not recorded)"
    )
    print(
        f"  Recent failures:   {view.get('failed_recent')} of {view.get('recent_requests')} requests"
    )
    print(
        f"  Avg latency (ok):  {view.get('avg_latency_ms') if view.get('avg_latency_ms') is not None else 'unavailable'} ms"
    )
    print(f"  Providers:         {', '.join(view.get('providers') or []) or 'none configured'}")
    print(
        f"  Pending approvals: {view.get('pending_approvals') if view.get('pending_approvals') is not None else 'unavailable'}"
    )
    print("  Agent queue / retrieval latency: unavailable (no source)")
    print("============================================================")


def main() -> int:
    report = run_doctor()
    print_report(report)
    print_runtime_view(_observability())
    if report["status"] == "critical":
        return 2
    if report["status"] == "degraded":
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
