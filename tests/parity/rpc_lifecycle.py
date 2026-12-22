"""Compare native plugin retirement and the limits on each shutdown phase."""

import argparse
import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rpc_status import ALPHA, ZULU, install
from welcome import BINARY, first_launch

CASES = {
    "idle": ["ordinary", []],
    "ordinary": ["ordinary", [ALPHA]],
    "two": ["ordinary", [ALPHA, ZULU]],
    "slow": ["slow", [ALPHA, ZULU]],
    "in-flight": ["in-flight", [ALPHA]],
    "activate-late": ["activate-late", [ALPHA]],
    "non-null": ["non-null", [ALPHA]],
    "reject": ["reject", [ALPHA]],
    "stale": ["stale", [ALPHA]],
    "during": ["during", [ALPHA]],
    "unanswered": ["unanswered", [ALPHA, ZULU]],
    "linger": ["linger", [ALPHA, ZULU]],
}


def records(root, name):
    path = root / f"{name}.jsonl"
    return [json.loads(v) for v in path.read_bytes().splitlines()] if path.exists() else []


def run(exe, reference, name):
    mode, commands = CASES[name]

    def prepare(folder, env):
        install(exe, folder, env, {"behavior": mode}, fixture="rpc_lifecycle_fixture.py")

    with tempfile.TemporaryDirectory(prefix="rpc-end-", dir="/tmp") as work:
        root = Path(work).resolve() / "session"
        with first_launch(exe, reference, home=root, prepare=prepare) as (ed, config):
            ed.send("q", frame=False)
            ed.sees("NORMAL")
            for command in commands:
                ed.send(f":{command} run\r", frame=False)
                if mode == "activate-late":
                    ed.wait(lambda: bool(records(root, command)))
                elif mode == "in-flight":
                    ed.wait(lambda: any(m["method"] == "command/execute" for m in records(root, command)))
                else:
                    ed.sees(f"Active {command}")
            start = time.monotonic()
        elapsed = time.monotonic() - start
        log = {command: records(root, command) for command in (ALPHA, ZULU)}
        prefs = json.loads((config / "preferences.json").read_text())
        assert "alpha-status:late" not in prefs.get("plugin_storage", {})
        assert not (root / "state/red-k1/plugin-alpha-status.late.json").exists()
    return log, elapsed


def compare(red, names, show):
    failures = 0
    for name in names:
        old, before = run(red, True, name)
        new, after = run(BINARY, False, name)
        if show or old != new:
            print(name, "Rust", old, "K1", new)
        print(f"{name} · Rust {before:.3f} s, K1 {after:.3f} s")
        if name in ("unanswered", "linger"):
            assert before < 3.8 and after < 3.8, (name, before, after)
        failures += old != new
    print(f"{len(names)-failures}/{len(names)} shutdown histories matched.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
