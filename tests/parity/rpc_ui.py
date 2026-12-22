"""Compare requests and rendered controls for two temporary plugin installations."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle
from rpc_status import install
from welcome import first_launch


def run(exe, reference, home, steps, kind):
    def prepare(root, env):
        install(exe, root, env, steps)

    replies, screens = [], []
    with first_launch(exe, reference, home=home, prepare=prepare) as (ed, _):
        ed.send("q", frame=False)
        ed.sees("NORMAL")
        for i, step in enumerate(steps):
            if isinstance(step, tuple):
                command, _, _ = step
                ed.send(f":{command} {i}\r", frame=False)
                answer = home / f"status-{i}.json"
                ed.wait(answer.exists, timeout=6)
                result = json.loads(answer.read_bytes())
                if isinstance(result, list):
                    replies.extend((i, item) for item in result)
                else:
                    replies.append((i, result))
            elif isinstance(step, list):
                ed.resize(*step)
            elif step == "disconnect":
                assert "to disconnect" in ed.screen
                (home / "disconnect").touch()
                ed.wait(
                    lambda: "to disconnect" not in ed.screen and (kind != "panel" or "still here" in ed.screen)
                )
            else:
                ed.send(step, frame=False)
            settle(ed, 0.15)
            screens.append(frame(ed))
        advertised = {m for path in home.glob("*-methods.json") for m in json.loads(path.read_bytes())}
        notifications = {
            p.name: [json.loads(line) for line in p.read_bytes().splitlines()]
            for p in home.glob(f"*-{kind}-events.jsonl")
        }
    return replies, screens, notifications, advertised


def compare(red, names, show, kind, cases, corrections=None):
    failures = count = grids = events = checked = 0
    for name in names:
        steps = cases[name]
        with tempfile.TemporaryDirectory(prefix=f"rk-{kind}s-", dir="/tmp") as folder:
            home = Path(folder).resolve() / "workspace"
            before, expected, calls, methods = run(red, True, home, steps, kind)
            home.rename(home.with_name("original"))
            after, actual, delivered, offered = run(BINARY, False, home, steps, kind)
            used = {s[1] for s in steps if isinstance(s, tuple)}
            assert used <= methods
            if used - offered:
                print(name, "missing methods", sorted(used - offered))
                failures += 1
            for left, right in zip(before, after, strict=True):
                count += 1
                failures += left != right
                if show or left != right:
                    print(name, left[0], "Rust", left[1], "K1", right[1])
            targets = corrections(red, name, steps, home.parent) if corrections else {}
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                if i in targets:
                    assert a != b, (name, i, "expected an oversized layout")
                    assert b == targets[i], (name, i, difference(targets[i], b))
                    checked += 1
                    continue
                grids += 1
                if diff := difference(a, b):
                    failures += 1
                    print(name, i, diff[:360])
            if calls != delivered or show and calls:
                print(name, "events", calls, delivered)
            failures += calls != delivered
            events += sum(map(len, calls.values()))
    if checked:
        print(f"Verified {checked} separately sized panel screens (#553).")
    print(f"{count} {kind} replies, {grids} styled screens, {events} events, {failures} differences.")
    if failures:
        raise SystemExit(1)


def check(description, kind, cases, *, corrections=None):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    if corrections:
        parser.add_argument("--strict", action="store_true", help="Require raw oversized layouts too.")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or cases, args.show, kind, cases,
            None if corrections and args.strict else corrections)
