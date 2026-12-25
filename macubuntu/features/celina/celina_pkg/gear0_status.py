"""Celina AI (Celly) - Gear 0 Status / Audit (Update 19)

System status and audit trail — shows Gear 0 health, resident modules, recent actions.
Zero cloud, sub-5ms.

Examples:
  - "Gear 0 status"
  - "Show audit log"
  - "System health"

"""

from __future__ import annotations

import shutil
import sys

from .gear0_audit import audit_read


def status_gear0() -> str:
    """Report observable Gear 0 backend selection without claiming health."""
    lines = ["🤖 Celina Gear 0 Status", "=" * 30, f"Python: {sys.version.split()[0]}"]
    # CELINA_GEAR0_RESIDENT was only a process environment marker. It does
    # not pin memory or prove a module/model is loaded, so do not present it as
    # measured residency.
    lines.append("Residency: not measured")

    try:
        from . import gear0

        backends = gear0.backend_status()
        lines.append(
            "Backend selection (not health): "
            + ", ".join(
                f"{name}={backends[name]}" for name in ("embed", "rerank", "extract", "route")
            )
        )
        lines.append(
            "Neural embed/rerank/extract are disabled; deterministic/hash/regex fallbacks are used."
        )
        if backends.get("route") == "configured-unverified":
            lines.append(
                "Router GGUF file is present; load, health, and inference were not checked."
            )
    except Exception as exc:
        lines.append(f"Backend selection: unavailable ({type(exc).__name__})")

    tools = ["playerctl", "pactl", "amixer", "calcurse", "khal", "mosquitto_pub", "notify-send"]
    available = [t for t in tools if shutil.which(t)]
    lines.append(f"Available tools: {', '.join(available) if available else 'none'}")

    try:
        import psutil

        mem = psutil.virtual_memory()
        lines.append(
            f"RAM: {mem.available // (1024 * 1024)} MB free / {mem.total // (1024 * 1024)} MB total"
        )
    except Exception:
        pass

    lines.extend(("", "Status is diagnostic only; it does not verify model health or residency."))
    return "\n".join(lines)


def status_audit_tail(lines_count: int = 10) -> str:
    """Show the tail of the audit log."""
    return audit_read(tail=lines_count)


# ---------------------------------------------------------------------------
# Master dispatch
# -------------------------------------------------------------------------__

_STATUS_RE = __import__("re").compile(
    r"^(?:gear\s+0\s+)?(?:status|health|system\s+status)\??$",
    __import__("re").IGNORECASE,
)
_AUDIT_RE = __import__("re").compile(
    r"^(?:show|list)\s+(?:the\s+)?(?:audit\s+)?log\??$",
    __import__("re").IGNORECASE,
)


def gear0_status_classify(query: str) -> str | None:
    """Classify query into a status handler name, or None."""
    low = query.strip().lower()
    if _STATUS_RE.match(low):
        return "gear0_status"
    if _AUDIT_RE.match(low):
        return "audit_log"
    return None


def gear0_status_execute(handler: str, query: str, dry_run: bool = False, **kwargs) -> str | None:
    """Execute a Gear 0-Status handler."""
    try:
        if handler == "gear0_status":
            return status_gear0()
        if handler == "audit_log":
            return status_audit_tail()
    except Exception:
        return None
    return None


__all__ = [
    "gear0_status_classify",
    "gear0_status_execute",
    "status_audit_tail",
    "status_gear0",
]
