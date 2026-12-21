"""Compare captured drags in Vim and Helix while the pointer leaves a window."""

import argparse
from contextlib import ExitStack
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from mouse_selection import down, up, ESC
from terminal_test import Editor
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

CASES = {
    "down": [], "wrap-down": [], "left": [], "right": [], "up": [], "wrapped-up": [],
    "reverse-side": [], "held-middle": ["12G"], "wrap-held-middle": ["12G"],
    "split": ["\x17s", "16G"], "vertical": ["\x17v"],
    "release": [], "cancel": [], "resize": [], "detach": [],
    "held-detach": [], "held-blur": [], "hx-held-detach": [],
    "held": [], "wrap-held": [], "held-side": [], "held-up": ["\x17s", "16G"],
    "hx-down": [], "hx-right": [], "hx-held": [], "hx-wrap-held": [],
    "wrap-long": [], "hx-wrap-long": [], "hx-blank": [], "hx-blank-tail": [],
    "tab": [], "hx-tab": [], "emoji": [], "hx-emoji": [],
}


def shot(ed):
    return (*grid(ed), styled_cells(ed))


def detach(ed):
    try:
        if ed.proc.poll() is None:
            ed.send("\x1c", frame=False)
            ed.wait(lambda: ed.proc.poll() is not None)
    finally:
        ed.close()


def run(exe, reference, case):
    hx = case.startswith("hx-")
    nowrap = "wrap" not in case
    sideways = case in ("left", "right", "hx-right", "held-side", "reverse-side")
    interrupt = case in ("held-detach", "held-blur", "hx-held-detach")
    width, height = (96, 26) if interrupt else (30, 12)
    content = "".join(f"row-{n:02} abc def\n" for n in range(80 if interrupt else 21))
    if sideways:
        content = "0123456789abcdefghijklmnopqrstuvwxyz\n"
    if case.endswith("wrap-long"):
        content = "    " + "a" * 54 + "\n" + content
    if case.endswith("tab"):
        content = "\t" + content
    if case.endswith("emoji"):
        content = "👋雪é" + content
    if case.startswith("hx-blank"):
        content = "abc\ndef\n" if case.endswith("tail") else "abc\ndef"
    options = [
        "key_hints.enabled=false", "scrolloff=0", "sidescrolloff=0", "formatting.on_save=false",
        "editing_model=" + ("helix" if hx else "vim"), "wrap=" + str(not nowrap).lower(),
    ]
    frames, files = [], []
    with first_launch(exe, reference, content=content, name="drag.txt", options=options) as (ed, cfg), ExitStack() as clients:
        root = cfg.parents[1]
        path = root / "drag.txt"
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        if not interrupt:
            ed.resize(width, height)
        ed.wait(lambda: "NOR" in ed.lines.get(height - 1, ""))
        settle(ed, 0.12)
        for step in CASES[case]:
            ed.send(step, frame=False)
            settle(ed, 0.17)
        start = (7, 2)
        end = (8, 11)
        if case in ("split", "held-up"):
            start, end = (7, 7), (8, 3)
        elif case == "vertical":
            start, end = (24, 2), (7, 4)
        elif case in ("up", "wrapped-up"):
            ed.send("16G", frame=False)
            settle(ed, 0.14)
            start, end = (6, 7), (7, 1)
        elif sideways:
            start, end = (7, 1), (36, 1)
            if case in ("left", "reverse-side"):
                ed.send("$", frame=False)
                settle(ed, 0.16)
                start, end = (14, 1), (1, 1)
                if case == "reverse-side":
                    start = (26, 1)
        frames.append(shot(ed))
        if case.startswith("hx-blank"):
            start, end = (7, 7), (7, 1)
        if case.endswith(("emoji", "tab", "wrap-long")):
            start, end = (9, 1), (10, 4)
        if interrupt:
            # Send the stop signal with the drag so it cannot depend on
            # which process publishes the first background frame faster.
            end = (8, height)
            signal = "\x1b[O" if case == "held-blur" else "\x1c"
            ed.send(down(*start) + down(*end, 32) + signal, frame=False)
            if case == "held-blur":
                settle(ed, 0.32)
                ed.send("\x1b[I", frame=False)
            else:
                ed.wait(lambda: ed.proc.poll() is not None)
                ed = Editor(root, ["--attach", "tour"], ed.env, fresh=True)
                clients.callback(detach, ed)
            ed.wait(lambda: "row-01" in ed.lines.get(1, ""))
            ed.send(down(9, 8, 32) + up(9, 8), frame=False)
        elif case == "release":
            ed.send(down(*start) + up(*end), frame=False)
        elif case in ("cancel", "resize", "detach"):
            # One motion inside the viewport, then a drag and release
            # without a fresh press after invalidating the original owner.
            ed.send(down(*start) + down(9, 4, 32), frame=False)
            ed.sees("VISUAL")
            if case == "cancel":
                ed.send(ESC, frame=False)
                ed.sees("NORMAL")
            elif case == "resize":
                ed.resize(36, 14)
                ed.wait(lambda: "VISUAL" in ed.lines.get(13, ""))
            else:
                ed.send("\x1c", frame=False)
                ed.wait(lambda: ed.proc.poll() is not None)
                ed = Editor(root, ["--attach", "tour"], ed.env, fresh=True)
                clients.callback(detach, ed)
                ed.resize(30, 12)
                ed.wait(lambda: "VISUAL" in ed.lines.get(11, ""))
            ed.send(down(*end, 32) + up(*end), frame=False)
        elif "held" in case:
            ed.send(down(*start) + down(*end, 32), frame=False)
            # The intermediate frames depend on process scheduling. Compare
            # the same endpoint and ensure it was reached without more input.
            if sideways:
                ed.wait(lambda: "1:37" in ed.lines.get(11, ""), timeout=5)
            elif case == "held-up":
                ed.wait(lambda: "row-00" in ed.lines.get(6, ""), timeout=5)
            else:
                ed.wait(lambda: "row-20" in ed.screen, timeout=5)
            # The owners publish background frames at different rates.
            # Wait until the viewport reaches the edge and stops moving.
            for _ in range(22):
                previous = shot(ed)
                settle(ed, 0.26)
                if shot(ed) == previous:
                    break
            else:
                raise AssertionError((case, "viewport did not settle"))
            frames.append(shot(ed))
            ed.send(up(*end), frame=False)
        else:
            ed.send(down(*start) + down(*end, 32) + up(*end), frame=False)
        settle(ed, 0.21)
        released = shot(ed)
        frames.append(released)
        settle(ed, 0.18)
        assert shot(ed) == released, (case, "selection moved after release")
        if case == "cancel":
            assert ed.cursor is not None and "NORMAL" in ed.screen
        else:
            before = ed.frames
            ed.send("d", frame=False)
            ed.wait(lambda: ed.frames > before and "VISUAL" not in ed.screen)
            settle(ed, 0.15)
            frames.append(shot(ed))
            for step in (":w\r", "u:w\r"):
                before = ed.frames
                ed.send(step, frame=False)
                ed.wait(lambda: ed.frames > before and ed.lines.get(ed.rows, "").startswith("✓ "))
                files.append(path.read_bytes())
                settle(ed, 0.12)
            assert files[0] != content.encode() and files[1] == content.encode(), files
    return frames, files


def compare(red, cases):
    count = failed = saves = 0
    for case in cases:
        left, a = run(red, True, case)
        right, b = run(BINARY, False, case)
        assert a == b, (case, a, b)
        saves += len(a)
        for i, (x, y) in enumerate(zip(left, right, strict=True)):
            count += 1
            if diff := difference(x, y):
                print(case, i, diff)
                failed += 1
    print(f"{count-failed}/{count} styled drag screens, {saves} matching saves.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
