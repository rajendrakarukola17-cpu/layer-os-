"""Optional GPU memory readings; absent tooling is reported as unknown."""

from __future__ import annotations

import shutil
import subprocess


def read_vram() -> tuple[int | None, int | None]:
    """Return (total_mb, used_mb) or (None, None) when no GPU tooling exists."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None, None
    try:
        out = subprocess.run(
            [exe, "--query-gpu=memory.total,memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        total, used = out.stdout.strip().splitlines()[0].split(",")
        return int(total), int(used)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None, None
