# Checking Modbus RTU sensor traffic

A sensor log shows a register changing from 42 to 43. Did the value arrive intact? Check the saved bytes first. To make the same integrity check inside an FPGA, place the streaming checker after an RTU framer.

## Try the offline tool

[check_rtu.py](../tools/check_rtu.py) runs locally with Python 3.9+ and the standard library. It accepts one quoted frame or one frame per line on stdin, including both CRC bytes. Write hex pairs with or without spaces. Blank lines are ignored. Split captures at frame boundaries and remove timestamps before processing.

```sh
python3 tools/check_rtu.py --read-response "01 03 02 00 2A 39 9B"
python3 tools/check_rtu.py --read-response "01 03 02 00 2B 39 9B"
```

```text
line 1  OK  7 bytes  expected 39 9B  received 39 9B  unit 1  function 0x03  registers [42]
line 1  CRC_MISMATCH  7 bytes  expected F8 5B  received 39 9B
```

The second sample changes one bit and retains the old checksum. The decoder withholds the affected reading. The mismatch alone cannot tell which byte changed or where the error arose.

For a mixed log of requests and replies, omit `--read-response`. The default checks only frame length and CRC. Use `--read-response` on response-only logs to decode functions 03 and 04. The extra checks cover unit 1–247, byte count, and 1–125 registers. Values are unsigned 16-bit integers in wire order. Use the device's register map and the original request to determine addresses, scaling, signedness and multi-register word order.

```sh
python3 tools/check_rtu.py --read-response --json < examples/sensor-responses.hex
```

The [synthetic capture](../examples/sensor-responses.hex) deliberately returns exit code 1. Each input record produces a JSON object with its original line number. The two valid readings are followed by four diagnostics.

| Line | Status | Interpretation |
|---:|---|---|
| 1 | ok | One holding register, 42 |
| 2 | ok | Two input registers, 250 and 487 |
| 3 | crc_mismatch | Received CRC differs from the calculation |
| 4 | crc_bytes_reversed | Received bytes match the CRC in reverse order |
| 5 | exception | Unit 1 returned exception code 02 (illegal data address) |
| 6 | invalid_byte_count | CRC is correct, but two data bytes arrived where four were declared |

Exit status is 0 if every frame passes, 1 for a failed check or device exception, and 2 for malformed hex, empty input or incorrect command syntax. A malformed line takes precedence over a failed check. Later lines are still processed. The tool opens no serial port or network connection.

## Integrate the hardware

Add [generated/crc16_modbus.v](../generated/crc16_modbus.v) and [rtl/modbus_rtu_rx.v](../rtl/modbus_rtu_rx.v) to a Verilog project. Instantiate `modbus_rtu_rx`. The generated [Rattle function](../src/crc16_modbus.rt) updates a 16-bit CRC for one byte. The handwritten wrapper tracks frame length, stores the CRC and presents one verdict per completed frame.

| Signal | Direction | Meaning |
|---|---|---|
| `clk`, `rst` | In | Rising-edge clock, synchronous active-high reset. Reset before use. |
| `in_valid`, `in_ready` | In, out | A byte transfers on a rising edge with both high. Hold the input stable while stalled. |
| `in_data[7:0]`, `in_last` | In | Start with the address. Include the CRC low byte, then assert last on the CRC high byte. |
| `abort_frame` | In | Drop a partial frame and inhibit input on this edge. A pending result retains its normal handshake. |
| `out_valid`, `out_ready` | Out, in | Consume the verdict at a rising edge with both high. |
| `out_length[8:0]`, `out_length_ok` | Out | Count includes CRC. 257 denotes any length above 256. Acceptable lengths are 4–256 inclusive. |
| `out_residue[15:0]`, `out_ok` | Out | Final CRC including both check bytes. A zero residue and acceptable length set `out_ok`. |

The checker accepts one byte per clock when ready. The verdict becomes valid just after the final input edge. While a verdict is stalled, its fields remain stable and input stalls. The first byte of the next frame can transfer on the edge that consumes the verdict. Reset clears partial data and pending results. Read result fields only while `out_valid` is high.

A UART or external framer must identify frame boundaries. If using a silent interval to close the frame, hold the latest byte until the next byte or timeout determines `in_last`. Abort on framing errors or a dropped byte, then resynchronize before presenting a new frame. A free-running UART needs enough buffering for downstream stalls. The checker stores no payload. Buffer bytes separately if the application must wait for the verdict before using them.

The hardware performs only length and CRC checks. It has no function decoder, request matching, serial timing or authentication. A consistent CRC cannot establish message origin, sensor accuracy or application safety. No live bus, board or physical timing has been tested.

## Reproduce the checks

Install the [simulation and synthesis tools](../README.md#reproduce-the-lut-counts) and run from the repository root.

```sh
./run.sh modbus --rtl-only
python3 synth/measure.py --design crc16_modbus --check
python3 synth/measure.py --design modbus_rtu_rx --check
```

Use `./prepare.sh` and `./run.sh modbus` to regenerate the entire path from Rattle into `build/modbus/`. To skip the Rattle build, use `./prepare.sh --xls-only` and `./run.sh modbus --from-ir`.

[Verilator](../tests/modbus.cpp) checks all 16,777,216 seed/byte inputs using an independent left-shifting register and the normal polynomial. It then checks [1,079 frames](../generated/modbus-results.txt) including single-bit flips at every position of a known request, a reversed checksum, length boundaries, randomized data, idle cycles, backpressure, abort and reset.

| Design | Xilinx 7-series | Lattice iCE40 HX | Verification |
|---|---:|---:|---|
| [CRC update](../generated/crc16_modbus.synthesis.json) | 19 LUTs | 19 LUTs | Exhaustive simulation and mapped SAT equivalence |
| [Complete checker](../generated/modbus_rtu_rx.synthesis.json) | 61 LUTs, 51 FFs | 74 LUTs, 51 FFs | Cycle simulation and Yosys structural checks |

The second row already includes the first. Counts precede placement and routing and exclude the UART and framer. The registered checker has no mapped equivalence proof. See [synthesis details](synthesis.md).

## Protocol references

- [Modbus over Serial Line, section 2.5.1](https://www.modbus.org/docs/Modbus_over_serial_line_V1.pdf#page=13) specifies RTU framing, the 256-byte limit and low-byte-first CRC order.
- [Modbus Application Protocol, sections 6.3 and 6.4](https://www.modbus.org/docs/Modbus_Application_Protocol_V1_1b3.pdf#page=15) defines register response layouts. Each 16-bit register arrives high byte first.
- [CRC-16/MODBUS catalogue entry](https://reveng.sourceforge.io/crc-catalogue/16.htm#crc.cat.crc-16-modbus) specifies the 0xFFFF initial state, reflected polynomial 0xA001 (normal 0x8005), zero final XOR and zero residue. The check value for ASCII `123456789` is 0x4B37.
