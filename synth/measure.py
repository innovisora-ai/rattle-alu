#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Map a design and compare combinational netlists with the input RTL."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {
    "xc7": ("synth_xilinx -family xc7 -top {top} -noiopad -noclkbuf", "xilinx"),
    "ice40": ("synth_ice40 -device hx -top {top}", "ice40"),
    "lut4": ("synth -top {top} -lut 4", None),
    "lut6": ("synth -top {top} -lut 6", None),
}


def script(command, family, prefix, top):
    mapping = f"""read_verilog {prefix}design.v
{command}
check -assert
tee -o {prefix}stats.json stat -json
write_json {prefix}netlist.json
"""
    if top == "modbus_rtu_rx":
        # This circuit includes registers. The combinational miter does not apply.
        return mapping + f"write_verilog -noattr -noexpr {prefix}mapped.v\n"

    # Save the actual mapped netlist before importing behavioral models.
    # A fresh design avoids reusing blackbox declarations from synthesis.
    reload_cells = ""
    if family:
        reload_cells = f"""
write_verilog -noattr -noexpr {prefix}mapped.v
design -reset
read_verilog -defer +/{family}/cells_sim.v
read_verilog {prefix}mapped.v
hierarchy -top {top}
proc
flatten -wb
opt_clean"""
    return f"""read_verilog {prefix}design.v
prep -top {top}
rename {top} gold
design -stash golden
{mapping}{reload_cells}
rename {top} gate
design -copy-from golden gold
miter -equiv -flatten gold gate comparison
hierarchy -top comparison
opt_clean
sat -verify -prove trigger 0 -show-inputs -show-outputs comparison
"""


def measure(tool, name, rtl, dest, top):
    template, family = TARGETS[name]
    command = template.format(top=top)
    prove = top != "modbus_rtu_rx"
    wasm = "yowasp" in Path(tool).name
    prefix = "/data/" if wasm else ""
    env = os.environ.copy()
    # Restrict YoWASP's filesystem mounts to this job instead of its host defaults.
    if wasm:
        env["YOWASP_MOUNT"] = "/data=."
        env.setdefault("YOWASP_CACHE_DIR", str(dest.parent / ".yosys-cache"))
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)
        (folder / "design.v").write_bytes(rtl)
        (folder / "map.ys").write_text(script(command, family, prefix, top))
        result = subprocess.run([tool, "-l", prefix + "yosys.log", "-s", prefix + "map.ys"],
                                cwd=folder, env=env, stdout=subprocess.DEVNULL,
                                timeout=240, check=False)
        log_path = folder / "yosys.log"
        log = log_path.read_text(errors="replace") if log_path.exists() else ""
        if result.returncode or (prove and "SAT proof finished - no model found: SUCCESS!" not in log):
            raise RuntimeError(f"{name} mapping or comparison failed\n{log[-1200:]}")
        stats = json.loads((folder / "stats.json").read_text())
        version = stats["creator"].split(",")[0].rstrip(")")
        cells = stats["design"]["num_cells_by_type"]
        lut_count = sum(n for k, n in cells.items() if re.fullmatch(r"LUT[1-6]|SB_LUT4|\$lut", k))
        if not lut_count or stats["design"]["num_memories"] or stats["design"]["num_processes"]:
            raise ValueError(f"unexpected {name} synthesis result: {cells}")
        dest.mkdir(exist_ok=True)
        for artifact in folder.iterdir():
            if artifact.is_file():
                shutil.copyfile(artifact, dest / artifact.name)
    return dict(command=command, yosys=version + ")" if "(" in version else version,
                lut_count=lut_count, cells=cells, rtl_equivalence="pass" if prove else "not_run")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", choices=["alu", "crc16_modbus", "modbus_rtu_rx"], default="alu")
    parser.add_argument("--rtl", type=Path, help="override the generated combinational Verilog")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--yosys", default=os.environ.get("YOSYS", "yowasp-yosys"))
    parser.add_argument("--check", action="store_true", help="compare to the saved report in generated/")
    args = parser.parse_args()
    tool = shutil.which(args.yosys)
    if not tool:
        sys.exit(f"{args.yosys} missing. See README.md or set YOSYS to a Yosys executable.")
    top = args.design
    kernel = "alu" if top == "alu" else "crc16_modbus"
    rtl = (args.rtl or ROOT / "generated" / f"{kernel}.v").read_bytes()
    if top == "modbus_rtu_rx":
        rtl += b"\n" + (ROOT / "rtl/modbus_rtu_rx.v").read_bytes()
    folder = "synth" if top == "alu" else f"synth-{top}"
    saved = "synthesis.json" if top == "alu" else f"{top}.synthesis.json"
    out = (args.out or ROOT / "build" / folder).resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = {"rtl_sha256": hashlib.sha256(rtl).hexdigest(), "targets": {}}
    targets = ("xc7", "ice40") if top == "modbus_rtu_rx" else TARGETS
    for name in targets:
        data = measure(str(Path(tool).absolute()), name, rtl, out / name, top)
        report["targets"][name] = data
        status = "SAT PASS" if data["rtl_equivalence"] == "pass" else "map only"
        print(f"{name:>5}  {data['lut_count']:>3} LUTs   {status}   {data['cells']}", flush=True)
    (out / "synthesis.json").write_text(json.dumps(report, indent=2) + "\n")
    if args.check and report != json.loads((ROOT / "generated" / saved).read_text()):
        sys.exit("Synthesis report changed. Review the tool version, source hash and mapping.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
