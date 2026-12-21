"""Compare real Agent sessions against a local, disposable app-server fixture."""

import argparse
import json
from pathlib import Path
import re
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_prompt import BINARY, TESTS, terminal

FIRST = "review the first line"
NEXT = "more details"
SPINNER = re.compile(r"[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏] Starting agent… · \d+s")


def setup(native):
    def prepare(root, helper, cfg):
        shutil.copyfile(TESTS / "conversation_fixture.py", helper)
        helper.chmod(0o700)
        with (cfg / "config.toml").open("a") as file:
            file.write(f"native_codex={str(native).lower()}\n")
    return prepare


def messages(root, method):
    log = root / "conversation.events"
    if not log.exists():
        return []
    # The fixture appends one line per record. It may still be writing.
    return [
        message["params"] for line in log.read_bytes().split(b"\n")[:-1]
        if line and (message := json.loads(line)).get("method") == method
    ]


def wait(view, *labels, absent=(), timeout=12):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        lines, caret = view()
        text = "\n".join(lines)
        if all(s in text for s in labels) and not any(s in text for s in absent):
            return lines, caret
        time.sleep(0.04)
    raise AssertionError((labels, text))


def run(exe, reference, native, decline=False):
    frames = []
    with terminal(exe, reference, setup=setup(native)) as (root, view, send, _):
        send(" A")
        frames.append(wait(view, "Agent prompt", "What should the agent do?"))
        send(FIRST)
        frames.append(wait(view, FIRST))
        assert not messages(root, "turn/start")
        send("Enter")
        if native:
            lines, caret = wait(view, "Trust this workspace?", "Starting agent…", FIRST, "n · Cancel", "Trust workspace")
            matched = SPINNER.search("\n".join(lines))
            assert matched, lines
            frames.append(([line.replace(matched[0], "⠋ Starting agent… · 0s") for line in lines], caret))
            assert not messages(root, "thread/start")
            assert not messages(root, "turn/start")
            prefs = root / ("config/red" if reference else "config/red-k1") / "preferences.json"
            # Multi-choice confirmations ignore typeahead for 350 ms.
            time.sleep(0.42)
            if decline:
                send("Enter")
                frames.append(wait(view, "Retry Codex", "No prompt", FIRST, "Retry the saved prompt"))
                assert not messages(root, "turn/start")
                assert str(root) not in json.loads(prefs.read_text()).get("native_codex_workspaces", [])
                return frames, []
            send("Right")
            send("Enter")

        frames.append(wait(view, "Fixture answer 1.", "Worked for", "Ask a follow-up",
                           absent=("Starting agent…", "Working…", "Thinking…", "Writing…")))
        if native:
            assert str(root) in json.loads(prefs.read_text())["native_codex_workspaces"]
        send(NEXT)
        frames.append(wait(view, NEXT, "Fixture answer 1."))
        send("Enter")
        frames.append(wait(view, "Fixture answer 2.", "Worked for", "Ask a follow-up",
                           absent=("Working…", "Thinking…", "Writing…", "Pondering…")))
        if not native:
            for key, label in [
                ("F1", "Agent · INSERT"), ("F1", "Esc normal"),
                ("hello", "› hello"), ("Escape", "NORMAL · Enter send"),
                ("F1", "Agent · NORMAL"), ("F1", "NORMAL · Enter send"),
                ("Escape", "Tab edit · m actions"), ("F1", "Agent · SCROLLBACK NORMAL"),
                ("F1", "Tab edit · m actions"), ("j", "Tab edit · m actions"),
                ("k", "review the first line"), ("j", "review the first line"),
                ("Tab", "NORMAL · Enter send"),
                ("C-w", "Ctrl-w"), ("l", "NAV · a edit"),
                (" A", "Enter send · Esc normal"), ("Tab", "Tab edit · m actions"),
                ("G", "Fixture answer 2."), ("g", "review the first line"), ("q", "1 first"),
            ]:
                send(key)
                # Cursor-only changes can leave every label unchanged.
                if key in {"j", "k", "g", "G"}:
                    time.sleep(0.12)
                missing = ("Agent · Codex",) if key == "q" else ()
                frames.append(wait(view, label, absent=missing))
        calls = messages(root, "turn/start")
        assert len(messages(root, "thread/start")) == 1
        assert len(calls) == 2
        assert [call["input"][0]["text"] for call in calls] == [FIRST, NEXT]
        for call in calls:
            assert call["threadId"] == "local-session"
            assert "first\nsecond\nthird\n" in call["input"][1]["text"]
            if not native:
                assert call["approvalPolicy"] == "never"
                assert call["sandboxPolicy"] == {"type": "readOnly"}
                assert call["environments"] == []
        normalized = json.loads(json.dumps(calls).replace(str(root), "$PROJECT"))
    return frames, normalized


def context(exe, reference, selected):
    frames = []
    with terminal(exe, reference, setup=setup(False)) as (root, view, send, _):
        if selected:
            send("vll")
            frames.append(wait(view, "VISUAL", "1:3"))
        else:
            send("i東京")
            send("Escape")
            frames.append(wait(view, "NORMAL", "東京first", "[+]"))
        send(" A")
        frames.append(wait(view, "Agent prompt"))
        for n, prompt in enumerate(("inspect context", "repeat"), start=1):
            send(prompt)
            frames.append(wait(view, prompt))
            send("Enter")
            frames.append(wait(view, f"Fixture answer {n}.", "Ask a follow-up", "Worked for",
                               absent=("Writing…", "Thinking…", "Pondering…", "Working…")))
        send("C-w")
        frames.append(wait(view, "Ctrl-w"))
        send("l")
        frames.append(wait(view, "NAV · a edit"))
        if selected:
            send("y")
            frames.append(wait(view, " NORMAL ", "1:1"))
            send("p")
            frames.append(wait(view, "ffirirst", "[+]"))
        send("u")
        frames.append(wait(view, "1 first", absent=("[+]",)))
        calls = messages(root, "turn/start")
        assert [m["input"][0]["text"] for m in calls] == ["inspect context", "repeat"]
        for m in calls:
            body = m["input"][1]["text"]
            if selected:
                assert "selection lines 1-1\n\n--- editor context ---\nfir\n" in body
                assert "second" not in body
            else:
                assert " (unsaved)" in body and "東京first" in body
        return frames, json.loads(json.dumps(calls).replace(str(root), "$PROJECT"))


def compare(red):
    passed = total = 0
    for name, trial, arguments in [
        ("editor only", run, [False]), ("native", run, [True]), ("decline", run, [True, True]),
        ("visual selection", context, [True]), ("unsaved text", context, [False]),
    ]:
        expected, reference = trial(red, True, *arguments)
        actual, calls = trial(BINARY, False, *arguments)
        assert calls == reference, (calls, reference)
        for i, (left, right) in enumerate(zip(expected, actual, strict=True)):
            total += 1
            if left == right:
                passed += 1
                continue
            print(f"{name} step {i} caret {left[1]} / {right[1]}")
            for y, (a, b) in enumerate(zip(left[0], right[0], strict=True)):
                if a != b:
                    print(f"row {y}: {a!r}\n     K1 {b!r}")
        print(f"{name}, {len(calls)} submissions matched", flush=True)
    print(f"{passed}/{total} Agent conversation screens matched.")
    if passed != total:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    compare(parser.parse_args().red.resolve())
