# SPDX-License-Identifier: Apache-2.0
"""Guardrails for the intentionally small hardware subset."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compiler"))
from lower import Lower, parse


def lower(body, locals_=""):
    return Lower().compile(parse(f"(fn (args u8 u8 u8) u8 (locals {locals_}) (body {body}))"))


class LowerTests(unittest.TestCase):
    def test_control_flow(self):
        # The conditional exits the inner vs outer block. Only the first path
        # executes the second assignment. Both join at the return.
        ir = lower("""
            (set 3 (eq u8 (copy 2) (const u8 0)))
            (set 4 (copy 0))
            (block (block (if (copy 3) (then (exit 0)) (else (exit 1))))
                   (set 4 (copy 1)))
            (return (copy 4))""", "bool u8")
        self.assertIn("cases=[a, b]", ir)

    def test_unsafe_add(self):
        with self.assertRaisesRegex(ValueError, "overflow"):
            lower("(return (add u8 (copy 0) (copy 1)))")

    def test_unsafe_narrowing(self):
        with self.assertRaisesRegex(ValueError, "overflow"):
            lower("(return (cast u16 u8 (const u16 256)))")

    def test_unsafe_shift(self):
        with self.assertRaisesRegex(ValueError, "shift amount"):
            lower("(return (shl u8 (copy 0) (copy 1)))")

    def test_unsupported_operation(self):
        with self.assertRaisesRegex(ValueError, "unsupported"):
            lower("(return (divide u8 (copy 0) (copy 1)))")

    def test_invalid_exit(self):
        with self.assertRaisesRegex(ValueError, "exit"):
            lower("(block (exit 1))")

    def test_missing_local(self):
        with self.assertRaisesRegex(ValueError, "uninitialized"):
            lower("(return (copy 3))", "u8")

    def test_unsupported_statement(self):
        with self.assertRaisesRegex(ValueError, "unsupported"):
            lower("(unknown) (return (copy 0))")

    def test_loop_limit(self):
        for body in ("", "(exit 0)"):
            with self.assertRaisesRegex(ValueError, "64 visits"):
                lower(f"(loop {body}) (return (copy 0))")

    def test_constant_loop(self):
        for backedge in ("", "(exit 0)"):
            ir = lower(f"""(set 3 (const u8 0))
                (block (loop (if (uge u8 (copy 3) (const u8 8)) (then (exit 1)) (else))
                             (set 3 (add u8 (copy 3) (const u8 1))) {backedge}))
                (return (copy 3))""", "u8")
            self.assertEqual(ir.count(" = add("), 8)
            self.assertNotIn("sel(", ir)

    def test_loop_storage_lifetime(self):
        with self.assertRaisesRegex(ValueError, "uninitialized"):
            lower("""(set 3 (const u8 0))
                (loop (storage 4 u8
                    (if (eq u8 (copy 3) (const u8 0))
                        (then (store 4 u8 (copy 1)) (set 3 (const u8 1)))
                        (else (set 5 (load 4 u8)) (return (copy 5))))))""",
                  "u8 non_null u8")

    def test_mul_bounds(self):
        with self.assertRaisesRegex(ValueError, "overflow"):
            lower("(return (mul u8 (copy 0) (const u8 2)))")
        ir = lower("(return (mul u8 (and u8 (copy 0) (const u8 1)) (const u8 200)))")
        self.assertIn("umul(", ir)

    def test_wrong_signature(self):
        with self.assertRaisesRegex(ValueError, "expects"):
            Lower().compile(parse("(fn (args u8 u8 u8) u8 (locals) (body))"), "crc16_modbus")

    def test_scoped_storage(self):
        ir = lower("""(storage 3 u8 (store 3 u8 (copy 1)) (set 4 (load 3 u8)))
                      (return (copy 4))""", "non_null u8")
        self.assertIn("identity(b)", ir)

    def test_expired_storage(self):
        with self.assertRaisesRegex(ValueError, "invalid scalar access"):
            lower("""(storage 3 u8 (store 3 u8 (copy 1))) (set 4 (load 3 u8))
                     (return (copy 4))""", "non_null u8")


if __name__ == "__main__":
    unittest.main()
