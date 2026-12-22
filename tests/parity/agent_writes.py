"""Compare write replies, user choices, live editor state, undo and saved files."""

import argparse
import json
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_tools import BINARY, messages, prepare, replies, terminal, wait
from agent_writes_test import (
    NOTES, ORIGINAL, WITH_USER, empty_and_unicode, existing, invalid, malformed,
    guarded_text, new_file, overwrite, ranges, same_page, separate_hunks, unsaved, wrong_page,
)


WRITES = {
    "new": new_file, "existing": existing, "invalid": invalid, "ranges": ranges,
    "overwrite": overwrite, "unicode": empty_and_unicode, "hunks": separate_hunks,
    "malformed": malformed, "wrong-page": wrong_page, "same-page": same_page, "checked": guarded_text,
}
DECISIONS = {
    "keep": ["u"], "save": ["Right", "Enter"], "decline": ["Escape"],
    "twice": ["Enter"], "no": ["n"],
    "inspect": [(70, 19), "Tab", (105, 36), "Tab", "Left", "Right", "n"],
    "changed": ["Tab", "Enter"],
}
SPINNER = re.compile(r"[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏] Thinking… · \d+s")


def normalize_time(row):
    # Wall time includes our deliberate approval delay. Keep the total
    # width and divider position intact even across the one-second boundary.
    row = SPINNER.sub("⠋ Thinking… · 0s", row)
    return re.sub(r"^ Worked for (?:<1|\d+)s +(?=│)", lambda m: " Worked for Ns".ljust(len(m[0])), row)


def files(root):
    paths = [NOTES, "demo.txt", "a/b/new.txt", "empty.txt", "blank.txt", "placeholder.txt",
             "checked.txt", "excerpt.txt", "quoted.txt", "emoji.txt", "made.txt", "file-2", "n.txt", "new.txt", "red.toml", "hidden.txt",
             ".git/config", "notes.pem", "dir/leaf"]
    assert not any((root / name).exists() for name in ("control", "retired", "other"))
    assert not list(root.rglob(".red-lsp-*.tmp"))
    return {
        name: (file.read_bytes(), file.stat().st_mode & 0o777)
        for name in paths if (file := root / name).exists()
    }


def check_files(root, case):
    snapshot = files(root)
    expected = {
        "save": WITH_USER.encode(),
        "changed": b"another writer\n",
        "existing": b"hello\nb\nlast",
        "same-page": b"intro hello\r\nmiddle\r\nend",
        "checked": "Hello\r\nsecond 東京\r\nTail".encode(),
        "ranges": "hola\r\nsecond 雪\r\ntail".encode(),
        "hunks": "hpreAllo\r\nsecond 東京\r\nBail".encode(),
    }.get(case, ORIGINAL)
    assert snapshot[NOTES][0] == expected, snapshot
    assert snapshot["demo.txt"][0] == b"first\nsecond\nthird\n"
    if case == "new":
        assert snapshot["a/b/new.txt"] == ("first\n雪\n".encode(), 0o600)
    if case == "unicode":
        assert snapshot["blank.txt"] == (b"", 0o600)
        assert snapshot["placeholder.txt"] == (b"\n", 0o600)
        assert snapshot["made.txt"][0] == b"hello\n"
        assert snapshot["emoji.txt"][0] == "X😀Z\nend".encode()
    if case == "checked":
        assert snapshot["checked.txt"][0] == "new\n雪\rright\u2028ok\n".encode()
        assert snapshot["excerpt.txt"][0] == ("雪" * 399 + "👩λz\n").encode()
        assert snapshot["quoted.txt"][0] == "a\t\u001b'\"\\\r\n".encode()
    if case == "invalid":
        assert not {"n.txt", "new.txt", "dir/leaf", ".git/config", "red.toml"} & set(snapshot)
    return snapshot


def trial(exe, reference, case):
    with terminal(exe, reference, setup=prepare) as (root, view, send, _):
        deciding = case in DECISIONS
        calls = unsaved(case in ("twice", "no")) if deciding else WRITES[case]()
        if deciding:
            send(f":edit {NOTES}")
            send("Enter")
            wait(view, "hello", "second 東京")
        if deciding or case == "overwrite":
            send("iuser ")
            send("Escape")
            wait(view, "NORMAL", "user hello" if deciding else "user first")
        (root / "tool-calls.json").write_text(json.dumps(calls))
        send(" A")
        wait(view, "Agent prompt")
        send("local tools")
        send("Enter")
        frames = []
        if deciding:
            question = wait(view, "Unsaved changes in", "Apply, keep unsaved")
            # The approval and the Agent's busy label arrive independently.
            # Compare the complete question after startup has settled.
            if any("Starting agent…" in line for line in question[0]):
                print(case, "saw the question during provider startup", exe)
                question = wait(view, "Unsaved changes in", "Apply, keep unsaved", absent=("Starting agent…",))
            frames.append(question)
            assert len(replies(root)) == 1
            assert (root / NOTES).read_bytes() == ORIGINAL
            if case == "changed":
                (root / NOTES).write_bytes(b"another writer\n")
                # Exercise watcher-first delivery independently of the late-save race.
                wait(view, "[CONFLICT] [+]", "needs attention")
            # Red deliberately ignores acceptance keys for 350 ms.
            time.sleep(0.4)
            for key in DECISIONS[case][:-1]:
                send(key)
                time.sleep(0.12)
                frames.append(view())
            send(DECISIONS[case][-1])
        frames.append(wait(view, "Fixture answer 1.", "Worked for", "Ask a follow-up",
                           absent=("agent working", "Thinking…", "Working…")))
        data = replies(root)
        assert len(data) == len(calls)
        snapshot = check_files(root, case)
        if deciding or case in ("wrong-page", "same-page"):
            for key in ("Tab", "q", "u", "C-r"):
                send(key)
                time.sleep(0.14)
                frames.append(view())
            assert check_files(root, case) == snapshot
        thread, = messages(root, "thread/start")
        exposed = {spec["name"]: spec for spec in thread["dynamicTools"]}
        schemas = {name: exposed[name] for name in ("write_file", "apply_edits")}
        data = json.loads(json.dumps(data, ensure_ascii=False).replace(str(root), "$PROJECT"))
        screens = [([normalize_time(row) for row in rows], caret)
                   for rows, caret in frames]
        return data, screens, snapshot, schemas


def compare(red, cases):
    count = matching = replies_count = files_count = 0
    for case in cases:
        expected, left, original, contract = trial(red, True, case)
        actual, right, final, available = trial(BINARY, False, case)
        assert contract == available and original == final, case
        files_count += 1
        for index, (a, b) in enumerate(zip(expected, actual, strict=True)):
            assert a == b, (case, index, a, b)
            replies_count += 1
        for index, (a, b) in enumerate(zip(left, right, strict=True)):
            count += 1
            if a == b:
                matching += 1
                continue
            print(f"{case} frame {index}, cursor {a[1]} vs {b[1]}")
            for y, (old, new) in enumerate(zip(a[0], b[0], strict=True)):
                if old != new:
                    print(f"row {y} Red {old!r}\n       K1 {new!r}")
        print(f"{case} compared {len(actual)} replies and {len(right)} screens", flush=True)
    print(f"{matching}/{count} screens matched, {replies_count} replies and {files_count} file checks matched.")
    if not count or count != matching:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    options = parser.parse_args()
    compare(options.red.resolve(), options.cases or [*WRITES, *DECISIONS])
