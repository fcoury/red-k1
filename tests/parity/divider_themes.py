"""Compare every split-divider cell at rest, during resize and after release."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bracket_themes import CASES as BUNDLED
from terminal_views import capture, styled_cells
from welcome import BINARY, first_launch

CUSTOM = {
    "sash": {"sash.hoverBorder": "#ffcc00", "focusBorder": "#ff0000"},
    "transparent": {"sash.hoverBorder": "#00ff0000", "panelTitle.activeBorder": "#88bbee"},
    "inactive": {"sash.hoverBorder": "#646464", "focusBorder": "#ddaadd"},
    "dim": {"sash.hoverBorder": "#121212", "panelTitle.activeBorder": "#cecece"},
    "alpha": {"sash.hoverBorder": "#45b5ffc8"},
    "fallback": {"editor.foreground": "#101010", "quickInputTitle.background": "#141414"},
    "contrast": {"editor.background": "#595959", "editor.foreground": "#555555",
                 "input.foreground": "#00000000", "quickInputTitle.background": "#333"},
    "terminal": {"input.foreground": "#111", "terminalCursor.foreground": "#fefefe"},
    "cursor-disabled": {"input.foreground": "#111", "editorCursor.foreground": "#ccc0",
                        "terminalCursor.foreground": "#fefefe", "quickInputTitle.background": "#bbafff"},
    "cursor-bg": {"input.foreground": "#111", "editorCursor.background": "#666",
                  "terminalCursor.foreground": "#fefefe", "quickInputTitle.background": "#bbafff"},
    "tinted": {"editor.background": "#52125b80", "sash.hoverBorder": "#f0f0d280"},
    "paper": {"editor.background": "#ffffff", "editor.foreground": "#fefefe",
              "sash.hoverBorder": "#f0f0d2", "panelTitle.activeBorder": "#0349b4"},
}
CASES = {**BUNDLED, **{"custom-" + k: None for k in CUSTOM}}


def run(exe, reference, name):
    def prepare(home, env):
        if name in BUNDLED:
            return
        folder = home / "config" / ("red" if reference else "red-k1") / "themes"
        folder.mkdir(parents=True)
        colors = {"editor.background": "#141414", "editor.foreground": "#efefef"}
        colors.update(CUSTOM[name.removeprefix("custom-")])
        (folder / (name + ".json")).write_text(json.dumps({
            "name": name, "type": "dark", "colors": colors, "tokenColors": [],
        }))

    def divider(ed):
        cells = [item for item in styled_cells(ed) if item[2] == "│"]
        assert len(cells) == ed.rows - 2 and len({s[1] for s in cells}) == 1, (name, cells)
        return cells

    with first_launch(exe, reference, options=[f"theme={name}.json"], prepare=prepare) as (ed, _):
        before, active, after = capture(ed, ["\x17v", "\x17r", "\r"], divider)
        assert before == after and before[0][4] != active[0][4], (name, before[0], active[0], after[0])
        return before, active, after


def compare(red, themes):
    failed = 0
    for name in themes:
        expected = run(red, True, name)
        actual = run(BINARY, False, name)
        for i, (left, right) in enumerate(zip(expected, actual, strict=True)):
            if left != right:
                failed += 1
                print(name, i, next((x, y) for x, y in zip(left, right, strict=True) if x != y))
    total = 3 * len(themes)
    print(f"{total - failed}/{total} divider columns matched in {len(themes)} themes.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("themes", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.themes or CASES)
