"""Regression lock: importing ``celina_pkg.tools`` must not require defusedxml.

Stage 00's pre-flight parity gate imports ``celina_pkg.tools`` with the host
interpreter *before* stage 70 installs the pinned Celina requirements. A
module-scope ``import defusedxml.ElementTree`` therefore aborted a clean-host
install with ``ModuleNotFoundError``. The parser now imports defusedxml at
call time and still fails loudly when it is missing (no stdlib fallback).

This test blocks defusedxml in a subprocess so it also holds on a developer
machine or CI runner that has the dependency installed.
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

CELINA_ROOT = Path(__file__).resolve().parents[1] / "features" / "celina"


def test_tools_import_succeeds_when_defusedxml_is_unavailable():
    script = textwrap.dedent(
        """
        import sys

        class _BlockDefusedXML:
            def find_spec(self, name, path=None, target=None):
                if name == "defusedxml" or name.startswith("defusedxml."):
                    raise ModuleNotFoundError("No module named 'defusedxml'")
                return None

        sys.meta_path.insert(0, _BlockDefusedXML())
        import celina_pkg.tools  # noqa: F401
        print("ok")
        """
    )
    env = {
        **os.environ,
        "PYTHONPATH": str(CELINA_ROOT),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"
