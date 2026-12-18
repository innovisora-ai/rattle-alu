# Changelog

## Unreleased

- Added a standalone Modbus RTU capture checker with optional register decoding, JSON Lines output and synthetic samples.
- Added a Rattle CRC-16/MODBUS update, a streaming Verilog checker, exhaustive byte tests and device mapping reports.
- Added a second compiler signature, bounded loop expansion, checked multiplication and a CRC mutation test.
- Added a build from saved IR so pull requests can regenerate and simulate both designs using pinned Google XLS.

## 0.1.0

- Added an eight-operation combinational ALU written in Rattle and a scalar MIR to XLS IR translator.
- Added XLS optimization equivalence checking, exhaustive Verilator simulation and a source mutation test.
- Added Yosys mapping for Xilinx 7-series, iCE40 HX and generic LUT4 and LUT6 fabrics, with a SAT equivalence check for each mapping.
