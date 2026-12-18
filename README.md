<div align="center">

# Rattle ALU

**Compile an 8-bit Rattle function into FPGA logic with Google XLS.**

[![CI](https://github.com/innovisora-ai/rattle-alu/actions/workflows/ci.yml/badge.svg)](https://github.com/innovisora-ai/rattle-alu/actions/workflows/ci.yml)
[![Apache 2.0](https://img.shields.io/badge/license-Apache_2.0-blue.svg)](LICENSE)
[![Verilator results](https://img.shields.io/badge/Verilator-16%2C777%2C216_passed-20824a.svg)](generated/results.txt)
[![Yosys mappings](https://img.shields.io/badge/Yosys-4_mappings_checked-345995.svg)](generated/synthesis.json)

[Source](src/alu.rt) · [Generated Verilog](generated/alu.v) · [Synthesis data](generated/synthesis.json) · [Architecture](docs/architecture.md)

</div>

This small hardware compiler uses Anthropic's Rattle reference frontend, translates scalar MIR into XLS IR and emits a combinational Verilog module. It needs no CPU, clock or reset. The example takes two 8-bit operands and an 8-bit opcode and returns an 8-bit result.

```text
alu.rt  →  Rattle MIR  →  XLS IR  →  optimized IR  →  alu.v
                                                        ├─ Verilator  →  exhaustive simulation
                                                        └─ Yosys      →  mapping and SAT equivalence
```

## How much FPGA logic does it use?

| Yosys target | Mapped LUTs | Other logic | RTL equivalence |
|---|---:|---|---|
| Xilinx 7-series | **92** | 4 CARRY4 | Pass |
| Lattice iCE40 HX | **132** | 27 SB_CARRY | Pass |
| Generic 4-input LUTs | 150 | None | Pass |
| Generic 6-input LUTs | 78 | None | Pass |

Yosys 0.72 mapped the same [Verilog](generated/alu.v) four ways. The 7-series total includes 24 LUT2, 11 LUT3, 16 LUT4, 28 LUT5 and 13 LUT6 primitives. None of the mappings uses flip-flops, RAM or DSP blocks. These are synthesis counts before packing, placement and routing. See [measurement details](docs/synthesis.md) for the commands and interpretation.

## Try the saved design

For a quick simulation, install Verilator 5, Make, a C++ compiler and Python 3. For example, use `brew install verilator` on macOS with Xcode command line tools, or install `verilator build-essential python3` on Ubuntu.

```sh
git clone https://github.com/innovisora-ai/rattle-alu.git
cd rattle-alu
./run.sh --rtl-only
```

The independent [C++ testbench](tests/exhaustive.cpp) checks 65,536 operand pairs for each opcode. Opcodes 0–7 implement ADD, SUB, AND, OR, XOR, NOT, logical left shift and logical right shift, respectively. Arithmetic wraps modulo 256 and shifts use the low three bits of the second operand. All other opcodes return zero.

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
```

Results, netlists and logs appear under `build/synth/`. The command fails on an unsuccessful proof or a difference from the [saved report](generated/synthesis.json). To try a locally installed version, use `python3 synth/measure.py --yosys yosys` and compare the resulting report manually.

## Rebuild from Rattle

Use a trusted checkout on Linux x86-64 or Apple Silicon macOS with Git, curl, tar, Python 3.9+, Rust via rustup and the simulation tools above. Read [SECURITY.md](SECURITY.md) before running build scripts. Setup fetches the pinned Rattle source, builds AnTT and verifies the XLS downloads. Allow several minutes on the first build.

```sh
./prepare.sh
./run.sh
python3 -B -m unittest discover -s tests -v
./tests/mutation.sh
python3 synth/measure.py --rtl build/rtl/alu.v --check
```

The last command uses the synthesis environment above. Full builds read [src/alu.rt](src/alu.rt) and write new artifacts to `build/rtl/`. The mutation test changes XOR to OR in a temporary source copy and requires the testbench to detect it. The [rebuild workflow](.github/workflows/rebuild.yml) is available on demand for trusted main-branch revisions.

## Scope

This is an independent research prototype with a fixed interface, unsigned integer operations and acyclic control flow. The reference frontend does not prove Rattle contracts. XLS checks optimization equivalence, Verilator compares the RTL with a separate specification and Yosys checks technology mapping. Those checks leave the source-to-IR translation and physical implementation outside the proof. No physical board has been tested.

[Contributing](CONTRIBUTING.md) · [Private reporting](SECURITY.md) · [Changelog](CHANGELOG.md) · [Apache-2.0](LICENSE) · [Attribution](THIRD_PARTY.md)
