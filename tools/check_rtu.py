#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check the length and wire CRC of saved Modbus RTU frames, one hex frame per line."""
import argparse
import json
import sys


def crc16(data):
    value = 0xffff
    for b in data:
        value ^= b
        for _ in range(8):
            value = (value >> 1) ^ (0xa001 if value & 1 else 0)
    return value


def inspect_frame(frame):
    size = len(frame)
    if not 4 <= size <= 256:
        return {"status": "too_short" if size < 4 else "too_long", "bytes": size}
    expected = crc16(frame[:-2]).to_bytes(2, "little")
    received = frame[-2:]
    if received == expected:
        status = "ok"
    elif received == expected[::-1]:
        status = "crc_bytes_reversed"
    else:
        status = "crc_mismatch"
    return {"status": status, "bytes": size, "expected": expected.hex(" ").upper(),
            "received": received.hex(" ").upper()}


def decode_read(frame):
    """Decode a CRC-checked RTU response to function 03 or 04."""
    unit, function = frame[:2]
    info = {"unit": unit, "function": function}
    if not 1 <= unit <= 247:
        return {**info, "status": "invalid_unit"}
    if function in (0x83, 0x84) and len(frame) == 5:
        return {**info, "status": "exception", "exception": frame[2]}
    if function not in (3, 4):
        return {**info, "status": "unexpected_function"}
    data = frame[3:-2]
    if len(data) != frame[2] or not 2 <= len(data) <= 250 or len(data) % 2:
        return {**info, "status": "invalid_byte_count"}
    registers = [int.from_bytes(data[i:i+2], "big") for i in range(0, len(data), 2)]
    return {**info, "registers": registers}


def print_result(result, as_json):
    if as_json:
        print(json.dumps(result))
        return
    parts = [f"line {result['line']}", result["status"].upper()]
    if "bytes" in result:
        parts.append(f"{result['bytes']} bytes")
    if "expected" in result:
        parts.extend([f"expected {result['expected']}", f"received {result['received']}"])
    if "unit" in result:
        parts.extend([f"unit {result['unit']}", f"function 0x{result['function']:02X}"])
    if "registers" in result:
        parts.append(f"registers {result['registers']}")
    if "exception" in result:
        parts.append(f"exception 0x{result['exception']:02X}")
    print("  ".join(parts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", nargs="?", help="quoted hex frame including CRC (default: stdin)")
    parser.add_argument("--json", action="store_true", help="emit a JSON object for each frame")
    parser.add_argument("--read-response", action="store_true",
                        help="require 03/04 read responses and display raw unsigned registers")
    args = parser.parse_args()
    lines = [args.frame] if args.frame is not None else sys.stdin
    count = failed = code = 0
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        count += 1
        try:
            frame = bytes.fromhex(line)
        except ValueError:
            result = {"status": "invalid_hex"}
            code = 2
        else:
            result = inspect_frame(frame)
            if args.read_response and result["status"] == "ok":
                result.update(decode_read(frame))
        if result["status"] != "ok":
            failed += 1
            code = max(code, 1)
        print_result({"line": number, **result}, args.json)
    if not count:
        print("No frames provided. Supply one hex frame per line.", file=sys.stderr)
        return 2
    if count > 1 and not args.json:
        print(f"{count} frames checked, {failed} failed")
    return code


if __name__ == "__main__":
    sys.exit(main())
