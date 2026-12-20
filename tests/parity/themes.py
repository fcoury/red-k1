"""Drive the same terminal appearance reports through the two v5 session owners."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    appearance(args.red.resolve(), True)
    appearance(BINARY, False)
    print("Both v5 sessions followed light and dark reports without consuming typed text.")
