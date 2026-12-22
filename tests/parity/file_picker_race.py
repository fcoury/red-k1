"""Measure Enter before a search settles and reject any stale file choice."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from find_files import OPEN, setup, settle, first_launch, BINARY, difference, grid, styled_cells


def run(exe, reference, home):
    with first_launch(exe, reference, workspace="repo", home=home, name="repo/orig.txt",
                      expect_welcome=False, options=["key_hints.enabled=false"],
                      prepare=lambda h, env: setup(h, env, "default")) as (ed, cfg):
        ed.sees("untouched")
        ed.resize(115, 25)
        ed.send(OPEN, frame=False)
        ed.sees("8/8")
        ed.send("src", frame=False)
        ed.sees("3/8")
        assert "old.rs" in ed.screen and "main.rs" in ed.screen
        ed.send("main\r", frame=False)
        settle(ed, 0.2)
        ed.wait(lambda: "src/foo/main.rs" in ed.screen or ("› srcmain" in ed.screen and "1/8" in ed.screen))
        pending = "Find Files" in ed.screen
        if pending:
            assert "1/8" in ed.screen and "old.rs" not in ed.screen and "sample.rs" not in ed.screen
            ed.send("\r", frame=False)
        ed.sees("src/foo/main.rs")
        settle(ed, 0.08)
        assert "fn main()" in ed.screen and "Find Files" not in ed.screen
        history = json.loads((cfg / "preferences.json").read_bytes())["picker_history"]["find_files"]
        assert history == ["srcmain"], history
        return pending, (*grid(ed), styled_cells(ed))


def compare(red, attempts):
    timing = Counter()
    for _ in range(attempts):
        with tempfile.TemporaryDirectory(prefix="rk-enter-", dir="/tmp") as tmp:
            home = Path(tmp).resolve() / "project"
            first, a = run(red, True, home)
            home.rename(home.with_name("reference"))
            second, b = run(BINARY, False, home)
            timing[first, second] += 1
            assert not (diff := difference(a, b)), diff
    print(f"{attempts} matching final selections, screens and histories.")
    for (red_pending, k1_pending), count in sorted(timing.items()):
        print(f"{count} attempts required a second Enter with Rust={red_pending}, K1={k1_pending}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("--attempts", type=int, default=12)
    args = parser.parse_args()
    compare(args.red.resolve(), args.attempts)
