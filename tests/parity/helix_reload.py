"""Keep Helix selections on unchanged words through a disk reload."""

import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_views import ESC, WIN, painted
from terminal_views import difference
from welcome import BINARY, first_launch

ORIGINAL = "A foo B foo C\n"
UPDATED = "🎈A foo ééB foo C\n"
CASES = {
    "same-line": (ORIGINAL, UPDATED),
    "crlf": (ORIGINAL, UPDATED.replace("\n", "\r\n")),
    "split": (ORIGINAL, UPDATED),
    "lines": ("one\nfoo\nfoo\nlast\n", "a\none\nfoo\nb\nfoo\nlast\nc\n"),
    "auto": (ORIGINAL, UPDATED),
}


def settle(ed):
    stop = time.monotonic() + 0.14
    while time.monotonic() < stop:
        ed.pump()


def trial(exe, reference, case):
    start, updated = CASES[case]
    clean = updated.encode()
    edited = clean.replace(b"foo", b"BAR")

    def prepare(root, _env):
        (root / "demo.txt").write_bytes(start.encode())

    # The launch helper checks the final text after undo. Check raw bytes
    # separately so CRLF conversion cannot pass unnoticed.
    options = ["editing_model=helix", "key_hints.enabled=false"]
    with first_launch(exe, reference, content=updated.replace("\r\n", "\n"),
                      prepare=prepare, options=options) as (ed, folder):
        source = folder.parents[1] / "demo.txt"
        frames = {}

        def record(step, keys=""):
            if keys:
                ed.send(keys, frame=False)
            settle(ed)
            lines, cursor, native, styles = painted(ed)
            lines[-1] = lines[-1].replace(str(source), "<file>")
            frames[step] = (lines, cursor, native, styles)

        ed.send("q")
        ed.send("%sfoo\r", frame=False)
        ed.sees("NOR 1/2")
        if case == "split":
            record("collapse other pane", WIN + "v,")
        source.write_bytes(clean)
        if case == "auto":
            ed.sees("🎈A foo")
            record("automatic reload")
        else:
            record("reload", ":e!\r")
        assert source.read_bytes() == clean
        if case == "split":
            record("return to two matches", WIN + "w")
        record("change", "cBAR")
        record("normal", ESC)
        record("save", ":w\r")
        assert source.read_bytes() == edited, (case, source.read_bytes(), edited)
        record("undo", "u")
        record("write restored file", ":w\r")
        assert source.read_bytes() == clean, (case, source.read_bytes(), clean)
        return frames


def compare(red):
    failed = total = 0
    for case in CASES:
        old = trial(red, True, case)
        new = trial(BINARY, False, case)
        assert old.keys() == new.keys()
        for step, expected in old.items():
            total += 1
            if diff := difference(expected, new[step]):
                failed += 1
                print(f"{case} {step} {diff}")
    print(f"{total-failed}/{total} Helix reload screens matched. Both editors wrote all ten expected files.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    if not compare(args.red.resolve()):
        raise SystemExit(1)
