#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Rebuild the ALU end to end, or independently simulate the saved RTL.
set -euo pipefail
root=$(cd "$(dirname "$0")" && pwd)
cd "$root"
work=${ALU_WORK:-"$root/.tools"}
mkdir -p "$work"
work=$(cd "$work" && pwd)
export PYTHONDONTWRITEBYTECODE=1
if [[ -x "$work/verilator/5.054/bin/verilator" ]]; then
    export PATH="$work/verilator/5.054/bin:$PATH"
    export VERILATOR_ROOT="$work/verilator/5.054/share/verilator"
fi
build=${BUILD_DIR:-"$root/build/rtl"}
mkdir -p "$build"
build=$(cd "$build" && pwd)
upstream=${RATTLE_ROOT:-"$work/upstream"}
source_rt=${ALU_SOURCE:-src/alu.rt}
need() {
    command -v "$1" >/dev/null || { echo "Missing $1. See README.md for setup." >&2; exit 2; }
}
need verilator
case "${1:-all}" in
    all)
        need python3
        export PATH="${XLS_BIN:-$work/bin}:$PATH"
        need opt_main
        need check_ir_equivalence_main
        need codegen_main
        echo "Compiling $source_rt with the Rattle reference frontend and lowering MIR to XLS IR"
        python3 compiler/compile.py "$source_rt" --upstream "$upstream" --build "$build"
        echo "Optimizing and checking XLS IR equivalence"
        (
            cd "$build"
            opt_main alu.ir > alu.opt.ir
            check_ir_equivalence_main alu.ir alu.opt.ir
            echo "Generating combinational Verilog"
            codegen_main --generator=combinational --use_system_verilog=false \
                --module_name=alu --output_port_name=result alu.opt.ir > alu.v
        )
        rtl="$build/alu.v"
        ;;
    --rtl-only) rtl="$root/generated/alu.v" ;;
    *) echo "Usage: ./run.sh [--rtl-only]" >&2; exit 2 ;;
esac
echo "Simulating $rtl"
verilator --version
verilator --lint-only --top-module alu "$rtl"
verilator --cc --exe --build -j 4 --top-module alu --Mdir "$build/obj_dir" \
    "$rtl" "$root/tests/exhaustive.cpp" > "$build/verilator.log" 2>&1 || {
    cat "$build/verilator.log" >&2
    exit 1
}
"$build/obj_dir/Valu" | tee "$build/results.txt"
