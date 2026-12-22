"""Compare live RPC text panels, their action controls and owner-local notifications."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle
from rpc_status import ALPHA, ZULU, install
from welcome import first_launch

ESC, F1 = "\x1b", "\x1bOP"
CREATE, CONTENT, UPDATE, FOCUS, DISPOSE = (
    "red/TextPanel" + m for m in ("Create", "SetContent", "SetActions", "Focus", "Dispose")
)
RUN = {"id": "run", "label": "Run", "key": "Alt-r", "compact_label": "R"}
CLOSE = {"id": "close", "label": "Close", "compact_label": "x"}
BUTTONS = [RUN, CLOSE]
HIDDEN = RUN | {"key": "x", "show_in_header": False}
APPLY = {"id": "apply", "label": "Apply", "key": "a", "priority": "essential", "show_in_header": False}
LONG = "\n".join(f"line {i:02d} · abc" for i in range(36))


def request(method, fields=None, owner=ALPHA, name="preview"):
    return (owner, method, {"id": name, **(fields or {})})


def panel(**opts):
    return request(CREATE, {"title": "Preview", **opts})


def content(text="example\nsecond\nthird", **opts):
    return request(CONTENT, {"blocks": [{"id": "text", "text": text, **opts}]})


def set_actions(rows):
    return request(UPDATE, {"actions": rows})


FOCUS_IT, CLOSE_IT = request(FOCUS), request(DISPOSE)
RIGHT = panel(side="right", width=36)
FULL = panel(side="right", width=48, actions=BUTTONS)

CASES = {
    "first-row": [request(CREATE), content(), "\x1b[<0;5;1M\x1b[<0;5;1m", "q"],
    "narrow-control": [panel(width=17, actions=[HIDDEN]), content("narrow"), FOCUS_IT, "x", "q"],
    "title-disabled": [
        panel(title="Selection", actions=[HIDDEN, CLOSE | {"enabled": False}]),
        content(),
        FOCUS_IT,
        "x",
        F1,
        ESC,
        "q",
    ],
    "action-keeps-view": [
        FULL,
        content(LONG),
        FOCUS_IT,
        "gg",
        "4j",
        "2l",
        set_actions([HIDDEN]),
        "x",
        set_actions([RUN]),
        ESC + "r",
        "q",
    ],
    "alias": [
        panel(actions=[RUN | {"key": "^R"}]),
        content(),
        FOCUS_IT,
        "\x12",
        set_actions([RUN | {"key": "C-r"}, CLOSE | {"key": "^R"}]),
        "\x12",
        "q",
    ],
    "replaced-owner": [
        RIGHT,
        content(),
        request(CREATE, {"title": "Next", "side": "left"}, ZULU),
        request(CONTENT, {"blocks": [{"id": "2", "text": "do not replace"}]}, ZULU),
        FULL,
        content("replaced"),
        FOCUS_IT,
        ESC + "r",
        CLOSE_IT,
        request(FOCUS, owner=ZULU),
        "q",
    ],
    "mixed-tabs": [
        FULL,
        content("a\tb\nfoo\tbar\r\n\t  a + b\t= c;", format="code"),
        FOCUS_IT,
        "3l",
        "j",
        "k",
        "q",
    ],
    "limit-wide": [
        [175, 31],
        *[request(CREATE, {"width": 4, "title": f"P{i}"}, name=f"p{i}") for i in range(17)],
        request(CREATE, {"side": "right", "title": "replaced"}, name="p4"),
        request(DISPOSE, name="p6"),
        request(CREATE, {"title": "new"}, name="p16"),
    ],
    "long-code": [
        panel(width=23),
        content(
            "    fn main() {   let example = 1; }\n        return example;  \n", language="rs", format="code"
        ),
        FOCUS_IT,
        "$",
        "j",
        "j",
        "k",
        "q",
    ],
    "tabs-code": [
        RIGHT,
        content("\tfn example() {\n\t\tlet x = 123;\n\t}", format="code", language="rust"),
        FOCUS_IT,
        "j",
        "l",
        "q",
    ],
    "long-plain": [
        panel(width=24),
        content("  plain     words,  👋 compact.\n\n   Longer words here.    \n"),
        FOCUS_IT,
        "j",
        "l",
        "q",
    ],
    "light": [
        ":theme red-light\r",
        FULL,
        request(
            CONTENT,
            {
                "blocks": [
                    {"id": "a", "kind": "user", "text": "First"},
                    {"id": "b", "kind": "queued", "text": "Pending"},
                    {"id": "c", "kind": "agent", "text": "Response"},
                ]
            },
        ),
        FOCUS_IT,
        "j",
        "q",
    ],
    "focus-shift": [RIGHT, content(LONG), FOCUS_IT, "gg", "5j", "2l", ESC, FOCUS_IT, "q"],
    "refresh": [
        RIGHT,
        content(LONG),
        FOCUS_IT,
        "gg",
        "4j",
        content("header\n" + LONG),
        "j",
        content("reset\nsecond"),
        "q",
    ],
    "overwide": [panel(width=2**64 - 1), content(), FOCUS_IT, "q"],
    "overhigh": [panel(width=7000, side="top"), content(), FOCUS_IT, "q"],
    "side-by-side": [
        FULL,
        content(),
        request(CREATE, {"title": "Sibling", "side": "left"}, ZULU),
        request(FOCUS, owner=ZULU),
        "\x17w",
        "\x17w",
        "\x17W",
        "q",
    ],
    "close-window": [RIGHT, content(), FOCUS_IT, "\x17c", FOCUS_IT, set_actions(BUTTONS), CLOSE_IT],
    "stale-owner": [
        RIGHT,
        content("still here"),
        request(CREATE, {"title": "Temporary"}, ZULU),
        request(CONTENT, {"blocks": [{"id": "a", "text": "to disconnect"}]}, ZULU),
        request(FOCUS, owner=ZULU),
        (ZULU, "red/StatuslineSet", {"text": "Z disconnect"}),
        "disconnect",
        FOCUS_IT,
        "q",
    ],
    "mixed": [
        panel(actions=[HIDDEN, CLOSE, APPLY], width=48),
        content(),
        FOCUS_IT,
        "a",
        "x",
        F1,
        ESC,
        ESC,
        FOCUS_IT,
        "q",
    ],
    "narrow": [panel(width=17, actions=[HIDDEN, APPLY]), content(), FOCUS_IT, "a", "x", "q"],
    "hidden-no-key": [
        request(CREATE, {"actions": [HIDDEN | {"key": ""}]}),
        content(),
        FOCUS_IT,
        F1,
        "/Run",
        "\r",
        "\r",
        ESC,
    ],
    "hidden-off": [panel(actions=[HIDDEN | {"enabled": False}]), content(), FOCUS_IT, "x", "q"],
    "hidden-click": [
        panel(actions=[HIDDEN]),
        content("a\nb"),
        FOCUS_IT,
        "\x1b[<0;12;24M\x1b[<0;12;24m",
        "\x1b[<0;18;24M\x1b[<0;18;24m",
        "j",
        "\r",
        ESC,
    ],
    "hidden-update": [
        RIGHT,
        content(LONG),
        FOCUS_IT,
        "gg",
        "4j",
        set_actions([HIDDEN]),
        "x",
        set_actions([]),
        "x",
        ESC,
    ],
    "words": [
        RIGHT,
        content("alpha, beta123 --\nsecond line\n\nreset_雪"),
        FOCUS_IT,
        "w",
        "e",
        "W",
        "B",
        "2e",
        "E",
        "b",
        "G",
        "3B",
        "3w",
        "q",
    ],
    "page": [
        RIGHT,
        content(LONG),
        FOCUS_IT,
        "gg",
        "L",
        "H",
        "M",
        "\x04",
        "\x15",
        "\x06",
        "\x02",
        "G",
        "\x1b[5~",
        "\x1b[6~",
        "q",
    ],
    "endpoints": [
        RIGHT,
        content("   abc  \n  def", format="code"),
        FOCUS_IT,
        "^",
        "$",
        "k",
        "0",
        "\x1b[F",
        "\x1b[H",
        "j",
        "^",
        "q",
    ],
    "motion": [
        RIGHT,
        content("a\nbcdef\n\n\nghi\n\njklmnop"),
        FOCUS_IT,
        "3l",
        "4j",
        "3k",
        "8l",
        "6h",
        "99j",
        "gg",
        "q",
    ],
    "oversize": [panel(width=120), content(), FOCUS_IT, [42, 17], [121, 26], "q"],
    "opposite": [
        panel(side="right", width=63),
        request(CREATE, {"title": "Left", "width": 54}, name="b"),
        FOCUS_IT,
        request(DISPOSE, name="b"),
        "q",
    ],
    "invalid-lengths": [
        RIGHT,
        *[
            set_actions([HIDDEN | {k: "x" * n}])
            for k, n in (
                ("id", 65),
                ("label", 129),
                ("group", 129),
                ("compact_label", 65),
                ("key", 65),
                ("description", 513),
            )
        ],
        CLOSE_IT,
    ],
    "good-lengths": [
        RIGHT,
        set_actions(
            [
                HIDDEN
                | {
                    "id": "i" * 64,
                    "group": "g" * 128,
                    "description": "d" * 512,
                    "label": "x" * 128,
                    "compact_label": "c" * 64,
                }
            ]
        ),
        content(),
        FOCUS_IT,
        "x",
        CLOSE_IT,
    ],
    "help-run": [FULL, content(), FOCUS_IT, F1, "/Run", "\r", "\r", "q"],
    "help-key": [
        panel(actions=[RUN | {"key": "x", "description": "Do the work", "group": "Files"}]),
        content(),
        FOCUS_IT,
        F1,
        "/Files",
        ESC,
        ESC,
        "x",
        "q",
    ],
    "keys": [
        panel(actions=[RUN | {"key": "Ctrl-r"}, CLOSE | {"key": "X"}]),
        content(),
        FOCUS_IT,
        "\x12",
        "X",
        ESC,
    ],
    "not-shown": [
        panel(actions=[RUN | {"key": "x", "show_in_header": False}]),
        content("a\nb"),
        FOCUS_IT,
        "x",
        F1,
        ESC,
        "q",
    ],
    "empty-action": [request(CREATE, {"actions": BUTTONS}), content(), FOCUS_IT, ESC + "r", "q"],
    "compact": [panel(width=17, actions=BUTTONS), content(), FOCUS_IT, ESC + "r", "q"],
    "priority": [
        panel(
            width=16,
            actions=[
                RUN | {"label": "Additional", "priority": "secondary"},
                {"id": "go", "key": "x", "label": "Apply", "priority": "essential"},
                CLOSE,
            ],
        ),
        content(),
        FOCUS_IT,
        "x",
        "q",
    ],
    "disabled-button": [
        panel(width=36, actions=[RUN | {"enabled": False}, CLOSE]),
        content(),
        FOCUS_IT,
        F1,
        ESC,
        "q",
    ],
    "wide": [
        panel(title="Long title with 雪", actions=BUTTONS, width=20),
        content("👋 " * 22),
        FOCUS_IT,
        "j",
        "l",
        "q",
    ],
    "click": [
        FULL,
        content(),
        "\x1b[<0;85;1M\x1b[<0;85;1m",
        "\x1b[<0;88;1M\x1b[<0;88;1m",
        "\x1b[<0;92;1M\x1b[<0;92;1m",
    ],
    "resize": [FULL, content(LONG), FOCUS_IT, "gg", "4j", [66, 17], [125, 45], "q"],
    "recreate": [
        FULL,
        content(),
        FOCUS_IT,
        ESC + "r",
        panel(side="top", width=8),
        content("updated"),
        FOCUS_IT,
        ESC + "r",
        "q",
    ],
    "markdown": [
        RIGHT,
        content(
            "# Title\n\nA **strong** [link](https://example.invalid) and @name", format="markdown", kind="agent"
        ),
        FOCUS_IT,
        "j",
        "k",
        "q",
    ],
    "code": [FULL, content('{\n  "answer":true\n}', format="code", language="json"), FOCUS_IT, "j", "q"],
    "rust-code": [
        FULL,
        content("fn main() {\n    let n = 99;\n}", format="code", language="rs"),
        FOCUS_IT,
        "j",
        "q",
    ],
    "unknown-code": [
        RIGHT,
        content("a + b = two\nline two", format="code", language="no-syntax"),
        FOCUS_IT,
        "k",
        "q",
    ],
    "roles": [
        FULL,
        request(
            CONTENT,
            {
                "blocks": [
                    {"id": kind, "kind": kind, "text": kind + " line"}
                    for kind in ("user", "queued", "agent", "error", "activity", "action", "text")
                ]
            },
        ),
        FOCUS_IT,
        "j",
        "4j",
        "G",
        "q",
    ],
    "empty-content": [RIGHT, content(""), FOCUS_IT, "q", set_actions(BUTTONS), CLOSE_IT],
    "invalid-replace": [
        RIGHT,
        content(),
        panel(actions=[RUN, RUN]),
        panel(width=0),
        set_actions([RUN | {"key": "no"}]),
        FOCUS_IT,
        "j",
        "q",
    ],
    "invalid-ids": [
        request(CREATE, name="a" * 129),
        request(CREATE, name=" " * 3),
        request(CREATE, name="🌊" * 32),
        request(DISPOSE, name="🌊" * 32),
    ],
    "limit": [
        *[request(CREATE, {"side": "left", "width": 4, "title": f"P{i}"}, name=f"p{i}") for i in range(17)],
        request(CREATE, {"side": "right", "title": "replaced"}, name="p4"),
        request(DISPOSE, name="p6"),
        request(CREATE, {"title": "new"}, name="p16"),
    ],
    "basic": [RIGHT, content(), FOCUS_IT, "j", "k", ESC, "q"],
    "default": [request(CREATE), content(), FOCUS_IT, "q"],
    "left": [panel(side="left", width=32), content(), FOCUS_IT, "j", "\x17l", CLOSE_IT],
    "right": [RIGHT, content(), FOCUS_IT, "j", "\x17h", CLOSE_IT],
    "top": [panel(side="top", width=7), content(), FOCUS_IT, "j", "\x17j", CLOSE_IT],
    "bottom": [panel(side="bottom", width=7), content(), FOCUS_IT, "j", "\x17k", CLOSE_IT],
    "dispose": [RIGHT, content(), CLOSE_IT, CLOSE_IT, FOCUS_IT, content(), RIGHT],
    "replace": [RIGHT, content(), panel(side="left", title="New"), content("replacement"), FOCUS_IT, "q"],
    "action": [FULL, content(), FOCUS_IT, ESC + "r", "q"],
    "actions": [RIGHT, content(), set_actions(BUTTONS), set_actions([]), FOCUS_IT, "q"],
    "rebind": [
        FULL,
        content(LONG),
        FOCUS_IT,
        "gg",
        "3j",
        set_actions([RUN | {"key": "x"}]),
        "x",
        ESC + "r",
        "q",
    ],
    "shortcuts": [FULL, content(), FOCUS_IT, F1, ESC, "q"],
    "disabled": [panel(actions=[RUN | {"enabled": False}]), content(), FOCUS_IT, ESC + "r", "q"],
    "shared": [
        RIGHT,
        content("first owner"),
        request(FOCUS, owner=ZULU),
        request(CREATE, {"title": "Second", "side": "left", "actions": BUTTONS}, ZULU),
        request(CONTENT, {"blocks": [{"id": "second", "text": "second owner"}]}, ZULU),
        request(FOCUS, owner=ZULU),
        ESC + "r",
        "q",
        FOCUS_IT,
        "q",
    ],
    "missing": [FOCUS_IT, CLOSE_IT, content(), set_actions([]), RIGHT, CLOSE_IT, FOCUS_IT],
    "title": [panel(title="雪 é"), content("λ界👋 beta"), FOCUS_IT, "j", "q"],
    "invalid-id": [
        (ALPHA, m, p)
        for m in (CREATE, FOCUS, DISPOSE)
        for p in (None, {}, {"id": ""}, {"id": " \t"}, {"id": "🌊" * 32 + "."}, {"id": 3}, {"other": 1})
    ],
    "invalid-options": [
        panel(**p)
        for p in (
            {"side": "center"},
            {"side": None},
            {"title": 1},
            {"width": 0},
            {"width": -1},
            {"width": "30"},
            {"width": 1.5},
            {"options": {}},
            {"actions": None},
            {"actions": [{}]},
        )
    ],
    "invalid-blocks": [
        RIGHT,
        *[
            request(CONTENT, {"blocks": [b]})
            for b in (
                None,
                {},
                {"id": "sample"},
                {"text": "demo"},
                {"id": 2, "text": "demo"},
                {"id": "sample", "text": None},
                {"id": "sample", "detail": "a", "text": "demo"},
                {"id": "x", "kind": "undefined", "text": "a"},
                {"id": "x", "format": "html", "text": "a"},
                {"id": "x", "language": "json", "text": "a"},
                {"id": "x", "language": 1, "text": "a"},
            )
        ],
        CLOSE_IT,
    ],
    "invalid-actions": [
        RIGHT,
        *[
            set_actions(entries)
            for entries in (
                [None],
                [{}],
                [{"id": "a"}],
                [RUN | {"label": ""}],
                [RUN | {"compact_label": ""}],
                [RUN | {"key": "not a key"}],
                [RUN, RUN],
                [RUN, RUN | {"id": "b", "key": "Alt+r"}],
                [RUN | {"no_such": True}],
                [RUN | {"enabled": 1}],
                [RUN | {"priority": 1}],
                [RUN | {"priority": "low"}],
                [RUN | {"key": "", "id": str(i)} for i in range(17)],
            )
        ],
        CLOSE_IT,
    ],
}


def run(exe, reference, home, steps):
    def prepare(root, env):
        install(exe, root, env, steps)

    replies, screens = [], []
    with first_launch(exe, reference, home=home, prepare=prepare) as (ed, _):
        ed.send("q", frame=False)
        ed.sees("NORMAL")
        for i, step in enumerate(steps):
            if isinstance(step, tuple):
                command, method, params = step
                ed.send(f":{command} {i}\r", frame=False)
                answer = home / f"status-{i}.json"
                ed.wait(answer.exists, timeout=6)
                replies.append((i, json.loads(answer.read_bytes())))
            elif isinstance(step, list):
                ed.resize(*step)
            elif step == "disconnect":
                assert "to disconnect" in ed.screen
                (home / "disconnect").touch()
                ed.wait(lambda: "to disconnect" not in ed.screen and "still here" in ed.screen)
            else:
                ed.send(step, frame=False)
            settle(ed, 0.15)
            screens.append(frame(ed))
        advertised = {m for path in home.glob("*-methods.json") for m in json.loads(path.read_bytes())}
        notifications = {
            p.name: [json.loads(line) for line in p.read_bytes().splitlines()]
            for p in home.glob("*-panel-events.jsonl")
        }
    return replies, screens, notifications, advertised


def compare(red, names, show):
    failures = count = grids = events = 0
    for name in names:
        steps = CASES[name]
        with tempfile.TemporaryDirectory(prefix="rk-panels-", dir="/tmp") as folder:
            home = Path(folder).resolve() / "workspace"
            before, expected, calls, methods = run(red, True, home, steps)
            home.rename(home.with_name("original"))
            after, actual, delivered, offered = run(BINARY, False, home, steps)
            used = {s[1] for s in steps if isinstance(s, tuple)}
            assert used <= methods
            if used - offered:
                print(name, "missing methods", sorted(used - offered))
                failures += 1
            for left, right in zip(before, after, strict=True):
                count += 1
                failures += left != right
                if show or left != right:
                    print(name, left[0], "Rust", left[1], "K1", right[1])
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                grids += 1
                if diff := difference(a, b):
                    failures += 1
                    print(name, i, diff[:360])
            if calls != delivered or show and calls:
                print(name, "events", calls, delivered)
            failures += calls != delivered
            events += sum(map(len, calls.values()))
    print(f"{count} panel replies, {grids} styled screens, {events} events, {failures} differences.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
