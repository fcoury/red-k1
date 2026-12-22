"""Walk past the former file cap, open by line, and refresh a cached checkout."""

import argparse
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from find_files import OPEN, ESC, ENTER, REFRESH, first_launch, BINARY
from terminal_views import difference, grid, styled_cells


def create(root, count):
    root.mkdir()
    for i in range(count):
        folder = root / f"part-{i // 256:04}"
        if i % 256 == 0:
            folder.mkdir()
        (folder / f"entry-{i:06}.txt").touch()
    (root / "zz-last.txt").write_text("first\nsecond\nlast row\n")


def run(binary, reference, home, root, count):
    def prepare(folder, env):
        config = folder / ("config/red" if reference else "config/red-k1")
        config.mkdir(parents=True)
        (config / "config.toml").touch()

    frames = []
    with first_launch(binary, reference, home=home, workspace=root, name=root / "initial.txt",
                      prepare=prepare, expect_welcome=False) as (ed, _):
        ed.sees("untouched")

        def capture(keys, ready):
            start = time.monotonic()
            ed.send(keys, frame=False)
            ed.wait(lambda: ready in ed.screen and not any(
                message in ed.screen for message in ("Loading files...", "Searching...", "Scanning...", "Refreshing...")
            ), timeout=60)
            frames.append((*grid(ed), styled_cells(ed)))
            return (time.monotonic() - start) * 1000

        total = count + 2
        first = capture(OPEN, f"{total}/{total}")
        narrow = capture("zz-last:3", f"1/{total}")
        capture(ENTER, "3:1")
        assert "zz-last.txt" in ed.screen and "last row" in ed.screen
        again = capture(OPEN, f"{total}/{total}")
        fresh = root / "fresh-file.txt"
        fresh.write_text("available after refresh\n")
        refresh = capture(REFRESH, f"{total + 1}/{total + 1}")
        capture("fresh-file", f"1/{total + 1}")
        ed.send(ESC, frame=False)
        ed.wait(lambda: "Find Files" not in ed.screen)
        assert fresh.read_bytes() == b"available after refresh\n"
        fresh.unlink()
        assert (root / "zz-last.txt").read_text() == "first\nsecond\nlast row\n"
        print(f"{'Rust' if reference else 'K1'} {count} entries plus two files, "
              f"complete {first:.1f} ms, query {narrow:.1f} ms, reopen {again:.1f} ms, refresh {refresh:.1f} ms")
    return frames


def compare(red, count):
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-files-large-") as temporary:
        base = Path(temporary).resolve()
        root = base / "project"
        create(root, count)
        home = base / "test-home"
        before = run(red, True, home, root, count)
        home.rename(base / "reference")
        after = run(BINARY, False, home, root, count)
        for step, (a, b) in enumerate(zip(before, after, strict=True)):
            assert not (reason := difference(a, b)), (step, reason)
        print(f"{len(after)} settled screens matched.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("--files", type=int, default=50001)
    args = parser.parse_args()
    compare(args.red.resolve(), args.files)
