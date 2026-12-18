#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build one combinational Rattle function using Anthropic's AnTT reference frontend."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from lower import Lower, SIGNATURES, parse


def frontend(src, upstream, build):
    project = build / "frontend"
    (project / "src").mkdir(parents=True, exist_ok=True)
    mounts = {
        "RattleReference": "rattle/reference",
        "RattleLanguage": "rattle/logic/semantics/language",
        "std": "antt/lib",
        "native": "antt/lib/native",
    }
    config = {
        "name": "AluBridge",
        "mounts": {k: os.path.relpath(upstream / v, project) for k, v in mounts.items()},
        "native-extensions": ["nat", "char", "string"],
    }
    (project / "antt-project.json").write_text(json.dumps(config, indent=2) + "\n")
    template = Path(__file__).with_name("Export.antt.in").read_text()
    # Rattle's source type Text is a list of bytes. No source rewriting.
    (project / "src/Lib.antt").write_text(template.replace("@SOURCE@", "[ " + ", ".join(map(str, src.read_bytes())) + " ]"))
    antt = os.environ.get("ANTT", str(upstream / "antt/target/release/antt"))
    run = subprocess.run(
        [antt, "nf", "--step-limit", "10000000000", "--memory-limit", "6GiB",
         "src/Lib.antt", "value"], cwd=project,
        env={**os.environ, "ANTT_CACHE_DIR": str(build / "antt-cache")},
        text=True, stdout=subprocess.PIPE, check=True)
    result = json.loads(run.stdout)
    if not result.startswith("(fn "):
        raise ValueError(f"Rattle reference frontend: {result}")
    return parse(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--top", choices=SIGNATURES, default="alu")
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--build", type=Path, required=True)
    args = parser.parse_args()
    build = args.build.resolve()
    mir = frontend(args.source.resolve(), args.upstream.resolve(), build)
    (build / f"{args.top}.mir.json").write_text(json.dumps(mir, indent=2) + "\n")
    (build / f"{args.top}.ir").write_text(Lower().compile(mir, args.top))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"compilation failed: {error}")
