"""Hold the first of two document replies and check publication and quit order."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from format_save import BINARY, Editor, EXTERNAL, ORIGINAL, events, options, settle

CASES = {
    "separate": "w", "all": "wa", "all-alias": "wall", "quit": "wqa", "quit-alias": "wqall",
    "exit": "xa", "force": "wa!", "force-quit": "wqa!", "conflict": "wqa",
    "stale": "wqa", "quit-pending": "qa",
}


def append(ed, suffix):
    ed.send("A" + suffix, frame=False)
    settle(ed, 0.12)
    ed.send("\x1b", frame=False)
    settle(ed, 0.12)


def run(exe, reference, root, case):
    cfg = root / ("config/red" if reference else "config/red-k1")
    cfg.mkdir(parents=True)
    (cfg / "config.toml").touch()
    first, second = root / "a.rs", root / "b.rs"
    for path in (first, second):
        path.write_bytes(ORIGINAL)

    def disk():
        return first.read_bytes(), second.read_bytes()

    def count(method):
        return sum(e[1] == method for e in events(root))

    command = CASES[case]
    # Rust dispatches :wa! as SaveAll, while :wqa! uses ForceSaveAll.
    force = case == "force-quit"
    quitting = case in ("quit", "quit-alias", "exit", "force-quit", "quit-pending")
    gate = root / "waiting-rust-format"
    ed = Editor(root, [*options(root, "hold"), first], fresh=True, binary=exe)
    try:
        ed.wait(lambda: count("didOpen") == 1)
        append(ed, "!")
        ed.wait(lambda: count("didChange") == 1)
        if case == "separate":
            ed.send(":w\r", frame=False)
            ed.wait(gate.exists)
        ed.send(":e b.rs\r", frame=False)
        # The single worker can be blocked serving the first file. The
        # editor must still let the user switch to the second one.
        settle(ed, 0.20)
        append(ed, "?")
        if case != "separate":
            ed.wait(lambda: count("didChange") == 2)
        if case == "quit-pending":
            ed.send(":wa\r", frame=False)
            ed.wait(lambda: gate.exists() or disk() != (ORIGINAL, ORIGINAL))
        ed.send(":" + command + "\r", frame=False)
        ed.wait(lambda: gate.exists() or disk() != (ORIGINAL, ORIGINAL) or ed.proc.poll() is not None)
        # Forced writes have no barrier. An arbitrary intermediate read
        # can catch one of the two writes. Compare their final bytes below.
        early = (gate.exists(), None if force else disk())
        if not force and gate.exists():
            settle(ed, 0.16)
            if case == "conflict":
                first.write_bytes(EXTERNAL)
            elif case == "stale":
                append(ed, "X")
        (root / "release").touch()
        if quitting:
            ed.wait(lambda: ed.proc.poll() is not None)
            assert ed.proc.returncode == 0
        else:
            ed.wait(lambda: count("didSave") >= (1 if case in ("conflict", "stale") else 2))
            settle(ed, 0.12)
            ed.quit()
        final = disk()
    finally:
        ed.close()
    if force:
        assert early == (False, None)
    else:
        assert early == (True, (ORIGINAL, ORIGINAL)), early
    text = ORIGINAL.replace(b"xyz", b"xyz" if force else b"rust")
    left = EXTERNAL if case == "conflict" else text.replace(b"\r", b"!\r")
    right = ORIGINAL if case == "stale" else text.replace(b"\r", b"?\r")
    assert final == (left, right), (case, final)
    return early, final, list(events(root))


def compare(red, cases, show):
    failed = count = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-write-all-", dir="/tmp") as folder:
            root = Path(folder).resolve()
            before = run(red, True, root / "rust", case)
            after = run(BINARY, False, root / "port", case)
            if before != after or show:
                print(case, "Rust", before)
                print(case, "K1", after)
            failed += before != after
            count += len(before[-1])
    print(f"{len(cases)-failed}/{len(cases)} two-file saves matched across {count} reference messages.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
