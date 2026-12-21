"""Drive the same terminal appearance reports through the two v5 session owners."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import styled_cells
from welcome import BINARY, first_launch


def appearance(exe, reference):
    options = (
        'appearance.mode="terminal"',
        'appearance.light_theme="red-light.json"',
        'appearance.dark_theme="red.json"',
    )
    with first_launch(exe, reference, options=options) as (ed, cfg):
        ed.send("q")
        ed.wait(lambda: "WELCOME TO RED" not in ed.screen)
        ed.send("iX")
        for code, background in ((2, b"250;248;247"), (1, b"16;16;20")):
            ed.raw = b""
            ed.send(f"\x1b[?997;{code}n")
            ed.wait(lambda: background in ed.raw)
        ed.send("Y")
        ed.sees("XYuntouched")
        ed.send("\x1b")
        ed.sees("NORMAL")
        assert not (cfg / "config.toml").exists()


def command_prompt(exe, reference, foreground):
    def install(root, env):
        directory = root / "config" / ("red" if reference else "red-k1") / "themes"
        directory.mkdir(parents=True)
        colors = {"editor.background": "#131724", "terminal.ansiBrightRed": "#ed6377"}
        if foreground:
            colors["editor.foreground"] = foreground
        data = {"name": "example", "type": "dark", "colors": colors, "tokenColors": []}
        (directory / "example.json").write_text(json.dumps(data))

    with first_launch(exe, reference, prepare=install) as (ed, _):
        ed.send("q")
        ed.send(" t")
        ed.sees("135 themes")
        ed.send("example")
        ed.wait(lambda: b"48;2;19;23;36m" in ed.ansi_rows[ed.rows])
        ed.send("\r", frame=False)
        ed.wait(lambda: "135 themes" not in ed.screen and " NORMAL " in ed.lines.get(ed.rows - 1, "")
                and ed.native_cursor is None)
        ed.send(":echo", frame=False)
        ed.wait(lambda: ed.lines.get(ed.rows) == ":echo" and ed.native_cursor == (6, ed.rows))
        return [cell for cell in styled_cells(ed) if cell[0] == ed.rows]


def choose(exe, reference):
    with first_launch(exe, reference) as (ed, cfg):
        path = cfg / "config.toml"
        ed.send("q")
        ed.send(":ThemeBrowser\r")
        ed.sees("134 themes")
        ed.raw = b""
        ed.send("red-light")
        ed.wait(lambda: b"250;248;247" in ed.raw)
        ed.raw = b""
        ed.send("\x1b")
        ed.wait(lambda: b"16;16;20" in ed.raw and "134 themes" not in ed.screen)
        assert not path.exists()
        ed.send(" t")
        ed.sees("134 themes")
        ed.send("\x14")
        ed.sees("[ ] Enable automatic switching")
        ed.sees("red-light (suggested)")
        ed.sees("red (current)")
        assert not path.exists()
        ed.send(" ")
        ed.sees("[x] Enable automatic switching")
        switched = path.read_bytes()
        ed.send("\x1b[B\r")
        ed.sees("Editing Light")
        ed.sees("19 themes")
        ed.send("gruvbox")
        ed.sees("No matching themes")
        ed.send("\x12")
        ed.sees("134 themes")
        ed.sees("gruvbox")
        ed.send("\t")
        ed.sees("Editing Dark")
        ed.sees("gruvbox")
        ed.send("\x12")
        ed.sees("115 themes")
        ed.sees("gruvbox")
        ed.send("\x1b[?997;2n")
        assert path.read_bytes() == switched
        ed.raw = b""
        ed.send("\r")
        ed.sees("Terminal: Light")
        ed.sees("gruvbox")
        ed.wait(lambda: b"250;248;247" in ed.raw)
        paired = path.read_bytes()
        ed.send("\x1b[?997;1n")
        ed.sees("Terminal: Dark")
        ed.wait(lambda: b"40;40;40" in ed.raw)
        ed.send(" ")
        ed.sees("[ ] Enable automatic switching")
        ed.send("\x1b")
        ed.sees("134 themes")
        ed.send("\x1b")
        ed.wait(lambda: "134 themes" not in ed.screen)
        fixed = path.read_bytes()
        return switched, paired, fixed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    for ink in (None, "#cae5cf"):
        assert command_prompt(args.red.resolve(), True, ink) == command_prompt(BINARY, False, ink)
    print("Both custom themes matched the command row and caret after switching.")
    appearance(args.red.resolve(), True)
    appearance(BINARY, False)
    print("Both v5 sessions followed light and dark reports without consuming typed text.")
    expected = choose(args.red.resolve(), True)
    actual = choose(BINARY, False)
    assert expected == actual, (expected, actual)
    print("Preview cancellation, 19 light and 115 dark themes, filtering and three TOML saves matched.")
