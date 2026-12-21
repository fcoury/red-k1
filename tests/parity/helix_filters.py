"""Check which Helix split owns a pending local selection filter."""

import argparse
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

WIN = "\x17"
TEXT = "abc\n"


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def submit(ed, command):
    ed.send("|", frame=False)
    ed.sees("pipe:")
    ed.send(f"\x1b[200~{command}\x1b[201~", frame=False)
    ed.sees(command[:16])
    ed.send("\r", frame=False)


def trial(exe, reference, operation):
    options = ["editing_model=helix", "key_hints.enabled=false"]
    with first_launch(exe, reference, options=options, content=TEXT) as (ed, folder):
        root = folder.parents[1]
        child = root / "child"
        ed.send("q")
        ed.send(WIN + "v", frame=False)
        ed.sees("[2/2]")
        submit(ed, "echo $$ > child; exec sleep 15")
        ed.wait(lambda: child.exists() and child.read_text().strip().isdigit())
        pid = int(child.read_text())
        assert alive(pid)
        if operation == "only":
            ed.send(WIN + "w", frame=False)
            ed.sees("[1/2]")
            ed.send(WIN + "o", frame=False)
        else:
            ed.send(WIN + "q", frame=False)
        ed.wait(lambda: "/2]" not in ed.screen)
        ed.wait(lambda: not alive(pid), timeout=3)
        assert (root / "demo.txt").read_bytes() == TEXT.encode()
        ed.send(WIN + "v", frame=False)
        ed.sees("[2/2]")
        submit(ed, "printf replacement")
        ed.sees("replacementbc")
        ed.send("u", frame=False)
        ed.sees("1 abc")


def stale(exe, reference):
    with first_launch(exe, reference, options=["editing_model=helix"], content=TEXT) as (ed, folder):
        root = folder.parents[1]
        ed.send("q")
        submit(ed, "touch started; while ! test -f go; do sleep .02; done; printf stale")
        try:
            ed.wait((root / "started").exists)
            ed.send("l")
            ed.sees("1:2")
            ed.send("h")
            ed.sees("1:1")
        finally:
            (root / "go").touch()
        ed.sees("Discarded shell result")
        assert "1 abc" in ed.screen
        assert "stalebc" not in ed.screen


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    for exe, reference in [(args.red.resolve(), True), (BINARY, False)]:
        stale(exe, reference)
        print(f"{exe.name} discarded the result after moving away and back.")
    for operation in ("close", "only"):
        for exe, reference in [(args.red.resolve(), True), (BINARY, False)]:
            trial(exe, reference, operation)
            print(f"{exe.name} {operation} reaped the filter and accepted a fresh one.")
