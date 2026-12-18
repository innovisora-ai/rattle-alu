<div align="center">

# Rattle ALU

**Compile Rattle into FPGA logic with Google XLS. Check Modbus RTU sensor frames or try the 8-bit ALU.**

[![CI](https://github.com/innovisora-ai/rattle-alu/actions/workflows/ci.yml/badge.svg)](https://github.com/innovisora-ai/rattle-alu/actions/workflows/ci.yml)
[![Apache 2.0](https://img.shields.io/badge/license-Apache_2.0-blue.svg)](LICENSE)
[![Verilator results](https://img.shields.io/badge/Verilator-16%2C777%2C216_passed-20824a.svg)](generated/results.txt)
[![Yosys mappings](https://img.shields.io/badge/Yosys-4_mappings_checked-345995.svg)](generated/synthesis.json)

[Modbus guide](docs/modbus.md) · [Rattle sources](src) · [Generated Verilog](generated) · [Architecture](docs/architecture.md)

</div>

This independent compiler uses Anthropic's Rattle reference frontend, translates scalar MIR into XLS IR and emits combinational Verilog. Both examples run directly in logic without a soft CPU. A handwritten wrapper adds clocked state to the Modbus checker.

## Check a sensor reading

From a checkout, use Python 3.9+ to check a saved Modbus RTU reply. No packages, hardware or FPGA tools are needed.

```sh
python3 tools/check_rtu.py --read-response "01 03 02 00 2A 39 9B"
```

```text
line 1  OK  7 bytes  expected 39 9B  received 39 9B  unit 1  function 0x03  registers [42]
```

Change `2A` to `2B` and the tool reports a CRC mismatch instead of returning a reading. Pipe one hex frame per line into the tool to check a whole capture. Use `--json` for JSON Lines and omit `--read-response` to check only length and CRC.

The [Modbus guide](docs/modbus.md) includes [sample responses](examples/sensor-responses.hex), error examples and the hardware interface. The [Rattle CRC update](src/crc16_modbus.rt) consumes one byte at a time. The [streaming checker](rtl/modbus_rtu_rx.v) accepts externally framed bytes and reports length and CRC status. The offline Python tool also decodes register values.

| Modbus hardware | Xilinx 7-series | Lattice iCE40 HX |
|---|---:|---:|
| [CRC update alone](generated/crc16_modbus.synthesis.json) | 19 LUTs | 19 LUTs |
| [Checker including CRC](generated/modbus_rtu_rx.synthesis.json) | 61 LUTs, 51 flip-flops | 74 LUTs, 51 flip-flops |

Verilator checked every possible 16-bit CRC state and 8-bit byte, plus [1,079 frames](generated/modbus-results.txt). The checker needs an external UART and frame boundaries. All hardware numbers are synthesis estimates before placement and routing.

## How much FPGA logic does the ALU use?

The [ALU](src/alu.rt) takes two 8-bit operands and an 8-bit opcode and returns an 8-bit result. It needs no clock or reset.

| Yosys target | Mapped LUTs | Other logic | RTL equivalence |
|---|---:|---|---|
| Xilinx 7-series | **92** | 4 CARRY4 | Pass |
| Lattice iCE40 HX | **132** | 27 SB_CARRY | Pass |
| Generic 4-input LUTs | 150 | None | Pass |
| Generic 6-input LUTs | 78 | None | Pass |

Yosys 0.72 mapped the same [Verilog](generated/alu.v) four ways. The 7-series total includes 24 LUT2, 11 LUT3, 16 LUT4, 28 LUT5 and 13 LUT6 primitives. None of the mappings uses flip-flops, RAM or DSP blocks. These are synthesis counts before packing, placement and routing. See [measurement details](docs/synthesis.md) for the commands and interpretation.

## Try the saved designs

For a quick simulation, install Verilator 5, Make, a C++ compiler and Python 3. For example, use `brew install verilator` on macOS with Xcode command line tools, or install `verilator build-essential python3` on Ubuntu.

```sh
git clone https://github.com/innovisora-ai/rattle-alu.git
cd rattle-alu
./run.sh --rtl-only
./run.sh modbus --rtl-only
```

The independent [ALU testbench](tests/exhaustive.cpp) checks 65,536 operand pairs for each opcode. Opcodes 0–7 implement ADD, SUB, AND, OR, XOR, NOT, logical left shift and logical right shift, respectively. Arithmetic wraps modulo 256 and shifts use the low three bits of the second operand. All other opcodes return zero.

```text
PASS 16777216 / 16777216 input combinations, 0 mismatches
```

## Reproduce the LUT counts

Use Python 3.12 with venv and pip. The pinned YoWASP package runs Yosys and ABC without a vendor toolchain.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes --only-binary=:all: -r synth/requirements.txt
python synth/measure.py --check
python synth/measure.py --design crc16_modbus --check
python synth/measure.py --design modbus_rtu_rx --check
```

Results, netlists and logs appear under `build/synth/` for the ALU and `build/synth-<design>/` for Modbus. The command fails on an unsuccessful proof or a difference from the [saved reports](generated). SAT checks apply to combinational designs only. To try a locally installed version, use `python3 synth/measure.py --yosys yosys` and compare the resulting report manually.

## Rebuild from Rattle

Use a trusted checkout on Linux x86-64 or Apple Silicon macOS with Git, curl, tar, Python 3.9+, Rust via rustup and the simulation tools above. Read [SECURITY.md](SECURITY.md) before running build scripts. Setup fetches the pinned Rattle source, builds AnTT and verifies the XLS downloads. Allow several minutes on the first build.

```sh
./prepare.sh
./run.sh
./run.sh modbus
python3 -B -m unittest discover -s tests -v
./tests/mutation.sh
python3 synth/measure.py --rtl build/rtl/alu.v --check
```

The last command uses the synthesis environment above. Full builds write new artifacts to `build/rtl/` and `build/modbus/`. The mutation tests change the ALU operation and the CRC polynomial in temporary Rattle files and require both errors to be detected. For a faster build from saved XLS IR, use `./prepare.sh --xls-only`, then `./run.sh --from-ir` or `./run.sh modbus --from-ir`. The [rebuild workflow](.github/workflows/rebuild.yml) is available on demand for trusted main-branch revisions.

## Scope

This is an independent research prototype with two interface presets, unsigned integer operations and bounded loop expansion. The reference frontend does not prove Rattle contracts. XLS checks optimization equivalence, Verilator compares the RTL with a separate specification and Yosys checks the combinational mappings. Those checks leave the source-to-IR translation and physical implementation outside the proof. No physical board has been tested.

[Contributing](CONTRIBUTING.md) · [Private reporting](SECURITY.md) · [Changelog](CHANGELOG.md) · [Apache-2.0](LICENSE) · [Attribution](THIRD_PARTY.md)
