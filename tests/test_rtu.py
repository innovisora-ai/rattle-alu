# SPDX-License-Identifier: Apache-2.0
"""Synthetic RTU captures and CLI behavior."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from check_rtu import crc16, decode_read, inspect_frame


def run_tool(*args, capture=""):
    return subprocess.run([sys.executable, str(ROOT / "tools/check_rtu.py"), *args],
                          input=capture, text=True, capture_output=True, check=False)


def packet(body):
    return body + crc16(body).to_bytes(2, "little")


class TestRTU(unittest.TestCase):
    def test_known_values(self):
        self.assertEqual(crc16(b"123456789"), 0x4b37)
        request = bytes.fromhex("01 03 00 00 00 0A C5 CD")
        self.assertEqual(crc16(request), 0)
        self.assertEqual(inspect_frame(request)["status"], "ok")
        self.assertEqual(inspect_frame(request[:-1])["status"], "crc_mismatch")

    def test_length_bounds(self):
        for size in (2, 3, 4, 255, 256, 257, 1024):
            with self.subTest(size=size):
                frame = packet(bytes(size - 2))
                self.assertEqual(inspect_frame(frame)["status"] == "ok", 4 <= size <= 256)

    def test_read_bounds(self):
        frame = packet(bytes([247, 4, 250]) + bytes.fromhex("ABCD") * 125)
        self.assertEqual(decode_read(frame)["registers"], [0xabcd] * 125)
        for body in ("010400", "010401ff", "010402ff", "010402ffff00", "010403ff00ff"):
            self.assertEqual(decode_read(packet(bytes.fromhex(body)))["status"], "invalid_byte_count")
        self.assertEqual(decode_read(packet(bytes([1, 4, 252]) + bytes(252)))["status"],
                         "invalid_byte_count")
        for unit in (0, 248, 255):
            self.assertEqual(decode_read(packet(bytes([unit, 3, 2, 0, 1])))["status"], "invalid_unit")
        self.assertEqual(decode_read(packet(bytes([1, 1, 1, 1])))["status"], "unexpected_function")

    def test_sample(self):
        sample = (ROOT / "examples/sensor-responses.hex").read_text()
        output = run_tool("--read-response", "--json", capture=sample)
        self.assertEqual(output.returncode, 1)
        results = [json.loads(line) for line in output.stdout.splitlines()]
        self.assertEqual([r["status"] for r in results],
                         ["ok", "ok", "crc_mismatch", "crc_bytes_reversed",
                          "exception", "invalid_byte_count"])
        self.assertEqual(results[0]["registers"], [42])
        self.assertEqual(results[1]["registers"], [250, 487])
        self.assertEqual(results[2]["expected"], "F8 5B")
        self.assertEqual(results[4]["exception"], 2)
        for result in results[2:]:
            self.assertNotIn("registers", result)

    def test_default_mode(self):
        reply = run_tool("010302002a399b")
        self.assertEqual(reply.returncode, 0)
        self.assertIn("OK", reply.stdout)
        self.assertNotIn("42", reply.stdout)
        self.assertEqual(run_tool("01 03 02 00 2B 39 9B").returncode, 1)
        self.assertEqual(run_tool("01 83 02 C0 F1").returncode, 0)

    def test_invalid_input(self):
        self.assertEqual(run_tool(capture="  \n").returncode, 2)
        reply = run_tool(capture="\n01 gg 0\n0\n01 00\n01 03 02 00 2A 39 9B\n")
        self.assertEqual(reply.returncode, 2)
        self.assertIn("line 2  INVALID_HEX", reply.stdout)
        self.assertIn("line 5  OK", reply.stdout)
        self.assertIn("4 frames checked, 3 failed", reply.stdout)
