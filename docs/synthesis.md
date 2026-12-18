# Measuring the ALU and Modbus designs

The [saved report](../generated/synthesis.json) records the SHA-256 of the exact RTL input, Yosys revision, mapping commands, cell histograms and proof status. The input has 24 unconstrained binary inputs and eight output bits. Every reserved opcode still has to produce zero.

The [CRC update](../generated/crc16_modbus.synthesis.json) uses the same four mapping passes with `-top crc16_modbus`. The [streaming checker](../generated/modbus_rtu_rx.synthesis.json) uses the two device families with `-top modbus_rtu_rx`. Its hash covers the generated CRC module, one additional newline and the handwritten wrapper, in that order. The design totals include the child module. Xilinx reports 42 LUTs in the wrapper and 19 in the child. iCE40 synthesis flattens the hierarchy and reports 74 LUTs total.

## Reproduce a mapping

Run the [synthesis setup](../README.md#reproduce-the-lut-counts), then run `python synth/measure.py --check`. Each target starts from the same unmodified RTL. The underlying mapping passes are listed below.

| Directory | Mapping command | Counted cells |
|---|---|---|
| `xc7` | `synth_xilinx -family xc7 -top alu -noiopad -noclkbuf` | LUT1 through LUT6 |
| `ice40` | `synth_ice40 -device hx -top alu` | SB_LUT4 |
| `lut4` | `synth -top alu -lut 4` | $lut |
| `lut6` | `synth -top alu -lut 6` | $lut |

For a quick 7-series count with native Yosys, run this from the project root.

```sh
yosys -p 'read_verilog generated/alu.v; synth_xilinx -family xc7 -top alu -noiopad -noclkbuf; check -assert; stat'
```

Count only the LUT rows. The 96 total cells also include four carry-chain primitives. An estimated logic-cell count, a slice count and a LUT primitive count measure different things. A generic LUT mapping has a different cost model and available primitives, so it cannot predict a specific device's utilization.

For the [Modbus designs](modbus.md), pass `--design crc16_modbus` or `--design modbus_rtu_rx` to the script. Output directories are `build/synth-crc16_modbus/` and `build/synth-modbus_rtu_rx/`. The streaming design includes registers. It runs Yosys `check -assert` and records `rtl_equivalence: not_run`. The combinational comparison below applies to the ALU and the CRC update.

## What is checked

1. Yosys saves a reference circuit from the Verilog and independently synthesizes a fresh copy. It checks the mapped design and captures statistics before expanding any cell models.
2. For device families, the script writes the mapped Verilog, reads it into a fresh design with Yosys's behavioral cell library and flattens the used primitives. Generic LUTs have a built-in SAT model.
3. A comparison circuit raises a trigger if any output differs. The SAT pass must prove the trigger is always zero. The script fails if the proof fails or a required cell model is missing.

Inspect `build/synth/<target>/map.ys`, `stats.json`, `netlist.json` and `yosys.log` for the full run. Device families also produce `mapped.v`. The pinned package is YoWASP Yosys 0.72.0.0.post1310. A tool revision or mapping option change can alter cell counts.

These checks assume binary inputs and Yosys's cell models. Timing, routing, I/O standards, power, hazards and physical behavior require a board-specific implementation flow.
