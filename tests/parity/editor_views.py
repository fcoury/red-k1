"""Exercise the bundled breadcrumb bar and indentation guides with real editor input."""

import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import difference, saved_grid
from welcome import BINARY, first_launch

ESC = "\x1b"
SOURCE = "fn main() {\n    if true {\n        let x = 1;\n\n        hello(x);\n    }\n}\n"
SAVE = ":w!\r"
PAGE = [(79, 17), "\x04", "\x04", "\x15", (79, 16), "\x04", "\x15"]
SELECT = ["j", "v", "l", "lll", ESC, "V", "j", ESC, "0", "\x16", "jl", ESC]
CASES = {
    "basic": ["l", "j", "j", "j", "j", "j", "j"],
    "helix": ["l", "j", "j", "x", ESC],
    "light": ["l", "j", "j", "k"],
    "tabs": ["l", "j", "j", "k", "k"],
    "nested": ["l", "j", "j", (30, 13), (19, 9), (110, 28)],
    "split": [":vsplit\r", "jj", "\x17w", "jjjj", "\x17w", "\x17c"],
    "horizontal": [":split\r", "jj", "\x17c"],
    "rebind": [":e other.txt\r", "i    hello", ESC, "u", ":bprev\r"],
    "edit": ["j", "i  ", ESC, "j", ">>", "u", "u"],
    "bar": ["j", "j", "j"],
    "indent": ["j", "j", "j", "2k"],
    "all": ["l", "j", "j"],
    "modes": ["2j", "0", "V", "j", ESC, "$", "A!", ESC, "u"],
    "tiny": [(48, 8), (30, 6), (30, 5), (40, 4), (70, 15)],
    "scroll": ["10j", "5j", "7j", "8j", "\x04", "G", "gg", "10j", "5j"],
    "wrap": [(32, 14), "j", "j", "j", "k"],
    "unicode": ["j", (44, 21), (18, 10), (93, 21)],
    "page": PAGE,
    "page-off": PAGE,
    "page-count": ["5\x04", "\x04", "\x15", (85, 19), "\x04", "G", "\x04", "\x15", "gg", "\x15"],
    "page-wrap": [(29, 11), "\x04", "\x04", "\x04", "\x15", "\x15", "\x15"],
    "page-tail": ["65G", "\x04", "\x04", "\x15", "gg", "\x15"],
    "page-split": [":split\r", "3\x04", "\x17w", "\x04", "\x17w", "\x04"],
    "page-return": [":split\r", "3\x04", "\x17w", "\x04", "\x17w", "\x04", "\x15", "\x17w", "\x15"],
    "page-both": [":vsplit\r", "2\x04", "\x17w", "4\x04", "\x17w", "\x04", "\x17w", "\x04"],
    "page-focus": [":split\r", "4\x04", "\x17w", "2\x04", "\x17w", "\x04", "\x17w", "\x04"],
    "page-end": [":split\r", "G", "2\x15", "\x17w", "G", "\x17w", "\x15"],
    "shift-space": ["j", "ll", ">>", "rZ", SAVE, "u", SAVE, "u", SAVE],
    "helix-move": ["j", "j", "j", "j", "j", "j", "gg", "3j", "i", ESC],
    "helix-guide": ["j", "j", "l", "x", "v", "k", ESC],
    "select": SELECT,
    "sel-light": SELECT,
    "shift": ["l", "j", "j", ">>", "rZ", "u", "u"],
    "shift-top": ["l", ">>", "rZ", "u", "u"],
    "shift-left": ["j", "ll", "<<", "rZ", "u", "u"],
    "split-move": [":vsplit\r", "j", "j", "\x17w", "j", "k", "j"],
    "wrap2": [(32, 14), "j", "j", "j", "j", "k", "j", "j"],
    "scroll-stop": ["G", "gg", "3j", "gg", "20j", "j", "j", "j"],
}

# Red retains a stale goal column after a shift. The next rZ actually
# replaces the first character of the line (codersauce/red#535).
CORRECTED = {
    ("edit", 5): (6, 4),
    ("shift", 4): (6, 4),
    ("shift-top", 2): (6, 2),
    ("shift-left", 3): (7, 3),
    ("shift-space", 3): (7, 3),
}


def run(exe, reference, name):
    options = ["key_hints.enabled=false"]
    if name.startswith("helix"):
        options.append("editing_model=helix")
    if name.endswith("light"):
        options.append("theme=red-light.json")
    plugins = ["barbecue", "indent_guides"]
    if name == "bar":
        plugins.remove("indent_guides")
    if name == "indent":
        plugins.remove("barbecue")
    if name == "page-off":
        plugins.clear()
    if name == "all":
        plugins += ["session_restore", "git", "fidget", "inlay_hints"]
    path = {"nested": "src/directory/example/project/main.rs", "unicode": "文件/deep/雪🌊.rs"}.get(name, "sample.rs")
    text = SOURCE
    if name == "tabs":
        text = SOURCE.replace("    ", "\t")
    if name.startswith("wrap") or name == "page-wrap":
        text = SOURCE.replace("let x = 1;", "let x = 1;" + " word" * 23)
    elif name.startswith(("scroll", "page")):
        text = SOURCE * 10
    with first_launch(exe, reference, options=options, name=path, content=text, enable_plugins=plugins) as (ed, cfg):
        source = cfg.parents[1] / path
        saved = []
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        if "barbecue" in plugins:
            # Dismissing the tour and receiving the initial Lua bar can
            # arrive in separate frames on a busy machine.
            ed.wait(lambda: source.name in ed.lines.get(1, ""))
        result = []
        for step in ["", *CASES[name]]:
            if isinstance(step, tuple):
                ed.resize(*step)
            elif step:
                ed.send(step, frame=False)
            deadline = time.monotonic() + (0.22 if step else 0.4)
            while time.monotonic() < deadline:
                ed.pump()
            assert ed.proc.poll() is None
            if step == SAVE:
                ed.sees("written")
                saved.append(source.read_bytes())
            result.append(saved_grid(ed, source))
        if name == "shift-space":
            shifted = SOURCE.replace("    if true", "        if true")
            replaced = shifted.replace("        if true", "Z       if true")
            assert saved == [replaced.encode(), shifted.encode(), SOURCE.encode()], saved
        return result, saved


def check_shift_cursor(old, new, previous):
    x, row = previous
    assert old[0] == new[0] and old[1:3] == (previous, None) and new[1:3] == ((5, row), None)
    changed = {}
    for a, b in zip(old[3], new[3], strict=True):
        assert a[:3] == b[:3]
        if a != b:
            changed[a[:2]] = a[3:], b[3:]
    assert set(changed) == {(row, x - 1), (row, 4)}, changed
    caret = b"", b"16;16;20", b"229;72;77"
    assert changed[row, x - 1][0] == changed[row, 4][1] == caret


def check_first_scroll(old, new, settled):
    # Before the first scroll Red sometimes still has the shorter pre-attach
    # viewport. Require K1 to match the same Red position after G and gg.
    assert new == settled, difference(settled, new)
    if old == new:
        return
    assert old[1:3] == new[1:3]
    rows = old[0].copy()
    assert rows[23].startswith("  23     if true {")
    rows[23] = rows[23][:5] + "│" + rows[23][6:]
    assert rows == new[0]
    delta = [(a, b) for a, b in zip(old[3], new[3], strict=True) if a != b]
    paper = b"16;16;20"
    assert delta == [
        ((24, x, " ", b"", b"216;216;222", paper), (24, x, "│" if x == 5 else " ", b"", b"28;28;34", paper))
        for x in range(5, 9)
    ], delta


def compare(red, names):
    total = passed = corrected = variable = saves = 0
    for name in names:
        before, old = run(red, True, name)
        after, new = run(BINARY, False, name)
        assert old == new
        saves += len(old)
        for i, (a, b) in enumerate(zip(before, after, strict=True)):
            if name == "scroll" and i in (1, 2):
                check_first_scroll(a, b, before[i + 7])
                variable += 1
                continue
            if (name, i) in CORRECTED:
                check_shift_cursor(a, b, CORRECTED[name, i])
                corrected += 1
                continue
            total += 1
            diff = difference(a, b)
            if diff:
                print(f"{name} {i} {diff}")
            else:
                passed += 1
    print(f"{passed}/{total} styled editor views and {saves} saves matched.")
    if variable:
        print(f"Checked {variable} variable startup frames against the same positions after scrolling.")
    if corrected:
        print(f"Verified {corrected} intentional Vim cursor corrections separately (#535).")
    return passed == total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
