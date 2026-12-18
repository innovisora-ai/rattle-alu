# Attribution and tool licenses

The source files, tests, example design and generated snapshots in this repository are distributed under [Apache-2.0](LICENSE). See [NOTICE](NOTICE) for attribution.

## Adapted code

[Export.antt.in](compiler/Export.antt.in) uses the Rattle reference compilation pattern and adapts decimal formatting for the MIR exporter. The relevant upstream files are [Crates.antt](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/reference/src/Program/Crates.antt), [Verdict.antt.in](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/reference/tests/Verdict.antt.in) and [Survey.antt](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/bootstrap/backend/src/Survey.antt). These files carry Anthropic PBC's Apache-2.0 headers.

## External dependencies

Setup downloads tools or sources into local directories. Releases of this repository do not bundle the toolchains, compiled simulators, FPGA cell libraries or vendor bitstreams. The tools and their dependencies retain their own licenses. Consult the licenses for the versions you redistribute.

| Component | Role | Upstream terms |
|---|---|---|
| Rattle and AnTT | Reference frontend and evaluator | [Apache-2.0 and exceptions](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/NOTICE), [Rattle notices](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/NOTICE), [AnTT notices](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/NOTICE.md) |
| Google XLS | IR optimization, equivalence and Verilog | [Apache-2.0](https://github.com/google/xls/blob/main/LICENSE) and notices in its release archive |
| XLSynth | Apple Silicon builds of XLS | [Apache-2.0](https://github.com/xlsynth/xlsynth/blob/main/LICENSE) |
| Verilator | RTL simulator | [LGPL-3.0 or Artistic License 2.0](https://verilator.org/guide/latest/copyright.html) |
| Yosys | Synthesis and SAT | [ISC and component notices](https://github.com/YosysHQ/yosys/blob/main/COPYING) |
| YoWASP Yosys | Pinned WebAssembly package | [Project license and dependencies](https://github.com/YoWASP/yosys) |
