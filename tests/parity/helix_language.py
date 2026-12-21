"""Compare Helix LSP requests, source selections and delayed responses."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_views import ESC, WIN, painted
from terminal_views import difference
from welcome import BINARY, first_launch

SERVER = Path(__file__).resolve().parents[1] / "helix_lsp_fixture.py"
SOURCE = "👋ab foo = foo\n  bar();\nfinal\n"
CASES = {
    "highlights": ("ready", ["10l", " h", "cBOX", ESC, "write", "u", "write"]),
    "first": ("ready", ["4l", " h", "y", "p", "u"]),
    "format": ("ready", ["4l", "vll", "=", ESC, "write", "u", "write", "U"]),
    "reverse": ("ready", ["6l", "vhh", "=", ESC, "u"]),
    "multiple": ("ready", ["%sfoo\r", "="]),
    "empty": ("empty", ["4l", " h", "vll", "="]),
    "refused": ("reject", ["4l", " h", "="]),
    "disabled": ("disabled", [" h", "=", "gd", "gr", "gi", "gD", "gy"]),
    "unsupported": ("unsupported", ["4l", " h", "=", "gd", "gr", "gi", "gD", "gy"]),
    "moved": ("hold", ["4l", " h", "l", "h", "reply", "u"]),
    "edited": ("hold", ["4l", "=", "rZ", "reply", "u"]),
    "reused": ("hold", ["4l", WIN + "v", " h", WIN + "q", WIN + "v", "reply"]),
    "selection": ("hold", ["4l", "vll", "=", ";", "reply"]),
    "failed-navigation": ("reject", ["4l", "gd", "gi", "gr", "l", "h", "gD"]),
    "no-result": ("empty", ["4l", "gd", "gi", "gr"]),
    "navigate-after-undo": ("hold", ["4l", "gi", "rX", "u", "reply", "\x0f"]),
    "navigate-after-move": ("hold", ["4l", "gd", "l", "h", "reply", "\x0f"]),
    "navigate-after-split": ("hold", ["4l", WIN + "v", "gy", WIN + "q", WIN + "v", "reply"]),
    "navigate-cancel": ("many", ["4l", "gi", ESC, "\x0f"]),
    "many-references": ("many", ["4l", "gr", "\x0f", "\t"]),
    "choices": ("many", ["4l", "gd", "\x1b[B", "\r", "\x0f", "\t"]),
}
for variant in ("light", "wide", "top"):
    CASES["choices-" + variant] = CASES["choices"]
for command in ("gd", "gD", "gi", "gy", "gr"):
    CASES[command] = "ready", ["4l", command, "\x0f", "\t"]


def records(root):
    path = root / "server.log"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_bytes().split(b"\n")[:-1]]


def requests(root):
    return [(item["method"], item["params"]) for item in records(root)
            if "id" in item and item.get("method", "").startswith("textDocument/")]


def settle(ed, seconds=0.2):
    stop = time.monotonic() + seconds
    while time.monotonic() < stop:
        ed.pump()
    assert ed.proc.poll() is None


def trial(exe, reference, case):
    behavior, steps = CASES[case]
    options = ["editing_model=helix", "key_hints.enabled=false", "tabstop=6", "shiftwidth=3"]
    if case == "choices-light":
        options.append("theme=red-light.json")
    if case == "choices-top":
        options.append("picker.input_position=top")
    if behavior != "disabled":
        options.extend([
            "lsp.enabled=true", f"lsp.servers.rust.command={json.dumps(sys.executable)}",
            f"lsp.servers.rust.args={json.dumps([str(SERVER), behavior])}",
        ])
    with first_launch(exe, reference, content=SOURCE, options=options, name="sample.rs") as (ed, folder):
        root = folder.parents[1]
        source = root / "sample.rs"
        if case == "choices-wide":
            ed.resize(130, 32)
        ed.send("q")
        if behavior != "disabled":
            ed.wait((root / "opened").exists)
        settle(ed)
        frames, saved = [], []
        for step in steps:
            if step == "reply":
                assert requests(root), case
                (root / "release").touch()
                ed.wait((root / "sent").exists)
                settle(ed, 0.45)
            elif step == "write":
                ed.send(":w!\r", frame=False)
                ed.sees("written")
                saved.append(source.read_bytes())
            else:
                ed.send(step, frame=False)
                if behavior == "hold" and step in (" h", "=", "gd", "gi", "gy"):
                    ed.wait(lambda: bool(requests(root)))
                settle(ed, 0.35 if step in (" h", "=", ESC + "k", "gd", "gi", "gy", "gr", "gD") else 0.15)
            lines, cursor, native, styles = painted(ed)
            lines[-1] = lines[-1].replace(str(source), "<file>")
            frames.append((step, (lines, cursor, native, styles)))
        actual = requests(root)
        for _, params in actual:
            assert params["textDocument"]["uri"] == source.as_uri()
            params["textDocument"]["uri"] = "<source>"
        if behavior in ("ready", "hold", "reject", "many", "empty") and case != "multiple":
            assert actual, case
        if saved:
            assert saved[-1] == SOURCE.encode()
            assert saved[0] != saved[-1]
        return frames, saved, actual


def compare(red, cases):
    count = failed = writes = protocol = 0
    for case in cases:
        expected, old, requested = trial(red, True, case)
        actual, new, sent = trial(BINARY, False, case)
        assert old == new, (case, old, new)
        assert requested == sent, (case, requested, sent)
        writes += len(old)
        protocol += len(requested)
        for (key, a), (_, b) in zip(expected, actual, strict=True):
            count += 1
            if diff := difference(a, b):
                failed += 1
                print(f"{case} {key!r} {diff}")
    print(f"{count-failed}/{count} Helix language screens, {protocol} requests and {writes} saves matched.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
