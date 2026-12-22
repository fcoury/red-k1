"""Compare two installed RPC plugins contributing to the same status line."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from statusline import status
from welcome import BINARY, first_launch

SET = "red/StatuslineSet"
CLEAR = "red/StatuslineClear"
ALPHA = "AlphaStatus"
ZULU = "ZuluStatus"
STEPS = [
    (ZULU, SET, {"text": "Z default"}),
    (ALPHA, SET, {"text": "A right", "side": "right"}),
    (ZULU, SET, {"text": "Z moved", "side": "left"}),
    (ALPHA, SET, {"text": "A left", "side": "left"}),
    (ZULU, SET, {"text": "Z 你好 👋"}),
    47,
    31,
    19,
    96,
    (ALPHA, SET, {"text": "A current", "side": "left"}),
    (ALPHA, SET, {"text": "bad\nline"}),
    (ALPHA, SET, {"text": "one\ttwo"}),
    (ALPHA, SET, {"text": " "}),
    (ALPHA, SET, {"text": "\u3000"}),
    (ALPHA, SET, {"text": "☃" * 43}),
    (ALPHA, SET, {"text": "wrong", "side": "center"}),
    (ALPHA, SET, {"text": "wrong", "unknown": True}),
    (ALPHA, SET, {"text": 123}),
    (ALPHA, SET, {}),
    (ALPHA, CLEAR, {"unknown": True}),
    (ALPHA, SET, {"text": "wild", "side": None}),
    (ALPHA, SET, {"text": "wild", "side": 1}),
    (ALPHA, SET, {"text": "wild", "side": ["left"]}),
    (ALPHA, SET, {"text": "wild", "side": {"left": 1}}),
    (ALPHA, SET, {"text": None}),
    (ALPHA, SET, {"text": 10.5}),
    (ALPHA, SET, {"text": True}),
    (ALPHA, SET, {"text": ["bad"]}),
    (ALPHA, SET, {"text": "bad\u0085control"}),
    (ALPHA, SET, None),
    (ALPHA, CLEAR, None),
    (ALPHA, SET, {"text": "", "side": "left"}),
    (ALPHA, SET, {"text": "👋" * 32, "side": {"right": None}}),
    (ALPHA, SET, {"text": "☃" * 42 + "ab", "side": "left"}),
    (ALPHA, SET, {"text": "👋" * 32 + "a"}),
    (ALPHA, SET, {"text": "unknown", "side": {}}),
    (ALPHA, SET, {"text": "unrecognized", "side": {"left": None, "right": None}}),
    (ALPHA, SET, {"text": "A" * 128}),
    (ALPHA, CLEAR, {}),
    (ALPHA, CLEAR, {}),
    (ZULU, CLEAR, {}),
    (ALPHA, SET, {"text": "First"}),
    (ZULU, SET, {"text": "Last"}),
    (ZULU, SET, {"text": "Z left", "side": "left"}),
    (ALPHA, SET, {"text": "A left", "side": "left"}),
    37,
    96,
    (ZULU, SET, {"text": "Z disconnect"}),
    "disconnect",
    (ALPHA, SET, []),
]


def install(exe, root, env, steps=STEPS, *, fixture="rpc_status_fixture.py", events=None):
    (root / "statusline-cases.json").write_text(json.dumps(steps))
    for name, command in [("zulu-status", ZULU), ("alpha-status", ALPHA)]:
        if events is not None and command != ALPHA:
            continue
        package = root / name
        package.mkdir()
        (package / "fixture-root").write_text(str(root))
        shutil.copyfile(Path(__file__).resolve().parents[1] / fixture, package / "fixture.py")
        (package / "red-plugin.toml").write_text(
            f'schema_version=1\n[plugin]\nid="{name}"\nname="{name}"\n'
            'version="0.1.0"\nred_api="^0.19.0"\n[rpc]\ncommand="python3"\n'
            f'args=["fixture.py","{command}"]\n[activation]\ncommands=["{command}"]\n'
            + (f"events={json.dumps(events)}\n" if events is not None else "")
        )
        subprocess.run(
            [exe, "plugin", "install", "--path", package],
            cwd=root,
            env=env,
            capture_output=True,
            check=True,
            timeout=12,
        )


def run(exe, reference):
    frames = []

    def prepare(root, env):
        install(exe, root, env)

    with first_launch(exe, reference, name="sample.rs", content="fn main() {}\n", prepare=prepare) as (ed, folder):
        root = folder.parents[1]
        ed.send("q")
        for i, step in enumerate(STEPS):
            response = None
            if step == "disconnect":
                assert "Z disconnect" in frames[-1][1][0]
                (root / "disconnect").touch()
                ed.wait(lambda: "Z disconnect" not in ed.lines[ed.rows - 1])
            elif isinstance(step, int):
                ed.resize(step, 18)
            else:
                ed.send(f":{step[0]} {i}\r", frame=False)
                receipt = root / f"status-{i}.json"
                if isinstance(step[2], list):
                    # Bad RPC framing closes the last connection, unlike
                    # a rejected update, which leaves its old text intact.
                    assert "A left" in frames[-1][1][0]
                    ed.wait(lambda: "A left" not in ed.lines[ed.rows - 1])
                    assert not receipt.exists()
                else:
                    ed.sees(f"reply {i} ready")
                    response = json.loads(receipt.read_bytes())
            deadline = time.monotonic() + 0.09
            while time.monotonic() < deadline:
                ed.pump()
            frame = status(ed)
            if response and "error" in response:
                assert response["error"]["code"] == -32602
                assert frame == frames[-1][1], (i, frame[0], frames[-1][1][0])
            if step == "disconnect":
                assert "A left" in frame[0] and "Z disconnect" not in frame[0]
            frames.append((response, frame))
        return frames


def compare(red):
    old = run(red, True)
    new = run(BINARY, False)
    lines = replies = requests = 0
    for i, ((expected, a), (actual, b)) in enumerate(zip(old, new, strict=True)):
        if expected is not None:
            requests += 1
            if expected == actual:
                replies += 1
            else:
                print(i, expected, actual)
        if a == b:
            lines += 1
        else:
            print(i, "status", a[0].strip(), "vs", b[0].strip())
    print(f"{replies}/{requests} RPC replies and {lines}/{len(old)} styled status lines matched.")
    return lines == len(old) and replies == requests


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    if not compare(args.red.resolve()):
        raise SystemExit(1)
