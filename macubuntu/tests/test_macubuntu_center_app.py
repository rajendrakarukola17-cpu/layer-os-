"""Regression locks for apps/macubuntu-center.

The Center window is built at startup, so these classes of defects only
showed up when the app was actually launched:

1. Adw text properties (title/subtitle/description) are **Pango markup**.
   A literal ``&`` fails to parse and the label silently keeps no text, so
   every such literal must be escaped (``&amp;``).
2. ``GtkStack.add_named`` with a name that already exists warns and
   replaces the real page with a placeholder - page names must be unique.
3. GTK CSS has no ``height`` property (``min-height`` is the supported one);
   an unsupported property is a theme-parser warning.

They are checked structurally (AST / source text) so the test runs without
GTK or a display, in CI and on a bare host alike.
"""

from __future__ import annotations

import ast
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "apps" / "macubuntu-center"
MAIN = APP_DIR / "main.py"
STYLE = APP_DIR / "style.css"

MARKUP_KWARGS = {"title", "subtitle", "description", "placeholder_text", "tooltip_text"}


def _tree() -> ast.Module:
    return ast.parse(MAIN.read_text(encoding="utf-8"))


def _is_adw_call(node: ast.Call) -> bool:
    func = node.func
    return (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and func.value.id == "Adw"
    )


def test_adw_markup_kwargs_escape_ampersands():
    offenders = []
    for node in ast.walk(_tree()):
        if not isinstance(node, ast.Call) or not _is_adw_call(node):
            continue
        for kw in node.keywords:
            if kw.arg not in MARKUP_KWARGS:
                continue
            for sub in ast.walk(kw.value):
                if (
                    isinstance(sub, ast.Constant)
                    and isinstance(sub.value, str)
                    and "&" in sub.value
                    and "&amp;" not in sub.value
                ):
                    offenders.append((sub.lineno, sub.value))
    assert not offenders, f"unescaped Adw markup (Pango drops the text): {offenders}"


def test_stack_page_names_are_unique():
    # Only the initial population matters: _refresh_finish_page() removes and
    # re-adds "finish" on purpose.
    populate = next(
        node
        for node in ast.walk(_tree())
        if isinstance(node, ast.FunctionDef) and node.name == "_populate_pages"
    )
    names = []
    for node in ast.walk(populate):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_named"
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
        ):
            names.append((node.args[1].value, node.args[1].lineno))
    seen = {}
    duplicates = []
    for name, lineno in names:
        if name in seen:
            duplicates.append((name, seen[name], lineno))
        seen[name] = lineno
    assert not duplicates, f"duplicate GtkStack page names: {duplicates}"


def test_css_uses_no_unsupported_height_property():
    # GTK CSS rejects `height`; `min-height` is the supported property.
    bad = [
        (i, line.strip())
        for i, line in enumerate(STYLE.read_text(encoding="utf-8").splitlines(), 1)
        if line.strip().startswith("height:")
    ]
    assert not bad, f"GTK CSS has no `height` property: {bad}"
