"""Compare workspace-scoped NeoTree preferences, positions and temporary zoom."""

import argparse
import json
from pathlib import Path
import sys
import time
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch
from lua_host import difference, frame, settle

STEPS = ["\x05", *(f"\x17{op}" for op in (">", "L", "z", "z", "J", "+", "r")),
         "j", "\x1b", *(f"\x17{op}" for op in ("K", "H", "=", "l")),
         ":panel-layout-reset bogus\r", ":panel-layout-reset neotree\r"]


def run(exe, reference):
    with first_launch(exe, reference) as (ed, cfg):
        ed.send("q")
        ed.wait(lambda: "WELCOME TO RED" not in ed.screen)
        records = []
        root = str(cfg.parent.parent)
        for key in STEPS:
            ed.send(key, frame=False)
            deadline = time.monotonic() + 0.16
            while time.monotonic() < deadline:
                ed.pump()
            prefs = json.loads((cfg / "preferences.json").read_bytes())
            layout = prefs.get("panel_layouts", {}).get(root, {}).get("neotree")
            line = next(((i, text.index("untouched")) for i, text in sorted(ed.lines.items())
                         if "untouched" in text), None)
            records.append((layout, line, "ZOOM" in ed.screen, "RESIZE" in ed.screen,
                            'unknown panel "bogus"' in ed.screen))
        return records


def edit_after_resize(exe, reference, home, *, dock=True):
    original = "the editor\n"
    opening = ["\x05", *(f"\x17{op}" for op in ">J+Kj")] if dock else []
    frames, files = [], []
    with first_launch(exe, reference, home=home, content=original) as (ed, cfg):
        path = home / "demo.txt"
        ed.send("q")
        ed.sees("NORMAL")
        for step in [*opening, (35, 11), "x", ":w\r", "u", ":w\r", (96, 26)]:
            if isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
                if step == "\x05":
                    ed.wait(lambda: any("demo.txt" in ed.lines.get(i, "") for i in range(1, ed.rows - 1)))
                if step == ":w\r":
                    ed.wait(lambda: ed.lines.get(ed.rows, "").startswith("✓ "))
                    files.append(path.read_bytes())
            settle(ed, 0.18)
            frames.append(frame(ed))
        if dock:
            data = json.loads((cfg / "preferences.json").read_bytes())
            saved = data["panel_layouts"][str(home)]["neotree"]
            assert saved["side"] == "top" and saved["horizontal_size"] == 9, saved
    assert files == [b"he editor\n", b"the editor\n"]
    return frames


def check_resize(red):
    # #553. The editor and the tree are both live during a resize.
    # Compare the file cells against a second Rust terminal without the
    # dock, and take the three tree rows from Rust's full-height panel.
    with tempfile.TemporaryDirectory(prefix="rk-dock-", dir="/tmp") as tmp:
        home = Path(tmp).resolve() / "work"
        old = edit_after_resize(red, True, home)
        home.rename(home.with_name("docked"))
        file = edit_after_resize(red, True, home, dock=False)
        home.rename(home.with_name("file"))
        new = edit_after_resize(BINARY, False, home)
    for i in (*range(6), 11):
        assert old[i] == new[i], (i, difference(old[i], new[i]))
    for i, (raw, actual, bare) in enumerate(zip(old[6:11], new[6:11], file[:5], strict=True)):
        lines, cursor, native, cells = actual
        assert raw[1] == cursor == (5, 5) and native is None
        assert raw[0][4] == "" and "editor" not in "\n".join(raw[0][:9])
        assert lines[:3] == raw[0][1:4] and lines[3] == "─" * 35
        assert lines[4:9] == bare[0][:5] and lines[9:] == raw[0][9:]
        assert lines[4][4] == ("h" if i in (1, 2) else "t")
        tree = [(y - 1, *cell) for y, *cell in raw[3] if 2 <= y <= 4]
        border = [(4, x, *cell) for y, x, *cell in old[5][3] if y == 10 and x < 35]
        source = [(y + 4, *cell) for y, *cell in bare[3] if y <= 5]
        assert cells == tree + border + source + [c for c in raw[3] if c[0] > 9], i
    print("7 matching resize grids, 5 verified visible-target grids and 2 exact saves including undo.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    old = run(args.red.resolve(), True)
    new = run(BINARY, False)
    assert old[3][1] is None and old[10][0]["side"] == "top" and old[-1][0] is None, old
    failures = 0
    for key, ref, port in zip(STEPS, old, new, strict=True):
        if ref != port:
            print(f"{key!r} Red {ref!r} vs K1 {port!r}")
            failures += 1
    print(f"{len(old) - failures}/{len(old)} dock and layout preference checks matched.")
    if failures:
        raise SystemExit(1)
    check_resize(args.red.resolve())
