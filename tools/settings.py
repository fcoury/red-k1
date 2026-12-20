#!/usr/bin/env python3
"""Extract Red's serialized defaults, including defaults supplied by Rust types."""

import argparse
import json
import subprocess
import tempfile
import tomllib
from pathlib import Path


def load(binary, home, *flags):
    env = dict(HOME=str(home), XDG_CONFIG_HOME=str(home), PATH="/usr/bin:/bin")
    doc = subprocess.check_output(
        [binary, "--print-config", *flags], cwd=home, env=env, text=True
    )
    settings = tomllib.loads(doc)
    # The reference fills this with its absolute install path at startup.
    settings["lsp"]["servers"]["husk"]["command"] = "red-k1"
    return settings


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("red", type=Path)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        (home / "red").mkdir()
        base = load(args.red.resolve(), home)
        hx = load(args.red.resolve(), home, "-c", "editing_model=helix")
        assert hx == dict(base, editing_model="helix", wrap=False, scrolloff=5)
        raw = json.dumps(base, sort_keys=True, ensure_ascii=False, indent=2) + "\n"
        if tmp in raw or "/Users/" in raw or str(args.red.resolve()) in raw:
            raise ValueError("Machine-specific settings in defaults")
    path = Path(__file__).resolve().parents[1] / "runtime/settings.json"
    if args.check:
        if path.read_text() != raw:
            raise SystemExit("Pinned settings changed")
    else:
        path.write_text(raw)


if __name__ == "__main__":
    main()
