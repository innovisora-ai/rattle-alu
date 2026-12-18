#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Rebuild a design end to end, or independently simulate the saved RTL.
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
top=alu
folder=rtl
source_rt=${ALU_SOURCE:-src/alu.rt}
if [[ ${1:-} == modbus ]]; then
    top=crc16_modbus
    folder=modbus
    source_rt=${CRC_SOURCE:-src/crc16_modbus.rt}
    shift
fi
build=${BUILD_DIR:-"$root/build/$folder"}
mkdir -p "$build"
build=$(cd "$build" && pwd)
upstream=${RATTLE_ROOT:-"$work/upstream"}
need() {
    command -v "$1" >/dev/null || { echo "Missing $1. See README.md for setup." >&2; exit 2; }
}
need verilator
usage() {
    echo "Usage: ./run.sh [modbus] [--rtl-only | --from-ir]" >&2
    exit 2
}
[[ $# -le 1 ]] || usage
case "${1:-all}" in
    all|--from-ir)
        export PATH="${XLS_BIN:-$work/bin}:$PATH"
        need opt_main
        need check_ir_equivalence_main
        need codegen_main
        if [[ ${1:-} == --from-ir ]]; then
            cp "$root/generated/$top.ir" "$build/$top.ir"
        else
            need python3
            echo "Compiling $source_rt with the Rattle reference frontend and lowering MIR to XLS IR"
            python3 compiler/compile.py "$source_rt" --top "$top" --upstream "$upstream" --build "$build"
        fi
        echo "Optimizing and checking XLS IR equivalence"
        (
            cd "$build"
            opt_main "$top.ir" > "$top.opt.ir"
            check_ir_equivalence_main "$top.ir" "$top.opt.ir"
            echo "Generating combinational Verilog"
            codegen_main --generator=combinational --use_system_verilog=false \
                --module_name="$top" --output_port_name=result "$top.opt.ir" > "$top.v"
        )
        rtl="$build/$top.v"
        ;;
    --rtl-only) rtl="$root/generated/$top.v" ;;
    *) usage ;;
esac
echo "Simulating $rtl"
verilator --version
sim_top=alu
bench=exhaustive.cpp
sources=("$rtl")
if [[ $top == crc16_modbus ]]; then
    sim_top=modbus_top
    bench=modbus.cpp
    sources+=("$root/rtl/modbus_rtu_rx.v" "$root/tests/modbus_top.v")
fi
verilator --lint-only --top-module "$sim_top" "${sources[@]}"
verilator --cc --exe --build -j 4 --top-module "$sim_top" --Mdir "$build/obj_dir" \
    "${sources[@]}" "$root/tests/$bench" > "$build/verilator.log" 2>&1 || {
    cat "$build/verilator.log" >&2
    exit 1
}
"$build/obj_dir/V$sim_top" | tee "$build/results.txt"
