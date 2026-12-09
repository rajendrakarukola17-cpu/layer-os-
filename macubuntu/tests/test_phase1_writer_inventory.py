"""Writer inventory completeness: every signal file must be named in the doc.

Scans celina_pkg for DB/lease/spawn signals and system/systemd for units,
then asserts each basename (or package-relative path) appears in
PHASE1_ADMISSION_ENROLLMENT_CRASH.md. Adding a writer, spawner, or unit
without inventorying it fails here. Text-only scan; no imports of the
scanned modules, so this runs on any platform.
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
    / "PHASE1_ADMISSION_ENROLLMENT_CRASH.md"
)
UNITS_DIR = REPO_ROOT / "system" / "systemd"

SIGNALS = {
    "DB": re.compile(r"sqlite3\.connect\(|init_production_db\("),
    "LEASE": re.compile(r"writer_lease\(|maintenance_lease\("),
    "SPAWN": re.compile(r"subprocess\.Popen\(|os\.fork\(|os\.exec[lv]"),
}


def _doc_text() -> str:
    return DOC.read_text(encoding="utf-8")


def test_every_db_opener_is_inventoried():
    doc = _doc_text()
    missing = []
    for path in sorted(PKG.rglob("*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if SIGNALS["DB"].search(text):
            rel = path.relative_to(PKG).as_posix()
            if path.name not in doc and rel not in doc:
                missing.append(rel)
    assert not missing, f"DB-opening modules missing from inventory doc: {missing}"


def test_every_lease_participant_is_inventoried():
    doc = _doc_text()
    missing = []
    for path in sorted(PKG.rglob("*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if SIGNALS["LEASE"].search(text):
            rel = path.relative_to(PKG).as_posix()
            if path.name not in doc and rel not in doc:
                missing.append(rel)
    assert not missing, f"Lease participants missing from inventory doc: {missing}"


def test_every_process_spawner_is_inventoried():
    doc = _doc_text()
    missing = []
    for path in sorted(PKG.rglob("*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if SIGNALS["SPAWN"].search(text):
            rel = path.relative_to(PKG).as_posix()
            if path.name not in doc and rel not in doc:
                missing.append(rel)
    assert not missing, f"Process spawners missing from inventory doc: {missing}"


def test_every_systemd_unit_is_inventoried():
    doc = _doc_text()
    missing = []
    for path in sorted(UNITS_DIR.rglob("*")):
        if path.is_file() and path.suffix in (".service", ".timer", ".socket"):
            if path.name not in doc:
                missing.append(path.name)
    assert not missing, f"Systemd units missing from inventory doc: {missing}"


def test_install_lock_participants_are_inventoried():
    doc = _doc_text()
    assert ".install.lock" in doc
    assert "ops/lib/common.sh" in doc
    assert "70-feature-celina" in doc
    assert "release_switch.py" in doc
