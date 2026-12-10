"""VM evidence plan completeness guard (text-only).

The plan (PHASE1_VM_EVIDENCE_PLAN.md) is design-only: this guard pins
that every claim row V1-V15 and prerequisite P1-P4 is present, the
not-executed disclaimer survives edits, and every repo path the plan
references actually exists — so the plan cannot silently rot into
pointing at renamed/missing harnesses or docs. It does NOT execute
any VM procedure.
"""
import re
from pathlib import Path

MACUBUNTU = Path(__file__).resolve().parent.parent
PLAN = MACUBUNTU / "features" / "celina" / "docs" / "PHASE1_VM_EVIDENCE_PLAN.md"
REPO = MACUBUNTU.parent


def _doc() -> str:
    return PLAN.read_text(encoding="utf-8")


def test_plan_covers_all_claims_and_prerequisites():
    doc = _doc()
    for n in range(1, 16):
        assert re.search(rf"^\| V{n} \|", doc, re.M), f"claim V{n} missing from plan"
    for n in range(1, 5):
        assert re.search(rf"^\| P{n} \|", doc, re.M), f"prerequisite P{n} missing from plan"
    for phase in ("Phase A", "Phase B", "Phase C", "Phase D"):
        assert phase in doc, f"{phase} sequencing missing"


def test_plan_disclaimer_and_references_intact():
    doc = _doc()
    assert "nothing here has been executed" in doc
    assert "No production wiring is approved by this document" in doc
    referenced = [
        REPO / "docs" / "VM_HARDWARE_VERIFICATION_CHECKLIST.md",
        MACUBUNTU / "tools" / "vm-verification-checklist.sh",
        MACUBUNTU / "tools" / "hardware-release-gate.sh",
        MACUBUNTU / "features" / "celina" / "celina_pkg" / "l1_retirement.py",
        MACUBUNTU / "features" / "celina" / "celina_pkg" / "backup_validation.py",
    ]
    for path in referenced:
        assert path.is_file(), f"plan references missing file: {path.relative_to(REPO)}"
