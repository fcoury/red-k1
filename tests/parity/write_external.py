"""Observe the formatter subprocess for both files of a write-all command."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, Editor, OFFLINE
from git_dashboard import settle

CASES = {
    "all": "wa", "bang": "wa!", "quit": "wqa", "force": "wqa!",
    "reject-first": "wa", "reject-last": "wqa",
}
FORMAT = r'''
from pathlib import Path
import json, sys
source = Path(sys.argv[1])
text = sys.stdin.buffer.read()
with Path("events.jsonl").open("a") as out:
    print(json.dumps([source.name, text.decode()]), file=out)
if source.name == sys.argv[2]:
    sys.exit(1)
sys.stdout.buffer.write(text.replace(b"before", "after 雪".encode()))
'''
ORIGINAL = b"before   \r\n"


def run(exe, reference, root, case):
    cfg = root / ("config/red" if reference else "config/red-k1")
    cfg.mkdir(parents=True)
    tool = root / "formatter.py"
    tool.write_text(FORMAT)
    fail = {"reject-first": "a.rs", "reject-last": "b.rs"}.get(case, "")
    args = ["-B", str(tool), "{file}", fail]
    (cfg / "config.toml").write_text(
        '[formatting]\non_save=true\nprovider="external"\ntrim_trailing_whitespace=true\n'
        f'[languages.rust.formatter]\nname="Local"\ncommand={json.dumps(sys.executable)}\n'
        f'args={json.dumps(args)}\n'
    )
    flags = [arg for flag in OFFLINE for arg in ("-c", flag)]
    files = [root / "a.rs", root / "b.rs"]
    for file in files:
        file.write_bytes(ORIGINAL)
    ed = Editor(root, [*flags, files[0]], fresh=True, binary=exe)
    try:
        ed.sees("before")
        for i, key in enumerate(["!", "?"]):
            if i:
                ed.send(":e b.rs\r", frame=False)
                settle(ed, 0.2)
            ed.send("i" + key, frame=False)
            settle(ed, 0.12)
            ed.send("\x1b", frame=False)
            settle(ed, 0.12)
        cmd = ":" + CASES[case] + "\r"
        if "q" in cmd:
            ed.quit(cmd)
        else:
            ed.send(cmd, frame=False)
            ed.wait(lambda: all(p.read_bytes() != ORIGINAL for p in files))
            # An edit after :wa must still land on the active second file.
            ed.send("0iZ", frame=False)
            settle(ed, 0.10)
            ed.send("\x1b", frame=False)
            settle(ed, 0.09)
            ed.quit(":wq!\r")
    finally:
        ed.close()
    log = root / "events.jsonl"
    events = [json.loads(s) for s in log.read_text().splitlines()] if log.exists() else []
    return events, [f.read_bytes() for f in files]


def compare(red, names, show):
    failed = calls = 0
    for case in names:
        with tempfile.TemporaryDirectory(prefix="rk-write-external-", dir="/tmp") as folder:
            root = Path(folder).resolve()
            before = run(red, True, root / "rust", case)
            after = run(BINARY, False, root / "port", case)
            if before != after or show:
                print(case, "Rust", before, "K1", after)
            calls += len(before[0])
            failed += before != after
    print(f"{len(names)-failed}/{len(names)} external write groups matched with {calls} formatter calls.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
