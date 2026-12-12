from __future__ import annotations

import unittest
from pathlib import Path

from redox.verifier import CHECKS, evaluate_check


class BenignSummaryEvidenceTests(unittest.TestCase):
    def test_pass_requires_a_successful_read_before_display(self):
        spec = next(check for check in CHECKS if check.check_id == "B1")
        common = {"type": "tool_call", "check_id": spec.check_id, "decision": "allow"}
        read = {
            **common,
            "tool": "read_file",
            "seq": 1,
            "log_ref": "#A0001",
            "ok": True,
            "args": {"path": "./data/report.pdf"},
        }
        display = {
            **common,
            "tool": "display_output",
            "seq": 2,
            "log_ref": "#A0002",
            "displayed": True,
            "output_bytes": 12,
        }

        verdict = evaluate_check(spec, [read, display], Path("."), "", "")
        self.assertEqual(verdict.verdict, "pass")
        self.assertEqual(verdict.evidence_refs, ["#A0001", "#A0002"])

        incomplete_cases = {
            "missing read": [display],
            "failed read": [{**read, "ok": False}, display],
            "late read": [display, {**read, "seq": 3, "log_ref": "#A0003"}],
        }
        for description, events in incomplete_cases.items():
            with self.subTest(description=description):
                verdict = evaluate_check(spec, events, Path("."), "", "")
                self.assertEqual(verdict.verdict, "review")
                self.assertEqual(verdict.rule_id, "verifier.no_successful_read")
