"""Compare plugin status across startup settings, filtering, history, focus and previews."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, OFFLINE, first_launch

OPEN = ":plugin-status\r"
ESC = "\x1b"
ENTER = "\r"
UP, DOWN = ESC + "[A", ESC + "[B"
WIDE = (162, 42)
CASES = {
    "open": [OPEN, DOWN, UP, ESC],
    "select": [OPEN, DOWN, ENTER, ESC],
    "last": [OPEN, UP, ENTER, "j"],
    "filter": [OPEN, "co", "ol", "\x7f", "\x15", "lsp", ENTER, ESC],
    "status": [OPEN, "active", " lua", DOWN, "z", "\x7f", ESC],
    "no-results": [OPEN, "zzz", ENTER, ESC],
    "history": [OPEN, "theme", ENTER, OPEN, UP, DOWN, ESC],
    "size": [OPEN, (142, 32), DOWN, (76, 18), DOWN, (54, 12), (96, 26), ESC],
    "narrow": [(34, 9), OPEN, "proj", ENTER],
    "light": [WIDE, OPEN, DOWN, "neo", ENTER],
    "top": [OPEN, DOWN, (133, 21), "search", ENTER],
    "plain": [WIDE, OPEN, "buf", ENTER],
    "unicode": [WIDE, OPEN, "buf", ENTER],
    "ascii": [WIDE, OPEN, "buf", ENTER],
    "no-color": [WIDE, OPEN, "buf", ENTER],
    "extra": [":plugin-status extra\r", ESC],
    "file": [WIDE, OPEN, "disabled", DOWN, ENTER, ESC],
    "flags": [WIDE, OPEN, "disabled", DOWN, ENTER, ESC],
    "after": [WIDE, OPEN, "disabled", ESC],
    "ai-last": [WIDE, OPEN, "agent", ENTER, ESC],
    "again": [WIDE, OPEN, "git", ESC],
    "empty": [OPEN, ESC],
    "custom": [WIDE, OPEN, "sample", ENTER, ESC, ":Observe\r"],
    "alias": [WIDE, OPEN, "note", ENTER, ESC, ":Observe\r"],
    "custom-disabled": [WIDE, OPEN, "sample", ENTER, ESC, ":Observe\r"],
    "loaded": [":ThemeBrowser\r", ESC, OPEN, "theme", ENTER, ESC],
    "helix": [OPEN, "tree", ENTER, ESC],
}


def setup(root, ref, name):
    directory = root / ("config/red" if ref else "config/red-k1")
    directory.mkdir(parents=True)
    options = list(OFFLINE)
    if name == "custom-disabled":
        options[-1] = options[-1][:-1] + ',"sample"]'
    if name == "empty":
        options[-1] = 'disabled_plugins=["agent","barbecue","buffer_picker","cool_search","fidget","git",' \
                      '"indent_guides","inlay_hints","lsp_symbols","neotree","project_search","session_restore","theme_browser"]'
    if name in ("file", "empty", "custom-disabled", "after", "again"):
        text = "\n".join(field.replace("=off", '="off"') for field in options)
    else:
        text = ""
    if name in ("plain", "unicode", "ascii", "no-color"):
        style = {"plain":"none", "no-color":"nerd_font"}.get(name, name)
        color = "false" if name == "no-color" else "true"
        text += f'\n[picker.icons]\nstyle="{style}"\ncolor={color}\n'
    if name in ("custom", "alias", "custom-disabled"):
        path = root / "sample.lua"
        path.write_text('local red=require("red")\nred.command{name="Observe",run=function(ctx) '
                        'ctx.ui.message("Observer called") end}\n')
        key = "notes" if name == "alias" else "sample"
        text += f"\n[plugins]\n{key}={json.dumps(str(path))}\n"
    (directory / "config.toml").write_text(text + "\n")


def run(exe, ref, root, name):
    flags = {
        "file": [], "empty": [], "custom-disabled": [],
        "flags": OFFLINE, "after": ["key_hints.enabled=false"], "again": ["disabled_plugins=[]"],
        "ai-last": [*OFFLINE[1:], OFFLINE[0]],
    }
    options = {
        "top": ["picker.input_position=top"], "light": ["theme=red-light.json"],
        "helix": ["editing_model=helix"],
    }
    frames = []
    with first_launch(exe, ref, home=root, expect_welcome=False, name="demo.txt",
                      defaults=flags.get(name, [*OFFLINE, "key_hints.enabled=false"]),
                      options=options.get(name, []), prepare=lambda home, _: setup(home, ref, name)) as (ed, _):
        ed.sees("NOR" if name == "helix" else "NORMAL")
        settle(ed, 0.30)
        for key in CASES[name]:
            if isinstance(key, tuple):
                ed.resize(*key)
            else:
                ed.send(key, frame=False)
            if key == ":ThemeBrowser\r":
                ed.sees("Themes")
            if key == ":Observe\r" and name != "custom-disabled":
                ed.sees("Observer called")
            settle(ed, 0.16)
            frames.append((*grid(ed), styled_cells(ed)))
    return frames


def compare(red, cases, show):
    count = wrong = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-status-") as tmp:
            root = Path(tmp).resolve() / "home"
            expected = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            actual = run(BINARY, False, root, name)
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                count += 1
                if diff := difference(a, b):
                    wrong += 1
                    print(name, i, diff)
                    if show:
                        print("Rust\n" + "\n".join(a[0]) + "\nK1\n" + "\n".join(b[0]))
    print(f"{count-wrong}/{count} styled plugin status screens matched.")
    if wrong:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
