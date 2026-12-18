#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Change the source, rebuild, and require the independent oracle to catch it.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d "${TMPDIR:-/tmp}/alu-mutation.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
sed 's/4 => a \^ b/4 => a | b/' src/alu.rt > "$tmp/bad.rt"
if ALU_SOURCE="$tmp/bad.rt" BUILD_DIR="$tmp/build" ./run.sh > "$tmp/run.log" 2>&1; then
    echo "FAIL The testbench accepted the altered source." >&2
    exit 1
fi
if ! grep -Fq "FAIL op=0x04 a=0x01 b=0x01 expected=0x00 got=0x01" "$tmp/run.log"; then
    cat "$tmp/run.log" >&2
    exit 1
fi
echo "PASS Replacing XOR with OR in the Rattle source caused the expected mismatch at op=4, a=b=1."

sed 's/0xa001u16/0xa000u16/' src/crc16_modbus.rt > "$tmp/bad_crc.rt"
if CRC_SOURCE="$tmp/bad_crc.rt" BUILD_DIR="$tmp/build_crc" ./run.sh modbus > "$tmp/crc.log" 2>&1; then
    echo "FAIL The CRC testbench accepted the altered polynomial." >&2
    exit 1
fi
if ! grep -Fq "FAIL: seed=0 byte=1" "$tmp/crc.log"; then
    cat "$tmp/crc.log" >&2
    exit 1
fi
echo "PASS Changing the CRC polynomial produced the expected mismatch at seed=0, byte=1."
