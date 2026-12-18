#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Map the ALU four ways and prove each mapping equivalent to the input RTL."""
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
    "xc7": ("synth_xilinx -family xc7 -top alu -noiopad -noclkbuf", "xilinx"),
    "ice40": ("synth_ice40 -device hx -top alu", "ice40"),
    "lut4": ("synth -top alu -lut 4", None),
    "lut6": ("synth -top alu -lut 6", None),
}


def script(command, family, prefix):
    # Save the actual mapped netlist before importing behavioral models.
    # A fresh design avoids reusing blackbox declarations from synthesis.
    reload_cells = ""
    if family:
        reload_cells = f"""
write_verilog -noattr -noexpr {prefix}mapped.v
design -reset
read_verilog -defer +/{family}/cells_sim.v
read_verilog {prefix}mapped.v
hierarchy -top alu
proc
flatten -wb
opt_clean"""
    return f"""read_verilog {prefix}alu.v
prep -top alu
rename alu gold
design -stash golden
read_verilog {prefix}alu.v
{command}
check -assert
tee -o {prefix}stats.json stat -json
write_json {prefix}netlist.json
{reload_cells}
rename alu gate
design -copy-from golden gold
miter -equiv -flatten gold gate comparison
hierarchy -top comparison
opt_clean
sat -verify -prove trigger 0 -show-inputs -show-outputs comparison
"""


def measure(tool, name, rtl, dest):
    command, family = TARGETS[name]
    wasm = "yowasp" in Path(tool).name
    prefix = "/data/" if wasm else ""
    env = os.environ.copy()
    # Restrict YoWASP's filesystem mounts to this job instead of its host defaults.
    if wasm:
        env["YOWASP_MOUNT"] = "/data=."
        env.setdefault("YOWASP_CACHE_DIR", str(dest.parent / ".yosys-cache"))
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)
        (folder / "alu.v").write_bytes(rtl)
        (folder / "map.ys").write_text(script(command, family, prefix))
        result = subprocess.run([tool, "-l", prefix + "yosys.log", "-s", prefix + "map.ys"],
                                cwd=folder, env=env, stdout=subprocess.DEVNULL,
                                timeout=240, check=False)
        log_path = folder / "yosys.log"
        log = log_path.read_text(errors="replace") if log_path.exists() else ""
        if result.returncode or "SAT proof finished - no model found: SUCCESS!" not in log:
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
                lut_count=lut_count, cells=cells, rtl_equivalence="pass")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rtl", type=Path, default=ROOT / "generated/alu.v")
    parser.add_argument("--out", type=Path, default=ROOT / "build/synth")
    parser.add_argument("--yosys", default=os.environ.get("YOSYS", "yowasp-yosys"))
    parser.add_argument("--check", action="store_true", help="compare to generated/synthesis.json")
    args = parser.parse_args()
    tool = shutil.which(args.yosys)
    if not tool:
        sys.exit(f"{args.yosys} missing. See README.md or set YOSYS to a Yosys executable.")
    rtl = args.rtl.read_bytes()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = {"rtl_sha256": hashlib.sha256(rtl).hexdigest(), "targets": {}}
    for name in TARGETS:
        data = measure(str(Path(tool).absolute()), name, rtl, out / name)
        report["targets"][name] = data
        print(f"{name:>5}  {data['lut_count']:>3} LUTs   SAT PASS   {data['cells']}", flush=True)
    (out / "synthesis.json").write_text(json.dumps(report, indent=2) + "\n")
    if args.check and report != json.loads((ROOT / "generated/synthesis.json").read_text()):
        sys.exit("Synthesis report changed. Review the tool version, source hash and mapping.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
