#!/usr/bin/env python3
"""Import the pinned Red runtime, retaining exact bytes and theme notices."""

import argparse
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def sync(red, check):
    destination = ROOT / "runtime"
    entries = []
    inputs = subprocess.check_output(
        [
            "git",
            "ls-files",
            "themes",
            "plugins/*.lua",
            "src/plugin/host_api.json",
            "src/plugin/lua/templates",
            "src/plugin/lua/values.lua",
            "src/plugin/lua/sdk.lua",
            "src/queries/felix",
            "src/queries/textobjects",
            "src/queries/indents",
            "tests/fixtures/indent/bundled.json",
            "default_config.toml",
        ],
        cwd=red,
        text=True,
    ).splitlines()
    for name in inputs:
        source = red / name
        output = destination / name.removeprefix("src/plugin/").removeprefix("src/")
        if name == "tests/fixtures/indent/bundled.json":
            output = ROOT / "tests/indent.json"
        if source.suffix in (".json", ".lua") and name.startswith(
            ("themes/", "plugins/")
        ):
            entries.append(name)
        if check:
            if output.read_bytes() != source.read_bytes():
                raise SystemExit(f"Runtime asset changed: {name}")
        else:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(source.read_bytes())
    manifest = destination / "assets.txt"
    data = "".join(f"{name}\n" for name in sorted(entries))
    if check:
        if manifest.read_text() != data:
            raise SystemExit("Runtime asset inventory changed")
    else:
        manifest.write_text(data)
    print(f"Checked {len(entries)} runtime assets from {red}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("red", type=Path)
    p.add_argument("--check", action="store_true")
    opts = p.parse_args()
    sync(opts.red, opts.check)
