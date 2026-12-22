"""Drive the terminal theme picker, live preview and appearance preferences."""

import argparse
import json
from pathlib import Path
import sys
import tempfile
import tomllib

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import grid, styled_cells, difference
from welcome import first_launch, BINARY

OPEN, EX = " t", ":ThemeBrowser\r"
ESC, ENTER, TAB, NEXT, PREV, SETTINGS = "\x1b", "\r", "\t", "\x0e", "\x10", "\x14"
UP, DOWN, ALL, HELP = ESC + "[A", ESC + "[B", "\x12", ESC + "OP"
WALK = [OPEN, NEXT, PREV, "red", " light", ESC]


def click(x, y):
    return f"{ESC}[<0;{x};{y}M{ESC}[<0;{x};{y}m"


WHEEL = ESC + "[<65;73;10M"
CASES = {
    "dark": WALK,
    "light": WALK,
    "ex": [EX, "gruvbox", DOWN, UP, ESC],
    "filter": [OPEN, "red light", "\x7f", "\x15", "red-light", ENTER],
    "arrow": [OPEN, DOWN, DOWN, UP, ENTER],
    "next": [OPEN, NEXT, NEXT, PREV, ENTER],
    "none": [OPEN, "nonesuch", "\r", ESC],
    "top": WALK,
    "wide": WALK,
    "narrow": WALK,
    "small": WALK,
    "tiny": [OPEN, NEXT, "red", ESC],
    "resize": [OPEN, (65, 12), "light", (138, 39), NEXT, ESC],
    "page": [OPEN, ESC + "[6~", ESC + "[5~", "\x04", "\x15", "\x06", "\x02", ESC],
    "reset": [OPEN, "gruv", "\x03"],
    "colors": [OPEN, "red", NEXT, ESC],
    "ascii": WALK,
    "unicode": WALK,
    "hidden": WALK,
    "empty": [OPEN, "abcdef", ESC, OPEN, " ", ESC],
    "multi": [OPEN, "Red", NEXT, ENTER, OPEN, ESC],
    "settings": [OPEN, SETTINGS, DOWN, ENTER, ESC, ESC],
    "toggle": [OPEN, SETTINGS, " ", DOWN, ENTER, TAB, ALL, ESC, ESC, ESC],
    "automatic": [OPEN, TAB, ALL, ALL, SETTINGS, DOWN, DOWN, ENTER, ESC, ESC],
    "light-slot": [OPEN, "gruvbox", ALL, TAB, ENTER],
    "dark-slot": [OPEN, "gruvbox", ALL, TAB, ESC],
    "no-switch": [OPEN, SETTINGS, DOWN, DOWN, UP, " ", ESC, ESC],
    "save-slot": [OPEN, SETTINGS, " ", DOWN, ENTER, "gruvbox", ALL, TAB, ENTER, ESC, ESC],
    "help": [OPEN, HELP, ESC, ESC],
    "slot-help": [OPEN, HELP, ESC, ESC],
    "settings-help": [OPEN, SETTINGS, HELP, ESC, ESC, ESC],
    "long": [OPEN, "unusuallylongfilter" * 3, ESC],
    "alias": [":themes\r", ESC, ":colorscheme\r", ESC, ":theme\r", ESC],
    "broken": [OPEN, "broken", ENTER, ESC],
    "incomplete": [OPEN, "missing", ENTER, ESC],
    "fix": [OPEN, "broken", ESC + "\x7f", "gruvbox", ESC],
    "user": [OPEN, "Moonlight Demo", ENTER],
    "layered": [OPEN, "Aardvark", DOWN, UP, ENTER],
    "literal": [OPEN, "red.json", ENTER, ESC],
    "history": [OPEN, "gruvbox", ENTER, OPEN, ESC + "[104;5u", "\x0c", ESC],
    "fixed-tab": [OPEN, TAB, ESC + "[Z", ESC],
    "top-preferences": [OPEN, SETTINGS, " ", DOWN, ENTER, ESC, ESC, ESC],
    "mouse-row": [OPEN, click(65, 9), click(74, 11), ENTER],
    "mouse-double": [OPEN, click(65, 9) * 2],
    "mouse-wheel": [OPEN, WHEEL, WHEEL, ESC + "[<64;73;10M", ESC],
    "mouse-hover": [OPEN, click(66, 10), click(20, 9), WHEEL, ESC],
    "mouse-help": [OPEN, click(108, 17), ESC, ESC],
    "mouse-choose": [OPEN, click(74, 10), click(62, 17)],
    "mouse-settings": [OPEN, click(72, 17), click(70, 9), click(70, 10), ESC, ESC, ESC],
    "mouse-space": [OPEN, SETTINGS, click(62, 17), click(62, 17), ESC, ESC],
    "mouse-outside": [OPEN, SETTINGS, click(15, 9), click(72, 10), ESC, ESC],
    "mouse-slot": [OPEN, SETTINGS, " ", DOWN, ENTER, click(82, 17), ESC, ESC, ESC],
    "paste": [OPEN, ESC+"[200~gruvbox"+ESC+"[201~", ESC],
    "alias-set": [":theme red-light.json\r", ESC, ":colorscheme red-light.json\r", ESC],
    "override": [OPEN, ESC, EX, ESC],
}
SIZES = {"narrow": (58, 18), "wide": (175, 44), "small": (37, 12), "tiny": (23, 8)}
AUTOMATIC = ("automatic", "light-slot", "dark-slot", "slot-help")


def steps_for(name):
    return [OPEN, ESC] if name.startswith("catalog/") else CASES[name]


def run(exe, reference, home, name):
    light = name in ("light", "light-slot")
    current = "red-light.json" if light else "red.json"
    if name.startswith("catalog/"):
        current = name.removeprefix("catalog/") + ".json"
    source = f'# Keep this note.\ntheme = "{current}"\n'
    if name in AUTOMATIC:
        source += '[appearance]\nmode = "terminal"\ndark_theme = "red.json"\nlight_theme = "red-light.json"\n'
    if name in ("ascii", "unicode", "hidden", "colors"):
        icon = {"hidden": "none", "colors": "nerd_font"}.get(name, name)
        source += f'[picker.icons]\nstyle = "{icon}"\ncolor = {str(name != "colors").lower()}\n'
    if name.startswith("top"):
        source += '[picker]\ninput_position="top"\n'

    def prepare(root, env):
        cfg = root / ("config/red" if reference else "config/red-k1")
        cfg.mkdir(parents=True)
        settings = source
        if name == "override":
            script = home / "choice.lua"
            script.write_text("""
local red = require("red")
red.command { name = "ThemeBrowser", run = function(ctx) ctx.ui.message("alternate color command") end }
""")
            settings += f'[plugins]\ntheme_browser={json.dumps(str(script))}\n'
        (cfg / "config.toml").write_text(settings)
        if name in ("broken", "incomplete", "fix", "user", "layered"):
            directory = cfg / "themes"
            directory.mkdir()
            if name in ("broken", "fix"):
                (directory / "broken.json").write_text("{garbage")
            if name == "incomplete":
                (directory / "missing.json").write_text('{"name":"Missing","colors":{}}')
            if name == "user":
                (directory / "moon.json").write_text(json.dumps({
                    "name":"Moonlight Demo", "extends":"red.json", "colors":{"editor.background":"#112233"}
                }))
            if name == "layered":
                (directory / "tabby.json").write_text(json.dumps({
                    "name":"Aardvark", "extends":"red-light.json", "colors":{"editor.background":"#fffff0"}
                }))

    frames, settings = [], []
    options = ["key_hints.enabled=false"]
    with first_launch(exe, reference, home=home, prepare=prepare, expect_welcome=False,
                      options=options) as (ed, cfg):
        ed.sees("untouched")
        ed.resize(*SIZES.get(name, (110, 27)))
        settle(ed, 0.2)
        for step in steps_for(name):
            if isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
            if step in (OPEN, EX) and name != "override":
                ed.sees("Themes")
            settle(ed, 0.3 if step in (OPEN, EX, ENTER, SETTINGS) else 0.18)
            frames.append((*grid(ed), styled_cells(ed)))
            current = (cfg / "config.toml").read_text()
            assert "# Keep this note." in current
            settings.append(tomllib.loads(current))
    return frames, settings


def compare(red, cases, show):
    failed = total = states = writes = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-appearance-") as tmp:
            home = Path(tmp).resolve() / "app"
            before, a = run(red, True, home, name)
            home.rename(home.with_name("rust"))
            after, b = run(BINARY, False, home, name)
            for i, (x, y) in enumerate(zip(before, after, strict=True)):
                total += 1
                if diff := difference(x, y):
                    failed += 1
                    print(name, i, repr(steps_for(name)[i]), diff)
                if a[i] != b[i]:
                    states += 1
                    print(name, i, "settings", a[i], b[i])
                if i and a[i] != a[i - 1]:
                    writes += 1
                if show:
                    for tag, data in [("Rust", x), ("K1", y)]:
                        print(name, i, tag, data[1], data[2])
                        print("\n".join(f"{n:02} {row}" for n, row in enumerate(data[0], 1) if row.strip()))
    print(f"{total-failed}/{total} theme screens, {total-states}/{total} config states and {writes} settings updates.")
    if failed or states:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--themes", action="store_true", help="open and cancel with each installed theme")
    args = parser.parse_args()
    names = args.cases or CASES
    if args.themes:
        themes = Path(__file__).resolve().parents[2] / "runtime/themes"
        names = ["catalog/" + p.stem for p in sorted(themes.glob("*.json"))]
    compare(args.red.resolve(), names, args.show)
