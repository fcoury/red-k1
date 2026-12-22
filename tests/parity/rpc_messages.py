"""Compare notification requests, including two RPC plugins using the same issue key."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from messages import OPEN, ESC, snapshot
from rpc_status import ALPHA, ZULU, install
from git_dashboard import settle
from terminal_views import difference
from welcome import first_launch, BINARY

SHOW = "red/MessageShow"
PUBLISH = "red/IssuePublish"
RESOLVE = "red/IssueResolve"
KEY = {"key": "build"}
ALERT = {**KEY, "message": "Build failed", "remedy": "Remove old artifacts"}
WARN = {**KEY, "message": "Try again", "remedy": "Check settings"}
CASES = {
    "messages": [
        (ALPHA, SHOW, {"message": "Default"}),
        *[(ZULU, SHOW, {"message": level + " text", "severity": level})
          for level in ("info", "success", "warning", "error")],
        OPEN, ESC,
    ],
    "owners": [
        (ALPHA, PUBLISH, ALERT), (ZULU, RESOLVE, KEY), OPEN, ESC,
        (ZULU, PUBLISH, WARN), (ALPHA, PUBLISH, ALERT),
        OPEN, "j", "k", ESC, (ALPHA, RESOLVE, KEY), OPEN, ESC,
        (ZULU, RESOLVE, KEY), OPEN, ESC,
    ],
    "resolution": [(ALPHA, PUBLISH, ALERT), (ALPHA, RESOLVE, KEY | {"remedy": "ignored"}),
                   (ALPHA, RESOLVE, KEY), (ALPHA, PUBLISH, WARN), OPEN, "d", ESC, OPEN, "q"],
    "update": [(ALPHA, PUBLISH, ALERT), (ALPHA, PUBLISH, WARN),
               (ALPHA, PUBLISH, ALERT | {"remedy": "  "}), OPEN, ESC, (ALPHA, RESOLVE, KEY)],
    "boundaries": [
        (ALPHA, SHOW, {"message": "🌊" * 256}),
        (ALPHA, PUBLISH, {"key": "🌿" * 32, "message": "界" * 341 + "e", "remedy": "x" * 1024}),
        (ALPHA, RESOLVE, {"key": "🌿" * 32}),
    ],
    "invalid-messages": [(ALPHA, SHOW, params) for params in [
        None, {}, {"message": ""}, {"message": "　"}, {"message": "bad\x00end"},
        {"message": "one\ntwo"}, {"message": "🌊" * 256 + "!"}, {"message": 1},
        {"message": False}, {"message": ["one"]}, {"message": None},
        {"message": "unknown", "extra": ""}, {"message": "bad", "severity": "warn"},
        {"message": "bad", "severity": 3}, {"severity": None}, {"severity": "error"},
        {"message": "bad", "severity": {"info": 1}}, {"message": "one", "severity": {"info": None}},
    ]],
    "invalid-issues": [(ALPHA, PUBLISH, params) for params in [
        {}, KEY, None, {"message": "no key"}, KEY | {"message": "no remedy"},
        *[ALERT | {key: value} for key, limit in [("key", 128), ("message", 1024), ("remedy", 1024)]
          for value in ["", " \t ", "　", "a\u0085b", "🌊" * (limit // 4) + "x", None, {}]],
        ALERT | {"owner": "zulu-status"},
    ]],
    "invalid-resolve": [(ZULU, RESOLVE, params) for params in [
        None, {}, {"key": True}, {"key": "\r"}, {"key": "long" * 33},
        {"key": "a\tb"}, KEY | {"owner": "alpha-status"}, KEY | {"message": 0},
    ]],
}


def run(exe, reference, name):
    steps = CASES[name]
    start = datetime.now()
    frames, replies, advertised = [], [], {}
    with first_launch(exe, reference, prepare=lambda root, env: install(exe, root, env, steps)) as (ed, cfg):
        root = cfg.parents[1]
        ed.send("q")
        for i, step in enumerate(steps):
            if isinstance(step, tuple):
                command = step[0]
                ed.send(f":{command} {i}\r", frame=False)
                path = root / f"status-{i}.json"
                ed.wait(path.is_file, timeout=8)
                methods = json.loads((root / f"{command}-methods.json").read_bytes())
                advertised[command] = set(methods) & {SHOW, PUBLISH, RESOLVE}
                replies.append((i, json.loads(path.read_bytes())))
            else:
                ed.send(step, frame=False)
            settle(ed, 0.14)
            frames.append(snapshot(ed, start))
    return frames, replies, advertised


def compare(red, names):
    frames = replies = failures = 0
    for name in names:
        before, original, host = run(red, True, name)
        after, current, methods = run(BINARY, False, name)
        assert host and all(group == {SHOW, PUBLISH, RESOLVE} for group in host.values())
        if host != methods:
            print(name, "notification methods", host, methods)
            failures += 1
        for (i, expected), (j, actual) in zip(original, current, strict=True):
            replies += 1
            assert i == j
            if "error" in expected:
                assert expected["error"]["code"] == -32602
            if expected != actual:
                print(name, i, "reply", expected, actual)
                failures += 1
        for i, (a, b) in enumerate(zip(before, after, strict=True)):
            frames += 1
            if diff := difference(a, b):
                print(name, i, diff)
                failures += 1
    print(f"{replies} RPC replies, {frames} screens, {failures} differences.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
