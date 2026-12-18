# SPDX-License-Identifier: Apache-2.0
"""Quick consistency checks that need only the standard library."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "generated"
sys.path.insert(0, str(ROOT / "compiler"))
from lower import Lower


class Snapshots(unittest.TestCase):
    def test_saved_mir_produces_saved_xls(self):
        mir = json.loads((GEN / "alu.mir.json").read_text())
        self.assertEqual(Lower().compile(mir), (GEN / "alu.ir").read_text())

    def test_synthesis_report_covers_saved_verilog(self):
        report = json.loads((GEN / "synthesis.json").read_text())
        self.assertEqual(report["rtl_sha256"], hashlib.sha256((GEN / "alu.v").read_bytes()).hexdigest())
        self.assertEqual(set(report["targets"]), {"xc7", "ice40", "lut4", "lut6"})
        for name, data in report["targets"].items():
            with self.subTest(target=name):
                self.assertEqual(data["rtl_equivalence"], "pass")
                count = sum(n for kind, n in data["cells"].items() if "lut" in kind.lower())
                self.assertEqual(data["lut_count"], count)
                self.assertGreater(count, 0)
