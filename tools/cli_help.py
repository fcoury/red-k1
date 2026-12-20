"""Import the pinned CLI manual pages and verify the installed help routes."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "runtime/cli-help.json"


def invoke(binary, args, root, code=0):
    result = subprocess.run(
        [binary, *args],
        cwd=root,
        env=dict(
            HOME=str(root),
            XDG_CONFIG_HOME=str(root / "config"),
            XDG_STATE_HOME=str(root / "state"),
            PATH="/usr/bin:/bin",
        ),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=20,
    )
    if result.returncode != code or (result.stdout if code else result.stderr):
        raise ValueError(f"Unexpected help result for {args}: {result}")
    return result.stderr if code else result.stdout


def commands(page):
    if "Commands:\n" not in page:
        return []
    table = page.split("Commands:\n", 1)[1].split("\n\n", 1)[0]
    return re.findall(r"^  ([a-z][a-z0-9_-]*)\b", table, re.MULTILINE)


def standalone(page):
    return re.sub(r"(?m)^Usage: red(?= |$)", "Usage: red-k1", page)


def collect(red, root):
    if invoke(red, ["--version"], root).strip() != "red 0.16.3":
        raise ValueError("Use the pinned Red 0.16.3 binary")
    records = {}
    # Rust forwards the leading husk command to a second parser.
    pending = [[], ["husk"]]
    while pending:
        path = pending.pop(0)
        name = " ".join(path)
        if name in records:
            continue
        page = standalone(invoke(red, [*path, "--help"], root))
        brief = standalone(invoke(red, [*path, "-h"], root))
        record = {"help": page}
        if page != brief:
            record["brief"] = brief
        children = commands(page)
        if children:
            record["commands"] = children
            if path:
                missing = standalone(invoke(red, path, root, 2))
                if missing != page:
                    record["missing"] = missing
            for child in children:
                if child != "help":
                    pending.append([*path, child])
            if "help" in children:
                nested = [*path, "help"]
                records[" ".join(nested)] = {
                    "help": standalone(invoke(red, [*nested, "help"], root))
                }
        records[name] = record
    return records


def verify(binary, records, root):
    passed = 0
    for name, record in records.items():
        path = name.split()
        # The generated help command treats further arguments as command
        # names. Only the top-level Husk parser recognizes its own topics.
        offset = 1 if path[:1] == ["husk"] else 0
        routes = [(path[:offset] + ["help"] + path[offset:], 0, "help")]
        if path[-1:] != ["help"]:
            routes.extend([([*path, "--help"], 0, "help"), ([*path, "-h"], 0, "brief")])
        if path and record.get("commands"):
            routes.append((path, 2, "missing"))
        for args, code, which in routes:
            actual = invoke(binary, args, root, code)
            if actual != record.get(which, record["help"]):
                raise ValueError(f"Different manual page for {args}: {actual[:100]!r}")
            passed += 1
    print(f"{passed} help invocations matched across {len(records)} topics")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument(
        "--write",
        action="store_true",
        help="Regenerate after reviewing the Red revision",
    )
    parser.add_argument("--k1", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="red-help-") as directory:
        root = Path(directory).resolve()
        records = collect(args.red.resolve(), root)
        if args.write:
            TARGET.write_text(
                json.dumps(records, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
            )
        elif json.loads(TARGET.read_bytes()) != records:
            raise ValueError("The embedded help and the pinned command tree differ")
        if args.k1:
            verify(args.k1.resolve(), records, root)


if __name__ == "__main__":
    main()
