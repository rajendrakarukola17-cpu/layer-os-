"""Storage inventory completeness: every DB opener and .db literal named.

Scans celina_pkg for DB-open signals and the storage/export modules for
.db filename literals, then asserts each is named in
PHASE1_STORAGE_OWNERSHIP.md. Adding a store without inventorying its
owner, root, and backup coverage fails here. Text-only; runs anywhere.
"""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PKG = REPO_ROOT / "features" / "celina" / "celina_pkg"
DOC = (
    REPO_ROOT
    / "features"
    / "celina"
    / "docs"
    / "PHASE1_STORAGE_OWNERSHIP.md"
)

DB_SIGNAL = re.compile(r"sqlite3\.connect\(|init_production_db\(")
DB_LITERAL = re.compile(r"[A-Za-z0-9_.-]+\.db(?![A-Za-z0-9_])")
LITERAL_SOURCES = ["gear0_storage.py", "state_ops.py", "config.py", "gear0.py", "memory.py"]


def _doc_text() -> str:
    return DOC.read_text(encoding="utf-8")


def test_every_db_opener_is_inventoried():
    doc = _doc_text()
    missing = []
    for path in sorted(PKG.rglob("*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if DB_SIGNAL.search(text):
            rel = path.relative_to(PKG).as_posix()
            if path.name not in doc and rel not in doc:
                missing.append(rel)
    assert not missing, f"DB-opening modules missing from storage inventory: {missing}"


def test_every_db_filename_literal_is_inventoried():
    doc = _doc_text()
    missing = set()
    for name in LITERAL_SOURCES:
        text = (PKG / name).read_text(encoding="utf-8")
        for literal in DB_LITERAL.findall(text):
            if literal not in doc:
                missing.add(literal)
    assert not missing, f".db literals missing from storage inventory: {sorted(missing)}"
