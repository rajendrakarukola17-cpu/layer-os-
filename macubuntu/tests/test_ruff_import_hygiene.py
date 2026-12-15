"""Regression lock for the F401 findings that failed Celina CI `lint`.

`ruff check --select F,E9,B` (the exact command in
`.github/workflows/celina-ci.yml`) failed on `66eb457` with three unused
imports. They were removed by hand; this test keeps them removed without
depending on ruff being installed, so the regression is caught by `pytest`
even on a host that has no lint tooling.

The three findings were:

* ``guardrails.py`` imported ``config`` and never used it;
* ``resource_headroom.py`` imported ``os`` and never used it;
* ``tools/router.py`` imported ``gear0_5_1_mirage`` at module scope, which
  had the side effect of setting ``CACTUS_TELEMETRY``/``DO_NOT_TRACK`` on
  every router import. Mirage still works: ``turbo_mode`` imports it
  lazily, and CI only imports it where the test imports it directly.
"""

from __future__ import annotations

import ast
from pathlib import Path

MACUBUNTU = Path(__file__).resolve().parents[1]
PKG = MACUBUNTU / "features" / "celina" / "celina_pkg"


def _module_level_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.update(alias.name for alias in node.names if alias.name != "*")
    return names


def test_guardrails_does_not_import_unused_config():
    assert "config" not in _module_level_imports(PKG / "guardrails.py")


def test_resource_headroom_does_not_import_unused_os():
    assert "os" not in _module_level_imports(PKG / "resource_headroom.py")


def test_tool_router_keeps_mirage_out_of_module_imports():
    # A module-scope import runs mirage's telemetry-lock environment writes on
    # any router import; the lazy import in turbo_mode is the supported path.
    assert "gear0_5_1_mirage" not in _module_level_imports(PKG / "tools" / "router.py")
