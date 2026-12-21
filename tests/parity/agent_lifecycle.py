"""Check what Clear, Close and New preserve during an Agent conversation."""

import argparse
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conversation import BINARY, messages, setup, terminal, wait


def trial(exe, reference, scenario):
    frames = []
    with terminal(exe, reference, setup=setup(False)) as (root, view, send, _):
        def frame(*labels, absent=()):
            lines, caret = wait(view, *labels, absent=absent)
            frames.append(([
                re.sub(r"[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏] Writing…( · \d+ queued)? · \d+s", r"⠋ Writing…\1 · 0s", line)
                for line in lines
            ], caret))

        def answered(n):
            frame(f"Fixture answer {n}.", "Worked for", "Ask a follow-up", absent=(
                "agent working", "Writing…", "Thinking…", "Working…", "Pondering…", "Mulling it over…",
            ))

        def open_new():
            frame("Agent session started", "Ask about this workspace", "Enter send",
                  absent=("agent working", "still queued", "Fixture answer", "Partial answer"))

        def click(x, y, label):
            position = f"{x + 1};{y + 1}"
            send(f"\x1b[<0;{position}M\x1b[<0;{position}m")
            # A pointer movement can change the cursor without changing any text.
            time.sleep(0.10)
            frame(label)

        if scenario == "mouse":
            send(" A")
            frame("Agent prompt")
            send("question")
            send("Enter")
            answered(1)
            send("東京 é alpha")
            frame("東京 é alpha")
            click(8, 19, "東京 é alpha")
            send("X")
            frame("東京 Xé")
            send("C-j")
            send("ら second")
            frame("ら secondé")
            click(6, 20, "ら secondé")
            send("Z")
            frame("ら Zsecondé")
            click(10, 19, "東京 X")
            send("Y")
            frame("東京 XY")
            send("Enter")
            answered(2)
            expected = [("local-session", "question"), ("local-session", "東京 XY\nら Zsecondé alpha")]
        elif scenario == "focus":
            send(" A")
            frame("Agent prompt")
            send("inspect")
            send("Enter")
            answered(1)
            send("alpha beta")
            frame("› alpha beta")
            click(9, 19, "alpha beta")
            send("X")
            frame("alpha Xbeta")
            click(31, 0, "Detach")
            click(1, 9, "Tab edit")
            send("j")
            time.sleep(0.10)
            frame("Tab edit")
            click(4, 19, "› alpha Xbeta")
            send("Y")
            frame("aYlpha Xbeta")
            click(71, 1, "NAV · a edit")
            click(8, 19, "› aYlpha Xbeta")
            send("Z")
            frame("aYlphZa Xbeta")
            send("M-f")
            frame("Follow")
            click(41, 0, "1 first")
            assert "Agent ·" not in "\n".join(frames[-1][0])
            expected = [("local-session", "inspect")]
        elif scenario == "start":
            send(":AgentStart")
            send("Enter")
            open_new()
            assert not messages(root, "turn/start")
            send("one")
            send("Enter")
            answered(1)
            send("draft")
            frame("› draft")
            send("C-w")
            frame("Ctrl-w")
            send("l")
            frame("NAV · a edit")
            send(":AgentClose")
            send("Enter")
            frame("1 first", absent=("Agent ·",))
            send(":AgentOpen")
            send("Enter")
            frame("› draft", "Fixture answer 1.")
            send("M-c")
            frame("Conversation view cle", "› draft", absent=("Fixture answer",))
            expected = [("local-session", "one")]
        else:
            send(" A")
            frame("Agent prompt")
            if scenario == "clear":
                send("first prompt")
                send("Enter")
                answered(1)
                send("a draft")
                frame("› a draft")
                send("M-w")
                frame("1 first", absent=("Agent ·",))
                send(" A")
                frame("› a draft", "Fixture answer 1.")
                send("Enter")
                answered(2)
                send("M-c")
                frame("Conversation view cle", absent=("Fixture answer", "first prompt", "a draft"))
                send("third")
                frame("› third", "Conversation view cle")
                send("Enter")
                answered(3)
                expected = [("local-session", text) for text in ("first prompt", "a draft", "third")]
            else:
                send("await interrupt")
                send("Enter")
                frame("Partial answer▌", "agent working", "Writing…")
                send("still queued")
                send("Enter")
                frame("You · queued", "1 queued", "follow-up queued")
                send("M-c")
                frame("Conversation view cle", "still queued", "You · queued", absent=("Partial answer",))
                assert not messages(root, "turn/interrupt")
                expected = [("local-session", "await interrupt")]
            assert len(messages(root, "thread/start")) == 1
            send("M-n")
            open_new()
            send("fresh")
            send("Enter")
            answered(len(expected) + 1)
            expected.append(("local-2", "fresh"))
            send("M-w")
            frame("1 first", absent=("Agent ·",))

        requests = messages(root, "turn/start")
        actual = [(q["threadId"], q["input"][0]["text"]) for q in requests]
        assert actual == expected, (scenario, actual)
        interrupts = messages(root, "turn/interrupt")
        wanted = [{"threadId": "local-session", "turnId": "turn-1"}] if scenario == "running" else []
        assert interrupts == wanted
        assert len(messages(root, "thread/start")) == (2 if scenario in {"clear", "running"} else 1)
        assert len(messages(root, "initialize")) == 1
    return frames


def compare(red):
    matched = total = 0
    for scenario in ("start", "clear", "running", "mouse", "focus"):
        expected = trial(red, True, scenario)
        actual = trial(BINARY, False, scenario)
        for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
            total += 1
            if a == b:
                matched += 1
                continue
            print(f"{scenario} step {i} cursor {a[1]} / {b[1]}")
            for y, (left, right) in enumerate(zip(a[0], b[0], strict=True)):
                if left != right:
                    print(f"row {y} Red {left!r}\n       K1 {right!r}")
    print(f"{matched}/{total} conversation lifecycle screens matched.")
    if total != matched:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    compare(parser.parse_args().red.resolve())
