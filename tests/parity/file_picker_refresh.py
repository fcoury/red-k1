"""Search the previous index while a replacement scan is still in flight."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from file_picker_large import create
from find_files import OPEN, ESC, ENTER, REFRESH, BINARY, first_launch, difference, grid, styled_cells


def run(binary, reference, home, root, additions, count):
    def prepare(folder, env):
        config = folder / ("config/red" if reference else "config/red-k1")
        config.mkdir(parents=True)
        (config / "config.toml").touch()

    def frame():
        return (*grid(ed), styled_cells(ed))

    frames = []
    states = []
    with first_launch(binary, reference, home=home, workspace=root, name=root / "initial.txt",
                      prepare=prepare, expect_welcome=False) as (ed, _):
        ed.sees("untouched")
        ed.send(OPEN, frame=False)
        ed.sees("2/2")
        frames.append(frame())
        # Move the prepared tree into scope in one operation. Cancel the
        # first replacement while the old index can still answer queries.
        additions.rename(root / "added")
        try:
            ed.send(REFRESH + "zzret", frame=False)
            ed.wait(lambda: "Refreshing..." in ed.screen and "› zzret" in ed.screen
                    and "zz-retain.txt" in ed.screen and "initial.txt" not in ed.screen.split("› zzret")[0])
            states.append("filtered")
            ed.send(ESC, frame=False)
            ed.wait(lambda: "Find Files" not in ed.screen)
            assert "untouched" in ed.screen
            ed.send(OPEN, frame=False)
            # A fast scan can finish before Escape reaches the owner.
            # If we see a second refresh, it must serve the old list.
            complete = f"{count + 3}/{count + 3}"
            ed.wait(lambda: complete in ed.screen or ("Refreshing..." in ed.screen and "zz-retain.txt" in ed.screen),
                    timeout=60)
            states.append("refresh" if complete not in ed.screen else "complete")
            ed.wait(lambda: complete in ed.screen, timeout=60)
            frames.append(frame())
            ed.send("zz-last:3", frame=False)
            ed.sees(f"1/{count + 3}")
            frames.append(frame())
            ed.send(ENTER, frame=False)
            ed.sees("3:1")
            assert "zz-last.txt" in ed.screen and "last row" in ed.screen
            frames.append(frame())
        finally:
            (root / "added").rename(additions)
    assert (root / "zz-retain.txt").read_bytes() == b"already indexed\n"
    print("Rust" if reference else "K1", " then ".join(states))
    return frames


def compare(red, count):
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-refresh-") as tmp:
        base = Path(tmp).resolve()
        additions = base / "incoming"
        create(additions, count)
        root = base / "project"
        root.mkdir()
        (root / "zz-retain.txt").write_text("already indexed\n")
        home = base / "test-home"
        before = run(red, True, home, root, additions, count)
        home.rename(base / "red")
        after = run(BINARY, False, home, root, additions, count)
        for step, (a, b) in enumerate(zip(before, after, strict=True)):
            assert not (reason := difference(a, b)), (step, reason)
        print(f"{len(after)} settled screens and in-flight filtering matched.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("--files", type=int, default=100001)
    args = parser.parse_args()
    compare(args.red.resolve(), args.files)
