"""Compare startup diagnostics, original source targets and ordered overrides."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

OPEN = ":config-diagnostics\r"
ESC = "\x1b"
DOWN = ESC + "[B"
SOURCE = "wrap=false\n# A user note\nscrolloff=-1\n[search]\nwrong=true\n"
FIELD = [OPEN, DOWN, ESC, OPEN, "scrolloff", "\r"]
CLI = [OPEN, "tabstop", "\r", OPEN, "disabled", ESC]
CASES = {
    "bad": ("wrap=[", 96, 26, [], [ESC, OPEN, "cfg002", ESC]),
    "bad-enter": ("wrap=true\n\n[search\n", 141, 30, [], ["cfg002", "\r"]),
    "bad-light": ("wrap=[", 135, 34, ["theme=red-light.json"], [ESC, OPEN, DOWN, ESC]),
    "one": ("tabstop=0\n", 108, 27, [], [OPEN, "cfg102", "\r"]),
    "field": (SOURCE, 96, 26, [], FIELD),
    "wide": (SOURCE, 217, 34, [], FIELD),
    "narrow": (SOURCE, 63, 18, [], FIELD),
    "light": (SOURCE, 104, 29, ["theme=red-light.json"], FIELD),
    "top": (SOURCE, 97, 25, ["picker.input_position=top"], FIELD),
    "warning": (SOURCE, 134, 28, [], [OPEN, "wrong", "\r"]),
    "filter": (SOURCE, 140, 33, [], [OPEN, "CFG1", "01", "\x7f", "02", ESC]),
    "words": (SOURCE, 87, 22, [], [OPEN, "type scroll", ESC]),
    "none": (SOURCE, 116, 34, [], [OPEN, "absent config", "\r", ESC]),
    "icons": ("[picker.icons]\nstyle='ascii'\n", 119, 29, [], [OPEN, "picker", ESC]),
    "clean": ("wrap=true\n", 152, 26, [], CLI),
    "short": ("wrap=true\n", 92, 16, [], CLI),
    "flags": (SOURCE, 130, 32, [], CLI),
    "after-open": (SOURCE, 220, 28, [], [OPEN, "cfg102 scrolloff", "\r", OPEN + "tabstop", "\r"]),
    "resize": (SOURCE, 96, 31, [], [OPEN, (122, 31), (84, 25), "tabstop", DOWN, ESC]),
    "preview": (SOURCE, 112, 25, [], [OPEN, ESC+"p", DOWN, ESC+"p", ESC]),
    "cli-scroll": (SOURCE, 72, 17, [], [OPEN, "disabled", "\x06", "\x02", ESC]),
}


def run(exe, reference, home, name):
    source, cols, rows, options, steps = CASES[name]
    config = home / "config/red/config.toml"

    def prepare(root, env):
        config.parent.mkdir(parents=True)
        config.write_text(source)

    # Both programs inspect the same absolute spelling and bytes. This
    # also compares the unmodified path shown in the preview and on open.
    args = None if reference else ["--config-file", str(config), str(home / "demo.txt")]
    frames = []
    with first_launch(exe, reference, name="demo.txt", home=home, expect_welcome=False,
                      prepare=prepare, options=[*options, "tabstop=5"], startup_args=args) as (ed, _):
        ed.resize(cols, rows)
        ed.sees("untouched")
        for keys in ["", *steps]:
            if isinstance(keys, tuple):
                ed.resize(*keys)
            elif keys:
                ed.send(keys, frame=False)
            if keys == OPEN:
                ed.sees("Configuration diagnostics")
            settle(ed, 0.15)
            frames.append((*grid(ed), styled_cells(ed)))
        assert config.read_bytes() == source.encode()
    return frames


def compare(red, cases):
    checked = failures = 0
    for case in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-cfg-") as tmp:
            home = Path(tmp).resolve() / "repo"
            before = run(red, True, home, case)
            home.rename(home.with_name("reference"))
            after = run(BINARY, False, home, case)
            for i, (a, b) in enumerate(zip(before, after, strict=True)):
                checked += 1
                if diff := difference(a, b):
                    failures += 1
                    print(f"{case} {i} {diff}")
    print(f"{checked-failures}/{checked} styled configuration screens matched.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
