"""Compare Helix clipboard actions without using a desktop clipboard."""

import argparse
import base64
from contextlib import contextmanager
import json
from pathlib import Path
import re
import socket
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import capture, difference
from welcome import BINARY, OFFLINE, first_launch
from wire import owner

TEXT = "a bb ccc\nsecond line\n"
SELECT = ["%", "sa|bb\r"]
ESC = "\x1b"
SPACES = [" y", " Y", " p", " P", " R"]
CASES = {
    "system": [*SELECT, " y", " P", "u", " p", "u", " R", "u", " Y", " R", "u"],
    "external": [*SELECT, " y", "=outside 👋", " p", "u", " Y", "=bar\r\n", " P", "u", "=新", " R", "u"],
    "register": [*SELECT, '"+y', '"+p', "u", '"+P', "u", '"+R', "u", '"+d', "u", '"+c', "M", ESC, "u"],
    "primary": [*SELECT, '"*y', '"*p', "u", '"*P', "u", '"*R', "u", '"*d', "u"],
    "refused": [*SELECT, " y", " p", " P", " R", '"+y', '"+p', '"+d', '"+c', '"*d', "u"],
    "empty": [" p", " P", " R", '"+p', '"*p', '"*d', "u"],
    "unavailable": [*SELECT, '"*y', '"*p', '"*R', '"*c', '"*d', "u"],
    "write-only": [*SELECT, " y", " p", "u", '"+d', "u", '"*y', '"*p', "u"],
    "legacy": [*SELECT, " y", " p", "u", '"+d', "u", '"*y', '"*p', "u"],
    "count": [*SELECT, " y", "2 p", "u", '2"+p', "u", "v", " Y", "v", " y", "v", " p", "u"],
    "disabled": [*SELECT, *SPACES, '"+y', '"+p', '"+R', '"*p', '"+d', "u", ESC],
    "insert": ["i", "\x12", "+", ESC, "u", "i", "\x12", "*", ESC, "u"],
    "select": ['"', "+", "y", '"', "*", "p", "u", "U", "U", ESC, '"', "a", "Y", ESC],
    "empty-text": ["=", " p", " R", "u", '"+p', '"+R', "u", "v", " p", ESC],
    "named": [*SELECT, " y", '"ay', " y", '"ap', "u", '"a p', "u", '"a Y', '"ap', "u"],
    "disabled-insert": ["i", "\x12", "+", ESC, "v", '"+c', ESC],
    "history": ["=", *SELECT, " y", '"+/', "bb", "\r", "n", "N", '"ap', ESC],
    "changed": [" y", '"+/', "bb", "=outside", "\r", "n", ESC],
    "unrelated": ['"+/', "bb", "\r", "n", ESC, '"*/', "a", "\r"],
    "search": ["=", *SELECT, '"+*', "n", "N", ESC],
    "repeat-search": ["=bb", '"+n', "=a", '"+N'],
    "primary-history": ['"*y', '"*/', "b", "\r", "n", "N", '"a*', '"**', "n"],
    "same": [" y", '"+/', "a", "\r", '"+/', "\r", "n", "N", '"++', ESC],
    "star": ['"a*', '"**', "n", "N", ESC],
    "denied-search": ['"+/', ESC, '"+*', "n", '"*/', ESC, '"**'],
    "denied-history": ["=", '"+/', "bb", "\r", "n", "N", '"+*', ESC],
    "selection": [" y", '"+s', "a", "\r", "n", ESC, '"*/', "bb", "\r", "N"],
    "record-macro": ['"+Q', "l", "Q", "h", '"', "+", "q"],
    "refused-macro": ['"+Q', "l", "Q", "h", '"+q', ESC],
    "replay": ["=l", '"+q', '="+p', '"+q', ESC, "=rX<invalid>", '"+q'],
    "resume": ['=l"+pI!<esc>', '"+q', "u", "u"],
    "nested": ["=l", '"aQ', '"+p', "l", "Q", "h", "=bb", '"aq', "u"],
    "invalid-macro": ["=rX<invalid>", '"+q', "u", ESC],
    "self-reference": ['="+q', '"+q', ESC],
    "typing": ["i", "\x12", "+", "z", ESC, "u", "u"],
    "normal-control-r": [" y", "\x12", '"', "+", "p", "u"],
    "function-key": ["<F12>", ESC],
    "visual": [*SELECT, "v", " p", "u", "v", '"+d', "u", "v", '"+c', "X", ESC, "u"],
}


def send(stream, msg):
    stream.write(json.dumps(msg, ensure_ascii=False).encode() + b"\n")
    stream.flush()


def read(stream):
    msg = json.loads(stream.readline())
    assert msg["type"] != "error", msg
    return msg


@contextmanager
def attached(exe, reference, enabled):
    with tempfile.TemporaryDirectory(prefix="hx-", dir="/tmp") as tmp:
        root = Path(tmp).resolve()
        env = dict(HOME=str(root), XDG_CONFIG_HOME=str(root / "cfg"),
                   XDG_STATE_HOME=str(root / "state"), PATH="/usr/bin:/bin", TERM="xterm-256color")
        directory = root / ("cfg/red" if reference else "cfg/red-k1")
        endpoint = directory / "run" if reference else root / "state/red-k1/run"
        directory.mkdir(parents=True)
        (directory / "preferences.json").write_text('{"welcome_completed":true,"last_seen_version":"0.16.3"}\n')
        path = root / "demo.txt"
        path.write_bytes(TEXT.encode())
        flags = [*OFFLINE, "editing_model=helix", "key_hints.enabled=false",
                 f"clipboard.enabled={str(enabled).lower()}"]
        options = [argument for flag in flags for argument in ("-c", flag)]
        with owner(exe, root, env, "test", endpoint, *options):
            with socket.socket(socket.AF_UNIX) as sock:
                sock.settimeout(5)
                sock.connect(str(endpoint / "test.sock"))
                with sock.makefile("rwb") as stream:
                    send(stream, dict(type="connect", columns=96, rows=19, protocol_version=5,
                                      reconnect_token=(endpoint / "test.token").read_text(),
                                      last_revision=None, focused=True))
                    answer = read(stream)
                    assert answer["type"] == "connected"
                    yield stream, answer, path
                    send(stream, {"type": "stop"})
                    assert read(stream)["type"] == "stopped"


def input_event(key, sequence, case):
    codes = {"\r": "enter", ESC: "escape", "\x12": {"character": "r"}, "<F12>": {"function": 12}}
    code = codes.get(key, {"character": key})
    event = dict(kind="key", code=code, modifiers=["control"] if key == "\x12" else [])
    msg = dict(type="input", sequence=sequence, event=event)
    if case != "legacy":
        primary = {"write-only": "write_only", "unavailable": "unavailable"}.get(case, "read_write")
        msg["clipboard"] = dict(primary=primary, system_write_only=case == "write-only")
    return msg


def respond(stream, msg, values, refused):
    kind = msg["type"]
    if kind == "clipboard_write":
        assert msg["final_chunk"]
        values["system"] = msg["text"]
        return
    if kind == "register_write":
        text = base64.b64decode(msg["base64"], validate=True).decode()
        if not refused:
            values[msg["target"]] = text
        answer = None
    else:
        assert kind in ("clipboard_read", "primary_read")
        answer = values["system" if kind == "clipboard_read" else "primary"]
    result = {"Err": "fixture refused"} if refused else {"Ok": answer}
    send(stream, dict(type="clipboard_read_result", result=result))


def trial(exe, reference, case):
    # A command starting with = simulates a copy in another app.
    initial = None if case == "empty" else "mem"
    values = {"system": initial, "primary": initial}
    trace = []
    with attached(exe, reference, not case.startswith("disabled")) as (stream, hello, path):
        rows = {row["row"]: row["text"].rstrip() for row in hello["render"]["lines"]}
        assert "NOR 1/1" in rows[17] and "a bb ccc" in rows[0]
        seq = 0
        for command in CASES[case]:
            if command.startswith("="):
                values["system"] = command[1:]
                continue
            effects = []
            for key in ([command] if command == '<F12>' else command):
                seq += 1
                send(stream, input_event(key, seq, case))
                while True:
                    msg = read(stream)
                    if msg["type"] == "render":
                        for row in msg["delta"]["lines"]:
                            rows[row["row"]] = row["text"].rstrip()
                        if msg["sequence"] == seq:
                            break
                    else:
                        effects.append((seq, msg))
                        refused = case in ("refused", "denied-search", "refused-macro") or (
                            case == "denied-history" and msg["type"] == "register_write"
                        )
                        respond(stream, msg, values, refused)
            trace.append((command, effects, [rows[i] for i in range(19)]))
        assert path.read_bytes() == TEXT.encode()
        if case == "changed":
            assert values["system"] == "outside"
        if case == "refused":
            assert "already at oldest change" in rows[18]
            assert values == {"system": initial, "primary": initial}
    return trace


def terminal(exe, reference):
    # OSC 52 stays inside the test PTY. No clipboard helper is running.
    options = ["editing_model=helix", "clipboard.enabled=true",
               "clipboard.backend=osc52", "key_hints.enabled=false"]
    with first_launch(exe, reference, options=options, content=TEXT) as (ed, folder):
        path = folder.parents[1] / "demo.txt"
        versions = []

        def snapshot(ed):
            contents = path.read_bytes()
            if not versions or versions[-1] != contents:
                versions.append(contents)
            return ed.screen.replace(str(path), "<file>").split("\n"), ed.cursor, ed.native_cursor

        keys = ["%sa|bb\r", " y", " p", "u", '"*y', '"*p', "u", '"+cZ', ESC, ":w\r",
                "u", ":w\r", " Y", " R", "u"]
        frames = capture(ed, keys, snapshot)
        writes = re.findall(rb"\x1b]52;([cp]);([a-zA-Z0-9+/=]+)\x1b\\", ed.raw)
        assert [(kind, base64.b64decode(value, validate=True)) for kind, value in writes] == [
            (b"c", b"a\nbb"), (b"p", b"a\nbb"), (b"c", b"a\nbb"), (b"c", b"a")
        ]
        assert versions == [TEXT.encode(), b"Z Z ccc\nsecond line\n", TEXT.encode()], versions
        return frames


def compare(red):
    total = effects = 0
    for case in CASES:
        expected = trial(red, True, case)
        actual = trial(BINARY, False, case)
        for old, new in zip(expected, actual, strict=True):
            assert old[:2] == new[:2], (case, old[:2], new[:2])
            for i, (a, b) in enumerate(zip(old[2], new[2], strict=True)):
                assert a == b, (case, old[0], i, a, b)
            total += 1
            effects += len(old[1])
    print(f"{total} clipboard screens and {effects} ordered effects matched across {len(CASES)} cases.")
    rust = terminal(red, True)
    k1 = terminal(BINARY, False)
    for i, (old, new) in enumerate(zip(rust, k1, strict=True)):
        assert old == new, (i, difference(old, new))
    print(f"{len(rust)} terminal frames, four OSC 52 writes and two saves matched.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    compare(parser.parse_args().red.resolve())
