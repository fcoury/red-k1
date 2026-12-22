"""Compare the focused and sibling views during a multi-line Vim reload."""

import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

BASE = "".join(f"{i:03} original data\n" for i in range(1, 121))
REWRITES = {
    "ends": ("prefix\n" + BASE + "suffix\n", "51G3l"),
    "dense": (BASE.replace("original data", "different value"), "56G$"),
    "spaced": (
        BASE.replace("003 ", "003prefix\n").replace("029 ", "029more\n").replace("104 ", "104suffix\n"),
        "61G7l",
    ),
    "removed": (
        BASE.replace("012 original data\n", "")
        .replace("033 original data\n", "")
        .replace("087 original data\n", ""),
        "61G7l",
    ),
    "sparse": (BASE.replace("001 ", "one ").replace("114 ", "another "), "50G"),
    "unicode": (BASE.replace("055 ", "055 🌊🌊👩‍💻 ").replace("109 ", "109 ✨ "), "55G8l"),
    "tabs": (BASE.replace("053 ", "053 \t").replace("070 ", "70 "), "53G8l"),
}
CASES = {
    f"{role}-{name}": (*values, role) for name, values in REWRITES.items() for role in ("focused", "sibling")
}


def run(exe, reference, root, case):
    after, move, role = CASES[case]

    def setup(work, config):
        (work / "sample.txt").write_text(BASE)

    frames = []
    writes = []
    with with_plugin(exe, reference, root, 'local red=require("red")', setup=setup, content=after) as (ed, _):
        source = root / "work/sample.txt"

        def key(text):
            ed.send(text, frame=False)
            settle(ed, 0.15)
            frames.append(frame(ed))

        key(move)
        key(":vs\r")
        key(move if role == "focused" else "12Gl")
        source.write_text(after)
        # The pane may retain the same top row after a sparse edit.
        ed.pump_for(0.86)
        frames.append(frame(ed))
        if role == "sibling":
            key("\x17w")
        key("x")
        key(":w!\r")
        writes.append(source.read_bytes())
        assert writes[0] != after.encode()
        key("u")
        key(":w!\r")
        writes.append(source.read_bytes())
        assert writes[1] == after.encode()
    return frames, writes


# Rust #535 also affects a focused window when an external rewrite
# changes display columns. Each case checks exactly what x will delete.
CURSORS = {
    # Terminal columns are one-based. Styled cell indexes count Python
    # characters, including all three code points in the joined emoji.
    "focused-dense": (73, 71, 72, "e", 70, "l", "056 different value", "056 different vaue"),
    "focused-unicode": (
        63,
        66,
        59,
        "👩‍💻",
        63,
        "o",
        "055 🌊🌊👩‍💻 original data",
        "055 🌊🌊👩‍💻 riginal data",
    ),
    "focused-tabs": (63, 66, 62, "o", 65, "g", "053 \toriginal data", "053 \toriinal data"),
}


def check_cursor(case, rust, k1, writes):
    old_x, new_x, old, old_char, new, target, original, changed = CURSORS[case]
    after = CASES[case][0]
    assert after.count(original) == 1
    assert writes == [after.replace(original, changed).encode(), after.encode()]
    assert rust[0] == k1[0] and rust[2] == k1[2]
    assert rust[1] == (old_x, 13) and k1[1] == (new_x, 13)
    assert rust[0][12][old : old + len(old_char)] == old_char
    assert k1[0][12][new] == target
    ink = (b"", b"16;16;20", b"229;72;77")
    text = (b"", b"216;216;222", b"22;22;27")
    expected = {(13, i): (ink, text) for i in range(old, old + len(old_char))}
    expected[13, new] = text, ink
    actual = {}
    for a, b in zip(rust[3], k1[3], strict=True):
        if a != b:
            assert a[:3] == b[:3]
            actual[a[:2]] = a[3:], b[3:]
    assert expected == actual, actual


def compare(red, names, strict=False):
    total = saves = failures = corrected = 0
    for name in names:
        with tempfile.TemporaryDirectory(prefix="vt", dir="/tmp") as tmp:
            root = Path(tmp).resolve() / "dir"
            left, before = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            right, after = run(BINARY, False, root, name)
            for i, (a, b) in enumerate(zip(before, after, strict=True)):
                saves += 1
                if a != b:
                    failures += 1
                    print(name, "different save", i)
            for i, (a, b) in enumerate(zip(left, right, strict=True)):
                if i == 3 and name in CURSORS and not strict:
                    check_cursor(name, a, b, before)
                    check_cursor(name, a, b, after)
                    corrected += 1
                    continue
                total += 1
                if diff := difference(a, b):
                    failures += 1
                    print(name, i, diff)
    print(f"{total} split screens, {corrected} cursor corrections, {saves} saves, {failures} differences.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--strict", action="store_true", help="include Rust’s stale cursor positions")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.strict)
