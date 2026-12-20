"""Compare status-line previews, cancellation and exact persisted TOML."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch


def preview(exe, reference):
    with first_launch(exe, reference) as (ed, cfg):
        ed.send("q")
        path = cfg / "config.toml"
        assert not path.exists()
        ed.send(":statusline\r")
        ed.sees("Statusline Layout")
        ed.sees("Available")
        ed.send("lLK")
        ed.wait(lambda: ed.lines[ed.rows - 1].find("NORMAL") > ed.cols // 2)
        assert not path.exists()
        ed.send("s")
        ed.sees("saved status-line layout")
        saved = path.read_bytes()
        ed.send(":statusline\r")
        ed.sees("Statusline Layout")
        ed.send("x")
        ed.send("\x1b")
        ed.wait(lambda: (
            "Statusline Layout" not in ed.screen
            and ed.lines[ed.rows - 1].find("NORMAL") > ed.cols // 2
        ))
        assert path.read_bytes() == saved
        return saved


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    expected = preview(args.red.resolve(), True)
    actual = preview(BINARY, False)
    if expected != actual:
        raise AssertionError((expected, actual))
    print("Both previews, cancellation and the saved status-line TOML matched.")
