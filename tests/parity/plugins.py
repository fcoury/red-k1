"""Recheck the saved plugin scenarios against a built Rust Red release."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CASES = Path(__file__).with_suffix(".json")


def compare(binary, update):
    rows = json.loads(CASES.read_text())
    with tempfile.TemporaryDirectory(prefix="red-fixture-") as work:
        spec = Path(work) / "scenario.json"

        def run(*args):
            completed = subprocess.run(
                [binary, "plugin", *args, "--json"],
                capture_output=True,
                cwd=work,
                env={"PATH": "/usr/bin:/bin", "HOME": work, "XDG_CONFIG_HOME": work},
                text=True,
                check=True,
                timeout=22,
            )
            return json.loads(completed.stdout)["data"]

        for name, case in rows.items():
            spec.write_text(json.dumps(case["fixture"]))
            actual = run("try", name, "--fixture", spec)
            names = run("test", name)["tests"]
            if update:
                case.update(expected=actual, tests=names)
            else:
                unittest.TestCase().assertEqual(actual, case["expected"], name)
                unittest.TestCase().assertEqual(names, case["tests"], name)
    if update:
        CASES.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(rows)} scenarios, {sum(len(r['tests']) for r in rows.values())} tests")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--update", action="store_true")
    args = parser.parse_args()
    compare(args.binary.resolve(), args.update)
