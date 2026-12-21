"""Exchange generated directory snapshots between the two standalone editors."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from replay import CONFIG
from standalone import terminal_frames
from terminal_test import BINARY

CASES = {
    "ordinary": ["j", "k", "R"],
    "changed": ["G", "R", "gg"],
    "missing": ["R", "i", "Escape", ":w", "Enter"],
    "replaced": ["R", "x", ":w!", "Enter"],
    "split": ["C-w", "w", "j", "C-w", "w"],
    "mixed": [":bn", "Enter", ":bp", "Enter", "j"],
    "root": ["j", "j", "Enter", "-", "R"],
    "longer": ["j", "R", "k"],
}


def snapshot(home, rust):
    cfg = home / ("config/red/sessions" if rust else "state/red-k1/sessions")
    path, = cfg.glob("*/latest.json")
    return path


def directory_data(saved, path):
    info = json.loads(saved.read_bytes())
    folder = info["buffers"][0]
    assert folder.get("directory") == str(path) and folder["path"] is None
    assert folder["disk_contents"] is None and not folder["dirty"]
    assert folder["saved_contents"] == folder["contents"]
    return {k: folder[k] for k in (
        "index", "contents", "saved_contents", "dirty", "cursor_x", "cursor_y", "viewport_top"
    )}


def run(red, rust, home, case):
    root = home / "project"
    sub = root / "folder"
    sub.mkdir(parents=True)
    path = root if case == "root" else sub
    for name in ("red", "red-k1"):
        cfg = home / "config" / name
        cfg.mkdir(parents=True, mode=0o700)
        (cfg / "config.toml").write_text(CONFIG)
        (cfg / "preferences.json").write_text('{"welcome_completed":true,"last_seen_version":"99.0.0"}')
    (sub / "old.txt").write_text("old entry\n")
    (root / "a.txt").write_text("ordinary file\n")
    args = ["." if case == "root" else "folder"]
    if case == "mixed":
        args.append("a.txt")
    keys = ["j", "j"]
    if case == "split":
        keys.extend([":vsplit a.txt", "Enter"])
    first, second = (red, BINARY) if rust else (BINARY, red)
    frames = terminal_frames(first, home, root, args, keys)
    original = snapshot(home, rust)
    before = directory_data(original, path)
    data = original.read_bytes()
    if not rust:
        # Only Rust needs a copy. K1 can read both stores directly.
        copy = home / "config/red/sessions/detached-test"
        copy.mkdir(parents=True, mode=0o700)
        (copy / "latest.json").write_bytes(data)
        (copy / "latest.json").chmod(0o600)
    if case in ("missing", "replaced", "changed"):
        (sub / "old.txt").unlink()
    if case in ("missing", "replaced"):
        sub.rmdir()
    if case == "replaced":
        sub.write_text("never overwrite me\n")
    if case in ("changed", "longer"):
        (sub / "later.txt").write_text("new entry\n")
    frames.extend(terminal_frames(second, home, root, ["--resume"], CASES[case]))
    assert original.read_bytes() == data
    assert (root / "a.txt").read_text() == "ordinary file\n"
    if case == "missing":
        assert not sub.exists()
    elif case == "replaced":
        assert sub.read_text() == "never overwrite me\n"
    after = directory_data(snapshot(home, not rust), path)
    return frames, before, after


def compare(red, cases):
    failed = total = 0
    for case in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-directory-") as tmp:
            home = Path(tmp).resolve() / "home"
            left, a, b = run(red, True, home, case)
            home.rename(home.with_name("rust-first"))
            right, c, d = run(red, False, home, case)
            assert a == c and b == d, (case, a, c, b, d)
            for i, (x, y) in enumerate(zip(left, right, strict=True)):
                total += 1
                if x == y:
                    continue
                failed += 1
                print(case, i, x[1], y[1])
                for line, (l, r) in enumerate(zip(x[0], y[0], strict=True), 1):
                    if l != r:
                        print(line, "Rust first", repr(l), "K1 first", repr(r))
                        break
    print(f"{total-failed}/{total} directory session frames, {len(cases)*2} cross-editor restores.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    opts = parser.parse_args()
    if not compare(opts.red.resolve(), opts.cases or CASES):
        raise SystemExit(1)
