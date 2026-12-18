# Contributing

Start with a small reproducible change. For a new operator, describe the width, overflow behavior and invalid inputs. For a mapping change, include the Yosys version, target and cell breakdown. Use [private reporting](SECURITY.md) for sensitive issues.

1. Follow the [setup instructions](README.md) in a clean environment.
2. Run the relevant checks below. Keep negative tests for unsupported or unsafe MIR.
3. Open a pull request with the scope, commands run and any limits. Review diffs for unrelated files, private paths and credentials.

```sh
python3 -B -m unittest discover -s tests -v
./run.sh --rtl-only
./run.sh modbus --rtl-only
python3 synth/measure.py --check
python3 synth/measure.py --design crc16_modbus --check
python3 synth/measure.py --design modbus_rtu_rx --check
./run.sh
./run.sh modbus
./tests/mutation.sh
```

When changing the design, update the independent C++ model and the test expectations first. Review the fresh outputs in `build/rtl/` or `build/modbus/`. Copy only the reviewed IR, MIR, RTL and results into `generated/`. Rerun synthesis and review the corresponding `synthesis.json` in the build directory before updating the snapshot. Explain changes to resource counts. Keep logs, executables, caches and tool downloads out of Git.

For a YoWASP update, change `synth/requirements.in` and regenerate the hash lock with `uv pip compile --python-version 3.12 --generate-hashes --universal --no-header --no-annotate synth/requirements.in -o synth/requirements.txt`. Verify the report before accepting a new baseline.

Submit only material you can contribute under [Apache-2.0](LICENSE). Preserve third-party attribution and identify modified upstream code.
