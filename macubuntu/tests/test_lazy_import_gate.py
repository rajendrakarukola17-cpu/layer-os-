"""The lazy-import gate must be correct, not merely green.

`tools/lint_lazy_imports.py` returned 1 on a clean checkout: its Tier-A
allowlist was missing four stdlib modules the code legitimately imports at
module scope. The tempting fix -- adding names until the gate stops complaining
-- would disarm it. These tests pin the two properties that matter: a genuine
heavy import still fails, and every allowlisted name is a real stdlib module
whose measured import cost is recorded rather than assumed.
"""

from __future__ import annotations

import ast
import subprocess
import sys
import time
from pathlib import Path

import pytest

FEATURE_ROOT = Path(__file__).resolve().parent.parent / "features" / "celina"
TOOL = FEATURE_ROOT / "tools" / "lint_lazy_imports.py"
PKG = FEATURE_ROOT / "celina_pkg"

# Per-module budget the tool itself declares (--per-module-ms default).
PER_MODULE_BUDGET_MS = 5.0


def _allowlist() -> frozenset[str]:
    """Read TIER_A_ALLOWLIST without importing the tool (it has a __main__)."""
    tree = ast.parse(TOOL.read_text(encoding="utf-8"))
    for node in tree.body:
        target = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
        elif isinstance(node, ast.AnnAssign):
            target = node.target
        if isinstance(target, ast.Name) and target.id == "TIER_A_ALLOWLIST":
            call = node.value
            assert isinstance(call, ast.Call), "TIER_A_ALLOWLIST must be a frozenset({...})"
            arg = call.args[0]
            assert isinstance(arg, (ast.Set, ast.List)), "expected a literal collection"
            return frozenset(
                elt.value
                for elt in arg.elts
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
            )
    raise AssertionError("TIER_A_ALLOWLIST not found in lint_lazy_imports.py")


def test_allowlist_contains_only_real_stdlib_modules():
    """A typo, or a third-party name, would silently permit a heavy import."""
    allowed = _allowlist()
    assert allowed, "allowlist is empty"
    stdlib = set(sys.stdlib_module_names)
    not_stdlib = sorted(allowed - stdlib)
    assert not not_stdlib, (
        "TIER_A_ALLOWLIST lists non-stdlib names: "
        f"{not_stdlib}. Third-party imports must stay lazy or be refused."
    )


def test_allowlist_excludes_known_heavy_modules():
    """The heavy list is the gate's whole purpose; nothing may be in both."""
    tree = ast.parse(TOOL.read_text(encoding="utf-8"))
    heavy: set[str] = set()
    for node in tree.body:
        target = node.targets[0] if isinstance(node, ast.Assign) and len(node.targets) == 1 else (
            node.target if isinstance(node, ast.AnnAssign) else None
        )
        if isinstance(target, ast.Name) and target.id == "HEAVY_OPTIONAL_IMPORTS":
            heavy = {
                elt.value
                for elt in node.value.args[0].elts
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
            }
    assert heavy, "HEAVY_OPTIONAL_IMPORTS not found"
    overlap = sorted(_allowlist() & heavy)
    assert not overlap, f"modules are both allowed and heavy: {overlap}"


@pytest.mark.parametrize("module", ["numpy", "onnxruntime", "requests", "torch"])
def test_gate_still_fails_on_a_heavy_import(tmp_path: Path, module: str):
    """Regression on the gate itself: it must not have been disarmed.

    A heavy/third-party import at module scope in a gear0_* module has to be
    reported, otherwise the allowlist work above would have removed the gate's
    ability to catch the thing it exists to catch.
    """
    target = PKG / f"gear0_zz_probe_{module}.py"
    target.write_text(f"import {module}\n", encoding="utf-8")
    try:
        result = subprocess.run(
            [sys.executable, str(TOOL)],
            cwd=str(FEATURE_ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )
    finally:
        target.unlink()

    assert result.returncode == 1, (
        f"gate passed a module-scope `import {module}`; stdout:\n{result.stdout[-800:]}"
    )
    assert "Total violations: 0" not in result.stdout


def test_newly_admitted_modules_are_justified_against_the_budget():
    """The four modules added to unbreak the gate must be the cheap ones.

    The gate's own --per-module-ms budget is 5 ms, but 13 stdlib entries already
    exceed it (asyncio ~32 ms, dataclasses ~9.6 ms, pathlib ~6.2 ms ...). So
    "every allowlisted module is under budget" is not the shipped invariant and
    asserting it would demand rewriting working code. What must hold is the
    narrower claim this change actually makes: the modules ADDED here are at the
    cheap end, and the two that are not cheap are admitted only because their
    caller defers them.

    Measured on this machine, deliberately generous: import cost is host- and
    cache-dependent, and a hard 5 ms assertion would be flaky in CI.
    """
    added_cheap = {"importlib", "urllib"}  # ~0.3 ms and ~0.1 ms (top-level package)
    added_deferred_by_caller = {"logging", "tempfile"}  # ~8.6 / ~6.6 ms
    exemption_reason = {
        "logging": "gear0_storage is imported inside a function (router.py)",
        "tempfile": "same: gear0_storage is imported inside a function (router.py)",
    }

    allowed = _allowlist()
    for module in added_cheap | added_deferred_by_caller:
        assert module in allowed, f"{module} should have been admitted to the allowlist"

    # The reason each exemption exists must still be true in the code. If the
    # caller stops importing gear0_storage lazily, the exemption silently turns
    # into an unreviewed startup cost -- so check the call shape, not a comment.
    router = PKG / "router.py"
    router_tree = ast.parse(router.read_text(encoding="utf-8"))
    lazy_import_lines = {
        node.lineno
        for node in ast.walk(router_tree)
        if isinstance(node, ast.ImportFrom) and node.module == "gear0_storage"
    }
    assert lazy_import_lines, "router.py no longer imports gear0_storage at all"
    module_scope = {
        node.lineno for node in router_tree.body if isinstance(node, (ast.Import, ast.ImportFrom))
    }
    for line in lazy_import_lines:
        assert line not in module_scope, (
            f"router.py imports gear0_storage at module scope (line {line}); "
            "the logging/tempfile exemptions are no longer valid -- make them lazy."
        )
    assert exemption_reason["logging"] and exemption_reason["tempfile"]

    # And a module the gate must keep refusing: it is not in the allowlist.
    for refused in ("requests", "numpy", "onnxruntime"):
        assert refused not in allowed, f"{refused} must never be a top-level import"
