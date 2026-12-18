# Design and verification

## Interface

| Input `op` | Operation | Output `result` |
|---|---|---|
| 0 | ADD | Low 8 bits of a + b |
| 1 | SUB | Low 8 bits of a − b |
| 2 | AND | Bitwise AND of a and b |
| 3 | OR | Bitwise OR of a and b |
| 4 | XOR | Bitwise XOR of a and b |
| 5 | NOT | Bitwise complement of a |
| 6 | SHL | a shifted left by b modulo 8, truncated to 8 bits |
| 7 | SHR | a shifted right by b modulo 8, zero-filled |
| 8–255 | Reserved | Zero |

Addition and subtraction use 16-bit intermediates in Rattle to keep all intermediate values in range. Explicit masking gives the 8-bit wraparound behavior. XLS reduces the arithmetic to 8 bits. The shift amount is always in the range 0 through 7.

## How the translation works

1. [compile.py](../compiler/compile.py) passes the original source bytes to [Export.antt.in](../compiler/Export.antt.in). This module calls the upstream [Rattle reference frontend](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/reference) using AnTT. An empty core crate fills the required first crate slot. The ALU uses only built-in operations. The exporter serializes the relevant MIR constructors into a [JSON representation](../generated/alu.mir.json).
2. [lower.py](../compiler/lower.py) replaces directly addressed scalar temporaries with locals, follows both paths through conditional blocks, and joins their results with multiplexers. It checks integer ranges and emits [XLS IR](../generated/alu.ir). The translator contains no ALU opcode table.
3. XLS runs `opt_main`, checks the [optimized IR](../generated/alu.opt.ir) against the original with `check_ir_equivalence_main`, then runs `codegen_main` in combinational Verilog mode. The saved RTL came from [Google XLS v0.0.0-11520-gb7e7f178a](https://github.com/google/xls/releases/tag/v0.0.0-11520-gb7e7f178a) on Linux x64 via Rosetta. The native Apple Silicon tools from [XLSynth v0.66.0](https://github.com/xlsynth/xlsynth/releases/tag/v0.66.0) produced byte-identical Verilog in a separate run. The setup script selects the corresponding tools on those two platforms.
4. Verilator 5.054 compiled the generated RTL and [independent C++ reference test](../tests/exhaustive.cpp). The [mutation test](../tests/mutation.sh) changes XOR to OR in a temporary copy of the Rattle file and rebuilds. It requires the testbench to catch the first mismatch at `op=4, a=1, b=1`.

## Limits

This experimental backend supports a single function with the fixed positional signature `(u8, u8, u8) -> u8`, scalar integer and Boolean operations, and acyclic control flow. It does not handle general pointers, calls, arrays, loops or pipelines. Exploring both branch paths can be expensive for larger functions. Range checks are conservative.

The reference frontend does not check Rattle contracts or borrows. The `#[total]` annotation has not been proved. XLS checked equivalence across its optimization step only. Exhaustive two-state simulation compares RTL against the independent ALU specification. The project has no end-to-end correctness theorem, timing constraints or physical board test. Yosys checks each mapped result against the RTL using its own cell models.

## Build paths

The setup script puts the upstream checkout and XLS tools in `.tools/`. Set `ALU_WORK` to the same absolute directory when running setup and builds to relocate them. To use existing tools, set `RATTLE_ROOT` to the source checkout, `ANTT` to the executable and `XLS_BIN` to the directory containing the three XLS CLIs. Use `BUILD_DIR` to move the default `build/rtl/` output.

On macOS, AnTT may warn that it cannot read the Linux path `/proc/self/exe`. This disables its cache. The reference frontend still runs. The source mutation test uses a separate build directory and never edits the checked-in design.
