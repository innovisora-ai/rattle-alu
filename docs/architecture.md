# Design and verification

## ALU interface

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

1. [compile.py](../compiler/compile.py) passes the original source bytes to [Export.antt.in](../compiler/Export.antt.in). This module calls the upstream [Rattle reference frontend](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/reference) using AnTT. An empty core crate fills the required first crate slot. Both examples use only built-in operations. The exporter serializes the relevant MIR constructors into a [JSON representation](../generated/alu.mir.json).
2. [lower.py](../compiler/lower.py) replaces directly addressed scalar temporaries with locals, follows both paths through conditional blocks, and joins their results with multiplexers. It checks integer ranges and emits [XLS IR](../generated/alu.ir). The translator contains no ALU opcode table.
3. XLS runs `opt_main`, checks the [optimized IR](../generated/alu.opt.ir) against the original with `check_ir_equivalence_main`, then runs `codegen_main` in combinational Verilog mode. The original ALU RTL came from [Google XLS v0.0.0-11520-gb7e7f178a](https://github.com/google/xls/releases/tag/v0.0.0-11520-gb7e7f178a) on Linux x64 via Rosetta. The native Apple Silicon tools from [XLSynth v0.66.0](https://github.com/xlsynth/xlsynth/releases/tag/v0.66.0) produced byte-identical Verilog in a separate run. The setup script selects the corresponding tools on those two platforms.
4. Verilator 5.054 compiled the generated RTL and [independent C++ reference test](../tests/exhaustive.cpp). The [ALU mutation test](../tests/mutation.sh) changes XOR to OR in a temporary copy of the Rattle file and rebuilds. It requires the testbench to catch the first mismatch at `op=4, a=1, b=1`.

## CRC interface and loop expansion

The [CRC kernel](../src/crc16_modbus.rt) accepts `seed: u16` and `data: u8` and returns a `u16`. The frontend emits [typed MIR](../generated/crc16_modbus.mir.json). The translator folds exact comparisons of the counter and expands the loop into eight copies of its body. Multiplication by 0xA001 is safe because the masking operation bounds the other operand to 0 or 1. XLS simplifies the [IR](../generated/crc16_modbus.ir) to [combinational logic](../generated/crc16_modbus.v). A separate [clocked wrapper](../rtl/modbus_rtu_rx.v) holds frame state. See the [Modbus guide](modbus.md) for port timing and tests.

A loop restarts on fallthrough or an exit targeting the loop. An exit targeting an enclosing block can leave the loop. Reentering scoped storage invalidates its previous contents. The lowering pass limits the entire function to 64 loop visits across paths, including final guard checks, and 200,000 execution steps. Exceeding either budget rejects the input. A data-dependent branch can multiply the number of paths explored.

## Limits

The backend accepts one function per file. The positional signatures are `(u8, u8, u8) -> u8` and `(u16, u8) -> u16`. It supports a subset of scalar integer and Boolean operations. General pointers, calls, arrays, arbitrary loops and automatic pipelining remain unsupported. Range checks are conservative.

The reference frontend does not check Rattle contracts or borrows. The `#[total]` annotation has not been proved. XLS checks optimization equivalence. Verilator tests both combinational kernels exhaustively against independent specifications. Yosys proves each combinational mapping against its input RTL using cell models. The registered wrapper is tested through cycle simulation. The project has no end-to-end correctness theorem, timing constraints or physical board test.

## Build paths

The setup script puts the upstream checkout and XLS tools in `.tools/`. Set `ALU_WORK` to the same absolute directory when running setup and builds to relocate them. To use existing tools, set `RATTLE_ROOT` to the source checkout, `ANTT` to the executable and `XLS_BIN` to the directory containing the three XLS CLIs. Use `BUILD_DIR` to move the default `build/rtl/` or `build/modbus/` output.

On macOS, AnTT may warn that it cannot read the Linux path `/proc/self/exe`. This disables its cache. The reference frontend still runs. The source mutation test uses a separate build directory and never edits the checked-in design.
