#!/usr/bin/env python3
"""Refresh static language-server data and shell scripts from the pinned CLI."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def generate(red, home):
    def run(*args):
        return subprocess.check_output(
            [red, *args],
            cwd=home,
            env={
                "PATH": "/bin:/usr/bin",
                "HOME": str(home),
                "XDG_CONFIG_HOME": str(home),
            },
            text=True,
        )

    report = json.loads(run("plugin", "api", "list", "--json"))
    assert report["ok"] and report["host_api"] == "0.23.0"
    assert report["red_version"] == "0.16.3"
    symbols = report["data"]
    yield "api.json", json.dumps(
        symbols, indent=2, sort_keys=True, ensure_ascii=False
    ) + "\n"
    yield "events.json", json.dumps(
        json.loads(run("plugin", "api", "events", "--json"))["data"],
        indent=2,
        sort_keys=True,
        ensure_ascii=False,
    ) + "\n"
    # Keep the palette and command router available before any VM starts.
    plugins = {}
    for entry in sorted((ROOT / "runtime/plugins").glob("*.lua")):
        info = json.loads(run("plugin", "check", "@" + entry.stem, "--json"))["data"]
        plugins[entry.stem] = {
            key: info[key] for key in ("commands", "events", "hooks")
        }
    yield "plugins.json", json.dumps(
        plugins, indent=2, sort_keys=True, ensure_ascii=False
    ) + "\n"
    run("plugin", "sdk", "export", ".")
    sdk = (home / ".red-sdk/red.lua").read_text()
    yield "red.lua", sdk
    yield "sdk-version.txt", hashlib.sha256(sdk.encode()).hexdigest()[:16] + "\n"
    for name in ("author", "port", "use"):
        body = run("plugin", "skill", "show", name)
        yield f"guides/{name}.md", body.replace("red plugin ", "red-k1 plugin ")
    for shell in ("bash", "zsh", "fish", "powershell", "elvish"):
        source = run("completions", shell)
        # Preserve function identifiers but make them specific to this binary.
        source = source.replace("__fish_red_", "__fish_red_k1_")
        source = re.sub(r"\b_red\b", "_red_k1", source)
        source = re.sub(r"(?<![\w-])red(?![\w-])", "red-k1", source)
        yield "completions/" + shell, source


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("red", type=Path)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        for path, data in generate(args.red.resolve(), Path(tmp)):
            dest = ROOT / "runtime" / path
            if tmp in data or "/Users/" in data:
                raise ValueError(f"unexpected host path in {path}")
            if args.check:
                if dest.read_text() != data:
                    raise SystemExit(f"Generated data changed: {path}")
            else:
                dest.parent.mkdir(exist_ok=True, parents=True)
                dest.write_text(data)


if __name__ == "__main__":
    main()
