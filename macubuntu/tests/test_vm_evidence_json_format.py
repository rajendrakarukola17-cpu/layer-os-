"""Require archived VM evidence files named JSON to be strict JSON."""

import json
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
VM_EVIDENCE_DIR = REPOSITORY_ROOT / "docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16"


class TestVmEvidenceJsonFormat(unittest.TestCase):
    def test_json_evidence_files_are_strict_json(self):
        evidence_files = sorted(VM_EVIDENCE_DIR.glob("*.json"))
        self.assertTrue(evidence_files, "expected archived VM JSON evidence files")

        for evidence_file in evidence_files:
            with self.subTest(evidence_file=evidence_file.name):
                evidence = json.loads(evidence_file.read_text(encoding="utf-8"))
                if evidence_file.name in {
                    "v5_gear05_owned_lifecycle.json",
                    "v9_gear05_latch_persistence.json",
                }:
                    self.assertEqual(evidence.get("campaign_result"), "PASS")


if __name__ == "__main__":
    unittest.main()
