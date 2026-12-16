"""Classify kernel PSI memory pressure into coarse policy levels."""

from __future__ import annotations

from pathlib import Path

LEVELS = ("unknown", "none", "low", "moderate", "high", "critical")
# avg10 percentage thresholds; conservative and documented, not measured caps.
THRESHOLDS = (("critical", 85.0), ("high", 60.0), ("moderate", 30.0), ("low", 10.0))
PSI_MEMORY = Path("/proc/pressure/memory")


def level(psi_avg10: float | None) -> str:
    """Map a PSI ``some avg10`` value to a level; unknown stays unknown."""
    if psi_avg10 is None:
        return "unknown"
    try:
        value = float(psi_avg10)
    except (TypeError, ValueError):
        return "unknown"
    if value < 0:
        return "unknown"
    for name, threshold in THRESHOLDS:
        if value >= threshold:
            return name
    return "none"


def read_psi(path: Path = PSI_MEMORY) -> float | None:
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("some "):
                for field in line.split():
                    if field.startswith("avg10="):
                        return float(field.split("=", 1)[1])
    except (OSError, ValueError):
        return None
    return None


def current(path: Path = PSI_MEMORY) -> str:
    return level(read_psi(path))
