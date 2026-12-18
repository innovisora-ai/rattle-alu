#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Optional setup for a fresh checkout. All project dependencies go into ALU_WORK.
set -euo pipefail
root=$(cd "$(dirname "$0")" && pwd)
work=${ALU_WORK:-"$root/.tools"}
mkdir -p "$work/bin"
cd "$work"
if [[ $# -gt 1 || ($# -eq 1 && $1 != --xls-only) ]]; then
    echo "Usage: ./prepare.sh [--xls-only]" >&2
    exit 2
fi

fetch() {
    local url=$1 dest=$2 hash=$3
    curl --proto "=https" --proto-redir "=https" --fail --location --silent --show-error --retry 2 "$url" -o "$dest.download"
    python3 - "$dest.download" "$hash" <<'PY'
import hashlib, sys
if hashlib.sha256(open(sys.argv[1], 'rb').read()).hexdigest() != sys.argv[2]:
    sys.exit("download checksum mismatch for " + sys.argv[1])
PY
    mv "$dest.download" "$dest"
}
case "$(uname -s)-$(uname -m)" in
    Linux-x86_64)
        v=v0.0.0-11520-gb7e7f178a
        pkg=xls-$v-linux-x64
        fetch "https://github.com/google/xls/releases/download/$v/$pkg.tar.gz" xls.tar.gz \
            43432d7a872362ccb4bdc32e7ac992e8fbbe8e24a7909956d080c7e44cc3cf52
        tar -xzf xls.tar.gz
        for t in opt_main codegen_main check_ir_equivalence_main; do
            ln -sf "../$pkg/$t" "bin/$t"
        done
        ;;
    Darwin-arm64)
        # Google's release is Linux x64 only. XLSynth also builds the XLS CLIs for Apple Silicon.
        release=https://github.com/xlsynth/xlsynth/releases/download/v0.66.0
        fetch "$release/opt_main-arm64" bin/opt_main 4a95570227804eb6ec838f3f54cd7227020c5eed1c14272e67cf7e7dc6ca80fb
        fetch "$release/check_ir_equivalence_main-arm64" bin/check_ir_equivalence_main eb62a8efbf6eee12490752fe977102fbc262fe54a12717f16666294811df0c9b
        fetch "$release/codegen_main-arm64" bin/codegen_main 790c86e831223dfef92a9bda799b6135f86b0ed290a1b7aad3491ab4ce469242
        chmod +x bin/opt_main bin/codegen_main bin/check_ir_equivalence_main
        ;;
    *) echo "Install the three XLS tools and set XLS_BIN to their directory." >&2 ;;
esac
if [[ ${1:-} == --xls-only ]]; then
    echo "Ready. Run ./run.sh --from-ir or ./run.sh modbus --from-ir."
    exit 0
fi

rev=3237c1496bb7566637d2bacf51c67d8c984d4e56
if [[ ! -d upstream/.git ]]; then
    git init -q upstream
    git -C upstream remote add origin https://github.com/anthropics/rattle.git
    git -C upstream sparse-checkout set --no-cone '/antt/' '!/antt/mathlib/' '/rattle/'
    git -C upstream fetch --depth=1 --filter=blob:none origin "$rev"
    git -C upstream checkout --detach FETCH_HEAD
fi
if [[ $(git -C upstream rev-parse HEAD) != "$rev" ]] || ! git -C upstream diff --quiet HEAD --; then
    echo "Please select an empty ALU_WORK or a Rattle checkout at $rev." >&2
    exit 1
fi

(
    cd upstream/antt
    # With rustup, the upstream rust-toolchain.toml selects the matching nightly.
    cargo build --locked --release -j "${JOBS:-4}" -p antt --config profile.release.lto=false \
        --config profile.release.codegen-units=16 --config profile.release.opt-level=1
)
echo "Ready. Use ./run.sh from the project root with Verilator on PATH."
