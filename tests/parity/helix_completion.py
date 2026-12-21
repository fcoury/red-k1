"""Compare Helix popup previews and the edits that actually reached disk."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_language import ESC, SERVER, painted, requests, settle
from terminal_views import difference
from welcome import BINARY, first_launch

UP = ESC + "[A"
DOWN = ESC + "[B"
CTRL_X = "\x18"
CTRL_C = "\x03"
CTRL_SPACE = "\x00"
CTRL_N = "\x0e"
CTRL_P = "\x10"
BT = ESC + "[Z"
LEFT = ESC + "[D"
BS = "\x7f"
WORDS = "firstArg finalArg secondArg\n  aaa\nlast\n"
SOURCE = "fn f() {\n  call();\n}\n"
MANUAL = ["j2li", CTRL_X]
FILL = [CTRL_X, DOWN, "\r", "z", "\t", "abc", "\t", "!", ESC, "save", "u", "save"]
CASES = {
    "repeat": MANUAL + [DOWN, "\r", ESC, "j0", ".", "save", "u", "save", "u", "save"],
    "repeat-filter": [
        "j2li",
        "f",
        CTRL_X,
        "i",
        "n",
        DOWN,
        "\r",
        ESC,
        "j0",
        ".",
        "save",
        "u",
        "save",
        "u",
        "save",
        "u",
        "save",
    ],
    "repeat-typed": MANUAL + [DOWN, "Z", ESC, "j0", ".", "save", "u", "save", "u", "save"],
    "repeat-counted": MANUAL + [DOWN, ESC, "j0", "2.", "save", "u", "save", "u", "save"],
    "repeat-words": ["j2li", "f", CTRL_X, DOWN, DOWN, "\r", ESC, "j0", ".", "save", "u", "u", "u", "save"],
    "repeat-canceled": [
        "j2li",
        "f",
        CTRL_X,
        "i",
        DOWN,
        CTRL_C,
        "Z",
        ESC,
        "j0",
        ".",
        "save",
        "u",
        "u",
        "save",
    ],
    "repeat-snippet": [
        "j2li",
        CTRL_X,
        DOWN,
        "\r",
        "z",
        "\t",
        "abc",
        "\t",
        "!",
        ESC,
        "j0",
        ".",
        "save",
        "u",
        "u",
        "save",
    ],
    "repeat-multi": ["%sf\r", "i", CTRL_X, DOWN, "\r", ESC, ";", "j0", ".", "save", "u", "u", "save"],
    "repeat-extra": ["%sf\r", "a", CTRL_X, "i", DOWN, "\r", ESC, ";", "k0", ".", "save", "u", "u", "save"],
    "tab": ["j2li", "\t", "\t", "z", ESC, "save", "u", "save"],
    "tab-leading": ["ji", "\t", "x", ESC, "save", "u", "save"],
    "tab-words": ["j3li", "\t", "z", ESC, "save", "u", "save"],
    "tab-multi": ["%sf\r", "i", "\t", "z", ESC, "save", "u", "save"],
    "snippet": ["j2li", *FILL],
    "snippet-light": ["j2li", *FILL],
    "mirror": ["j2li", *FILL],
    "multi-fields": ["%sf\r", "i", *FILL],
    "multi-mirror": ["%sf\r", "i", *FILL],
    "auto": ["o", "f", "i", DOWN, "\t", "\r", ESC, "u", "U"],
    "words": ["j2li", "f", CTRL_SPACE, DOWN, "\t", "\r", ESC, "u", "U"],
    "additional": ["%sf\r", "a", CTRL_X, "i", DOWN, "\r", ESC, "save", "u", "save"],
    "overlap": ["%sf\r", "a", CTRL_X, "i", DOWN, "\r", CTRL_C, ESC, "u"],
    "multiline": ["\x17v", "A", CTRL_X, "\t", CTRL_C, ESC],
    "cancel-typed": ["j2li", "f", CTRL_X, "i", "n", DOWN, CTRL_C, "Z", ESC, "u", "u"],
    "words-enter": ["j2li", "f", CTRL_X, DOWN, DOWN, "\r", ESC, "u", "u"],
    "emoji": ["j2li", "👋", CTRL_X, DOWN, "\r", ESC, "u", "u"],
    "filtered-words": ["j2li", "f", CTRL_X, "i", "n", DOWN, "\r", ESC, "u", "u"],
    "words2": ["j2li", CTRL_X, DOWN, CTRL_N, CTRL_P, BT, UP, CTRL_C, "z", ESC],
    "none": ["j2li", "zz", CTRL_SPACE, ESC],
    "picker": MANUAL + [DOWN, DOWN, "\t", "\t", BT, UP, CTRL_C, ESC, "u"],
    "implicit": MANUAL + ["\r", ESC, "u"],
    "accept": MANUAL + [DOWN, "\r", ESC, "save", "u", "save", "U", "save", "u", "save"],
    "cancel": MANUAL + [DOWN, CTRL_C, ESC, "save", "u"],
    "enter": MANUAL + [DOWN, ESC, "save", "u", "save", "U"],
    "query": ["j2li", "f", CTRL_X, "i", "n", DOWN, "\r", ESC, "save", "u", "save", "u", "save"],
    "typed": MANUAL + [DOWN, "Z", ESC, "save", "u", "save", "u", "save"],
    "miss": MANUAL + ["z", BS, DOWN, "\r", ESC],
    "control": MANUAL + [CTRL_P, CTRL_N, CTRL_N, CTRL_P, CTRL_C, ESC],
    "arrow": MANUAL + [DOWN, LEFT, "A", ESC, "save", "u", "save"],
    "multi": ["%sf\r", "i", CTRL_X, DOWN, "\r", ESC, "save", "u", "save"],
    "trigger": ["j2li", ".", "f", DOWN, "\r", ESC],
    "open": ["j6li", "(", CTRL_X, DOWN, "\t", "\r", ESC, "save", "u", "save", "u", "save"],
    "filtered": ["j2li", "fi", CTRL_SPACE, DOWN, DOWN, CTRL_C, ESC, "save", "u", "save"],
}


def trial(exe, reference, case):
    server = "words" not in case and not case.startswith("tab") and case not in ("auto", "none")
    mode = case if case in ("additional", "overlap", "multiline", "snippet", "mirror") else "combined"
    if case in ("multi-fields", "snippet-light", "repeat-snippet"):
        mode = "snippet"
    if case == "multi-mirror":
        mode = "mirror"
    if case == "repeat-extra":
        mode = "additional"
    rust = server or case in ("tab", "tab-leading", "tab-multi")
    content = SOURCE if rust else WORDS
    name = "sample.rs" if rust else "sample.txt"
    options = ["editing_model=helix", "key_hints.enabled=false"]
    if case == "snippet-light":
        options.append("theme=red-light.json")
    if case in ("additional", "overlap", "repeat-extra"):
        content = "👋\nfoo foo\n"
    if case == "multiline":
        name = "food.md"
        content = "f\n\n| Fruit | Value |\n| --- | --- |\n| **pear** | 7 |\n"
    if server:
        language = "markdown" if case == "multiline" else "rust"
        options.extend(
            [
                "lsp.enabled=true",
                f"lsp.servers.{language}.command={json.dumps(sys.executable)}",
                f"lsp.servers.{language}.args={json.dumps([str(SERVER), mode])}",
                "completion.auto_trigger=false",
                "completion.buffer_words=false",
            ]
        )
    with first_launch(exe, reference, content=content, options=options, name=name) as (ed, folder):
        root = folder.parents[1]
        source = root / name
        ed.send("q")
        if server:
            ed.wait((root / "opened").exists)
        settle(ed)
        frames, saved = [], []
        for key in CASES[case]:
            if key == "save":
                ed.send(":w!\r", frame=False)
                ed.sees("written")
                saved.append(source.read_bytes())
            else:
                ed.send(key, frame=False)
                settle(ed, 0.35 if server else 0.2)
            lines, cursor, native, styles = painted(ed)
            lines[-1] = lines[-1].replace(str(source), "<file>")
            frames.append((key, (lines, cursor, native, styles)))
        protocol = requests(root)
        for method, params in protocol:
            assert params["textDocument"]["uri"] == source.as_uri(), (case, method)
            params["textDocument"]["uri"] = "<file>"
        if server and case != "trigger":
            assert any(method == "textDocument/completion" for method, _ in protocol), (case, protocol)
        if case.startswith("repeat"):
            assert saved[-1] == content.encode()
            assert sum(method == "textDocument/completion" for method, _ in protocol) <= 1
        elif mode in ("snippet", "mirror"):
            expected = b"function(z, abc)!" if mode == "snippet" else b"fun(z, z, abc)!"
            assert saved[0].count(expected) == (2 if case.startswith("multi-") else 1)
            assert saved[1] == content.encode()
        if case == "additional":
            assert saved == ["λ\nFilledoo Filledoo\n".encode(), content.encode()]
        if case == "cancel":
            assert saved == [content.encode()]
        if case == "multi":
            assert saved[0].count(b"finalArg") == 2
        if case in ("enter", "accept", "typed", "multi", "open", "filtered", "arrow"):
            assert content.encode() in saved
        return frames, saved, protocol


def compare(red, cases):
    count = failed = writes = protocol = 0
    for case in cases:
        expected, old, requested = trial(red, True, case)
        actual, new, sent = trial(BINARY, False, case)
        assert old == new, (case, old, new)
        assert requested == sent, (case, requested, sent)
        writes += len(old)
        protocol += len(requested)
        for (key, left), (_, right) in zip(expected, actual, strict=True):
            count += 1
            if diff := difference(left, right):
                failed += 1
                print(f"{case} {key!r} {diff}")
    print(
        f"{count-failed}/{count} Helix completion screens, {protocol} requests and {writes} saves matched."
    )
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
