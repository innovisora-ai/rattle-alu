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
from lower import Lower, SIGNATURES


class Snapshots(unittest.TestCase):
    def test_saved_mir_produces_saved_xls(self):
        for top in SIGNATURES:
            with self.subTest(top=top):
                mir = json.loads((GEN / f"{top}.mir.json").read_text())
                self.assertEqual(Lower().compile(mir, top), (GEN / f"{top}.ir").read_text())

    def test_synthesis_report_covers_saved_verilog(self):
        for top in ("alu", "crc16_modbus", "modbus_rtu_rx"):
            stream = top == "modbus_rtu_rx"
            saved = "synthesis.json" if top == "alu" else f"{top}.synthesis.json"
            report = json.loads((GEN / saved).read_text())
            rtl = (GEN / ("crc16_modbus.v" if stream else f"{top}.v")).read_bytes()
            if stream:
                rtl += b"\n" + (ROOT / "rtl/modbus_rtu_rx.v").read_bytes()
            self.assertEqual(report["rtl_sha256"], hashlib.sha256(rtl).hexdigest())
            targets = {"xc7", "ice40"} if stream else {"xc7", "ice40", "lut4", "lut6"}
            self.assertEqual(set(report["targets"]), targets)
            for name, data in report["targets"].items():
                with self.subTest(top=top, target=name):
                    self.assertEqual(data["rtl_equivalence"], "not_run" if stream else "pass")
                    count = sum(n for kind, n in data["cells"].items() if "lut" in kind.lower())
                    self.assertEqual(data["lut_count"], count)
                    self.assertGreater(count, 0)
