"""Follow document edits through a real Helix selection and RPC command."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rpc_documents import BINARY, ESC, call, result, run, snapshot
from rpc_edits import NEXT, apply, edit
from terminal_views import difference


# Wait for the command result, not only its earlier document edit.
# Then change both selected vowels, save, undo and save independently.
STEPS = [
    "%", "s", "[eo]", "\r", snapshot(include_selection=True),
    apply(4, [edit(0, 0, "plugin-", "")], **{"$settled": True}),
    "cZ", ESC, snapshot(), ":w! edited.txt\r", "u", snapshot(), ":w! restored.txt\r",
    call("Apply", {"expected_revision": result(11, "revision"),
                   "edits": [edit(0, 0, "wrong-", "")], "$during": [NEXT]}),
    snapshot(), snapshot(document_id=result(11)),
]


def observe(exe, reference, home):
    messages, screens, saved, methods, _ = run(
        exe, reference, home, "vowels", {"vowels": STEPS}, source="hello\n", helix=True,
    )
    assert {"red/DocumentApply", "red/DocumentSnapshot"} <= methods
    assert saved == [b"plugin-hZllZ\n", b"plugin-hello\n"], saved
    replies = dict(messages)
    assert replies[5]["result"]["transaction_id"] == 5
    assert replies[8]["result"]["text"].encode() == saved[0]
    assert replies[11]["result"]["text"].encode() == saved[1]
    assert replies[13]["error"]["code"] == -32003
    assert "current document changed" in replies[13]["error"]["message"]
    assert replies[14]["result"]["text"] == "other\n"
    # Save As gives the same open document a new name before the switch.
    previous = replies[11]["result"]
    assert previous["path"] == str(home / "edited.txt")
    assert replies[15]["result"] == {**previous, "path": str(home / "restored.txt")}, replies[15]
    assert (home / "other.txt").read_bytes() == b"other\n"
    return messages, screens


def verify_target(old, new):
    # Rust can leave a block at the old column on the l in plugin-.
    # Both actual edits still target the e and o at columns 9 and 12.
    assert old[1:3] == ((6, 1), None) and new[1:3] == (None, None)
    lines = old[0].copy()
    assert lines[0] == "  1 plugin-hello" and lines[-2].endswith("1:2")
    lines[-2] = lines[-2][:-1] + "9"
    assert lines == new[0]
    changed = {}
    for left, right in zip(old[3], new[3], strict=True):
        if left != right:
            assert left[:2] == right[:2]
            changed[left[:2]] = (left[2:], right[2:])
    assert changed == {
        (1, 5): (("l", b"", b"16;16;20", b"229;72;77"), ("l", b"", b"216;216;222", b"22;22;27")),
        (1, 12): (("e", b"", b"16;16;20", b"242;164;166"), ("e", b"", b"224;224;224", b"178;56;60")),
        (25, 94): (("2", b"1;", b"154;154;164", b"43;43;54"), ("9", b"1;", b"154;154;164", b"43;43;54")),
    }, changed


def compare(red, strict):
    with tempfile.TemporaryDirectory(prefix="rk-rpc-helix-", dir="/tmp") as tmp:
        root = Path(tmp).resolve() / "project"
        original, old = observe(red, True, root)
        root.rename(root.with_name("reference"))
        actual, new = observe(BINARY, False, root)
        assert original == actual, (original, actual)
        assert new[5][0][-2].endswith("1:9")
        corrected = 0
        for index, (a, b) in enumerate(zip(old, new, strict=True)):
            if a == b:
                continue
            if not strict and index == 5:
                verify_target(a, b)
                corrected += 1
            else:
                raise AssertionError((index, difference(a, b)))
        print(f"{len(original)} RPC replies, {len(new) - corrected} matching screens, "
              f"two exact saves, cursor differences checked separately = {corrected}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.strict)
