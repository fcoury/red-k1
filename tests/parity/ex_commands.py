"""Compare Ex commands in private sessions including messages and full screen contents."""

import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

TEXT = "first\n\n  third\nfourth\nfifth\nsixth\nseventh\neighth\n"
BUFFERS = [
    ":buffers", ":ls", ":file", ":b#", "4j3l", ":edit lib.txt", ":files",
    ":buffer 1", ":b 2", ":b#", ":bnext", ":bprevious", ":b lib", ":bd", ":b 2",
    ":enew", ":file", ":ls", ":file custom.rs", ":file", ":b #", ":buffer",
    ":buffer-delete", ":ls", ":b 1",
]
MORE = [
    ":set", ":set rnu", ":set nornu", ":buffer-next", ":file", ":b #", ":buffer 9",
    ":10bufdo set rnu", ":2,1bufdo set rnu", ":bufdo", ":bufdo edit main.txt",
    ":bufdo wrap", ":bufdo nowrap", ":0join", ":30join", ":5,3join", ":4,9write",
    ":file ./main.txt", ":enew", ":buffer-prev", ":bdelete", ":ls", ":bd", ":ls",
]
WINDOWS = [
    "6j4l", ":new", ":close", ":vnew", ":close", ":new lib.txt", ":only", ":bd",
    ":vnew lib.txt", ":only", ":bd", ":split lib.txt", ":only", ":bd",
    ":vsplit lib.txt", ":only", ":bd", ":sp", ":close", ":vs", ":close",
]
JOINS = [
    ":join", "u", ":join!", "u", ":1,3join", "u", ":2j 2", ":2join", "u",
    ":%j!", "u", ":j 0", "u", ":join nope", ":5,2j", ":$", ":join",
]


def prepare(root, _):
    (root / "lib.txt").write_text("secondary\nthird\n")


def run(exe, reference, keys):
    with first_launch(exe, reference, name="main.txt", content=TEXT, prepare=prepare) as (ed, cfg):
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        frames = []
        root = cfg.parent.parent
        for key in keys:
            ed.send(key + "\r" if key.startswith(":") else key, frame=False)
            until = time.monotonic() + 0.10
            while time.monotonic() < until:
                ed.pump()
            rows = ed.screen.replace(str(root), "$PROJECT").splitlines()
            frames.append((rows, ed.cursor, ed.native_cursor))
        assert (root / "lib.txt").read_text() == "secondary\nthird\n"
        assert not (root / "custom.rs").exists()
        return frames


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("suites", nargs="*")
    args = parser.parse_args()
    total = 0
    gaps = 0
    for name, steps in {"buffers": BUFFERS, "more": MORE, "windows": WINDOWS, "joins": JOINS}.items():
        if args.suites and name not in args.suites:
            continue
        old = run(args.red.resolve(), True, steps)
        new = run(BINARY, False, steps)
        for i, (a, b) in enumerate(zip(old, new, strict=True)):
            total += 1
            if a == b:
                continue
            gaps += 1
            print(f"{name} {i} {steps[i]!r} Red {a[1:]}, K1 {b[1:]}")
            for y, (red, k1) in enumerate(zip(a[0], b[0]), 1):
                if red != k1:
                    print(f"  {y} Red {red!r}, K1 {k1!r}")
                    break
    print(f"{total - gaps}/{total} Ex grids, messages and cursor positions matched.")
    if gaps or not total:
        raise SystemExit(1)
