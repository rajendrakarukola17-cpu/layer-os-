"""Fast-path simple arithmetic without changing symbolic math semantics."""
import builtins
import json
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from celina_pkg import l0_cache


@pytest.mark.parametrize("expression,expected", [
    ("2 + 3 * 4", "14"),
    ("(7 - 11) * 5", "-20"),
    ("-(-7 + 3)", "4"),
    ("+2 * (8 - 3)", "10"),
    (" 0 - 0 ", "0"),
    ("12345678901234567890 * 99", "1222222211222222221110"),
])
def test_simple_integer_arithmetic_does_not_import_sympy(monkeypatch, expression, expected):
    original = builtins.__import__
    def tracked(name, *args, **kwargs):
        if name == "sympy" or name.startswith("sympy."):
            pytest.fail("simple integer arithmetic should not import sympy")
        return original(name, *args, **kwargs)
    monkeypatch.setattr(builtins, "__import__", tracked)
    assert l0_cache._safe_eval_math(expression) == expected


@pytest.mark.parametrize("expression", ["1/2", "2**10", "2^10", "7%3", "3.5 + 1", "100//3"])
def test_other_arithmetic_keeps_existing_sympy_path(monkeypatch, expression):
    seen = []
    def sympify(value):
        seen.append(value)
        return "sympy fixture result"
    monkeypatch.setitem(sys.modules, "sympy", SimpleNamespace(sympify=sympify))
    assert l0_cache._safe_eval_math(expression) == "sympy fixture result"
    assert seen == [expression.replace("^", "**")]


def test_check_cold_subprocess_simple_math_without_sympy(tmp_path):
    script = '''
import json, sys
from pathlib import Path
from celina_pkg import l0_cache
p = Path(sys.argv[1])
r = l0_cache.check("2 + 3 * 4", db_path=p / "missing.db", telemetry_db_path=p / "telemetry.db")
print(json.dumps({"answer": r.content, "source": r.source, "sympy_loaded": "sympy" in sys.modules}))
'''
    p = subprocess.run([sys.executable, "-c", script, str(tmp_path)], env=dict(os.environ),
                       text=True, capture_output=True, check=True, timeout=15)
    result = json.loads(p.stdout)
    assert result == {"answer": "14", "source": "L0:math", "sympy_loaded": False}


def test_exact_cache_still_precedes_arithmetic(tmp_path, monkeypatch):
    db = tmp_path / "exact.db"
    l0_cache.store_exact("2 + 3", "cached fixture", db_path=db)
    monkeypatch.setattr(l0_cache, "_safe_eval_math", lambda _: pytest.fail("cache must win"))
    result = l0_cache.check("2 + 3", db_path=db, telemetry_db_path=tmp_path / "telemetry.db")
    assert result.content == "cached fixture" and result.source == "L0:exact"


@pytest.mark.parametrize("expression", ["9" * 80 + "+1", "+".join(["1"] * 40), "1" * 129])
def test_fast_path_limits_defer_to_existing_math(monkeypatch, expression):
    seen = []
    monkeypatch.setitem(sys.modules, "sympy", SimpleNamespace(
        sympify=lambda value: seen.append(value) or "sympy fixture result"))
    assert l0_cache._safe_eval_math(expression) == "sympy fixture result"
    assert seen == [expression]


def test_invalid_syntax_still_defers(monkeypatch):
    seen = []
    monkeypatch.setitem(sys.modules, "sympy", SimpleNamespace(
        sympify=lambda value: seen.append(value) or "sympy fixture result"))
    assert l0_cache._safe_eval_math("1 ++* 2") == "sympy fixture result"
    assert seen == ["1 ++* 2"]


@pytest.mark.parametrize("expression", ["__import__('os')", "True+1", "f(2)", "2e9", "[1]"])
def test_math_filter_still_refuses_non_arithmetic_syntax(monkeypatch, expression):
    def forbidden(*_):
        pytest.fail("filtered input must not reach sympy")
    monkeypatch.setitem(sys.modules, "sympy", SimpleNamespace(sympify=forbidden))
    assert l0_cache._safe_eval_math(expression) is None
