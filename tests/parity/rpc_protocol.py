"""Exercise the Red v1 envelope corpus against two live, local plugin hosts."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, settle
from rpc_status import ALPHA, install
from welcome import first_launch

HERE = Path(__file__).resolve().parent
LIMIT = 8 * 1024 * 1024
CORPUS = (HERE / "rpc_v1_envelopes.jsonl").read_text().splitlines()


def message(**fields):
    return {"message": {"jsonrpc": "2.0", **fields}}


REQUEST = message(id="check", method="red/StatuslineClear", params={})
CASES = {f"envelope-{i}": json.loads(line) for i, line in enumerate(CORPUS, 1)}
CASES.update(
    {
        "unknown": message(id="plugin", method="red/Unknown", params={}),
        "null-params": message(id=0, method="red/Unknown", params=None),
        "numeric": message(id=42.75, method="red/Unknown", params={}),
        "unknown-notice": message(method="red/Unknown", params={}),
        "no-effect": message(method="red/MessageShow", params={"message": "not a request"}),
        "crlf": REQUEST | {"crlf": True},
        "unrelated": message(id=987654321, result={"unused": True}),
        "wrong-type": message(id="$other-type", result={"message": "not a number"}),
        "empty": {"raw": ""},
        "bad-utf8": {"bad_utf8": True},
        "bad-json": {"raw": "{oops"},
        "bad-method": message(method=2, id="x"),
        "bad-id": message(id=False, result=None),
        "bad-error": message(id=5, error={"message": "failed", "code": 1.5}),
        "unknown-error-key": message(id=5, error={"message": "failed", "code": 1, "x": None}),
        "error-data": message(id=5, error={"message": "failed", "code": 1, "data": {"detail": True}}),
        "both": message(id="$current", result={"message": "ignored"}, error={"code": -32123, "message": "both"})
        | {"current": True},
        "wrong-code": message(id="$current", error={"code": "1", "message": "wrong code"}) | {"current": True},
        "at-limit": REQUEST | {"bytes": LIMIT},
        "over-limit": REQUEST | {"bytes": LIMIT + 1},
        "partial": REQUEST | {"partial": True},
        "extra-root": message(method="red/StatuslineClear", id="probe", meta=True),
        "string-code": message(id=2, error={"message": "failed", "code": "bad"}),
        "min-code": message(id=7, error={"code": -(2**63), "message": "late"}),
        "over-code": message(id=8, error={"code": 2**63, "message": "late"}),
        "empty-method": message(method="", id=5, params=[]),
        "empty-id": message(method="red/Unknown", id=""),
        "no-id": message(error={"code": -1, "message": "example"}),
        "unknown-version": {"message": {"jsonrpc": "3.0", "method": "something", "id": "p"}},
    }
)


def run(exe, reference, root, case):
    def prepare(folder, env):
        install(exe, folder, env, case, fixture="rpc_frame_fixture.py")

    with first_launch(exe, reference, home=root, prepare=prepare) as (ed, _):
        ed.send("q", frame=False)
        ed.sees("NORMAL")
        ed.send(f":{ALPHA} ready\r", frame=False)
        ed.sees("Protocol ready")
        ed.send(f":{ALPHA} probe\r", frame=False)
        ed.wait(
            lambda: any(
                t in ed.lines.get(ed.rows, "")
                for t in ("Frame accepted", "needs attention", "Stopped alpha", "wrong code", "both")
            ),
            timeout=12,
        )
        settle(ed, 0.09)
        line = ed.lines[ed.rows].strip()
        captured = root / "received.json"
        answers = json.loads(captured.read_bytes()) if captured.exists() else []
        for reply in answers:
            result = reply.get("result")
            if isinstance(result, dict) and "path" in result:
                assert Path(result["path"]) == root / "demo.txt"
        detail = ""
        if "needs attention" in line:
            ed.send(":messages\r", frame=False)
            ed.sees("Messages ·")
            settle(ed, 0.08)
            detail = [
                part.split("│")[2].strip()
                for part in ed.screen.splitlines()
                if part.count("│") >= 3 and "│" in part
            ]
            detail = [text for text in detail if text.startswith(("RPC ", "Stage:", "Plugin:"))]
        return line, answers, detail, json.loads((root / "command-id.json").read_bytes())


def compare(red, names, show):
    failures = 0
    for name in names:
        case = CASES[name]
        with tempfile.TemporaryDirectory(prefix="wire-", dir="/tmp") as folder:
            home = Path(folder).resolve() / "test"
            left = run(red, True, home, case)
            home.rename(home.with_name("reference"))
            right = run(BINARY, False, home, case)
            if show or left != right:
                print(name, "Rust", left, "K1", right)
            if "expected" in case:
                assert ("needs attention" in left[0]) == (case["expected"] == "invalid"), (name, left)
                assert len(left[1]) == int(case["expected"] == "request"), (name, left)
            failures += left != right
    print(f"{len(names)-failures}/{len(names)} RPC message histories matched.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.names or CASES, args.show)
