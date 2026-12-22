"""Exchange a large dirty split and its undo history between the two editors."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from directory_restore import CONFIG, BINARY, snapshot, terminal_frames


def launch(first, home, count):
    root = home / "project"
    root.mkdir(parents=True)
    for name in ("red", "red-k1"):
        cfg = home / "config" / name
        cfg.mkdir(mode=0o700, parents=True)
        (cfg / "config.toml").write_text(CONFIG)
        (cfg / "preferences.json").write_text('{"welcome_completed":true,"last_seen_version":"99.0.0"}')
    files = [root / f"doc-{i:06}.txt" for i in range(count)]
    for path in files:
        path.write_text(path.name + "\n")
    steps = [f":vsplit {files[-1].name}", "Enter", "iDRAFT ", "Escape"]
    # Expand the ordered names inside the private terminal. tmux can
    # reject a long argument packet before either editor starts.
    views = terminal_frames("/bin/sh", home, root, ["-c", 'exec "$1" doc-*.txt', "session", first], steps)
    return root, files, views


def verify(source, files, dirty):
    doc = json.loads(source.read_bytes())
    rows = doc["buffers"]
    assert len(rows) == len(files), len(rows)
    assert doc["current_buffer_index"] == len(files) - 1, doc["current_buffer_index"]
    root = doc["window_layout"]["root"]
    assert root["kind"] == "vertical", root["kind"]
    assert root["left"]["buffer_index"] == 0 and root["right"]["buffer_index"] == len(files) - 1
    for i, (row, path) in enumerate(zip(rows, files, strict=True)):
        modified = dirty and i == len(files) - 1
        assert row["index"] == i and Path(row["path"]) == path, (i, row["path"])
        assert row["contents"] == ("DRAFT " if modified else "") + path.name + "\n", (i, row["contents"])
        assert row["dirty"] == modified
        assert path.read_bytes() == (path.name + "\n").encode()
    return rows[-1]["cursor_x"], rows[-1]["cursor_y"]


def run(red, rust, home, count):
    first, second = (red, BINARY) if rust else (BINARY, red)
    root, files, frames = launch(first, home, count)
    saved = snapshot(home, rust)
    cursor = verify(saved, files, True)
    original = saved.read_bytes()
    if not rust:
        target = home / "config/red/sessions/detached-transfer"
        target.mkdir(parents=True, mode=0o700)
        (target / "latest.json").write_bytes(original)
        (target / "latest.json").chmod(0o600)
    print(f"Saved {count} buffers in {'Rust' if rust else 'K1'} with cursor {cursor}.")
    restored = terminal_frames(second, home, root, ["--resume"], ["u", "C-r", "u"])
    for i, (lines, _) in enumerate(restored):
        assert ("DRAFT " in "\n".join(lines)) == (i % 2 == 0), (i, lines[:3])
    assert saved.read_bytes() == original
    after = verify(snapshot(home, not rust), files, False)
    return frames + restored, cursor, after


def compare(red, count):
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-large-") as tmp:
        home = Path(tmp).resolve() / "home"
        left, a, b = run(red, True, home, count)
        home.rename(home.with_name("rust-first"))
        right, c, d = run(red, False, home, count)
        assert a == c and b == d, (a, c, b, d)
        for i, (before, after) in enumerate(zip(left, right, strict=True)):
            if before == after:
                continue
            for row, (x, y) in enumerate(zip(before[0], after[0], strict=True), 1):
                if x != y:
                    print(i, row, repr(x), repr(y))
            raise AssertionError((i, before[1], after[1]))
        print(f"{len(left)} matching terminal frames, two transfers, all {count} records and files checked.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("--buffers", type=int, default=502)
    args = parser.parse_args()
    compare(args.red.resolve(), args.buffers)
