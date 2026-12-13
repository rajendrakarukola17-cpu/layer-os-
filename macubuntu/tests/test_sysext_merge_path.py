"""Standalone sysext merge must resolve its default source inside the repo."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # macubuntu/
MERGE = ROOT / "system" / "sysext" / "merge-sysext.sh"


def test_standalone_merge_default_source_exists() -> None:
    env = dict(os.environ, DRY_RUN="1")
    result = subprocess.run(
        ["bash", str(MERGE)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    source_line = next(line for line in result.stdout.splitlines() if "Source:" in line)
    source = Path(source_line.split("Source:", 1)[1].strip())
    assert source.is_dir(), f"default sysext source does not exist: {source}"
    assert (source / "usr/lib/macubuntu/lib/hw_detect.sh").is_file()
