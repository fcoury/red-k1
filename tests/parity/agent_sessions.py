"""Compare the session browser and history transfer in disposable editors."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conversation import BINARY, messages, setup, terminal, wait


def trial(exe, reference, scenario):
    frames = []
    with terminal(exe, reference, setup=setup(False), workspace="fixture-project") as (root, view, send, _):
        def frame(*labels, absent=()):
            lines, caret = wait(view, *labels, absent=("Searching ", "Loading sessions", *absent))
            assert all("OMIT THIS" not in line and "Temporary chat" not in line for line in lines)
            frames.append((lines, caret))

        def answer(number):
            frame(f"Fixture answer {number}.", "Worked for", "Ask a follow-up",
                  absent=("Writing…", "Thinking…", "agent working", "Working…", "Pondering…"))

        previous = scenario in ("cancel", "switch")
        if previous:
            send(" A")
            frame("Agent prompt")
            send("initial")
            send("Enter")
            answer(1)
            send("unsent")
            frame("› unsent")
            send("M-s")
        else:
            send(":AgentSessions")
            send("Enter")
        excluded = ("Terminal tasks", "Project elsewhere") + (("Former draft",) if previous else ())
        frame("Previous sessions", "▌ Cafe notes", "Earlier prompt", absent=excluded)
        if scenario in ("cli", "pointer"):
            send("Tab" if scenario == "cli" else "\x1b[<0;14;4M\x1b[<0;14;4m")
            frame("Terminal tasks", absent=("Project elsewhere",))
            if scenario == "cli":
                send("Down")
                frame("▌ Terminal tasks")
            target = "cli-chat"
        else:
            send("Down")
            frame("▌ Plan a trail")
            target = "trail"

        if scenario == "resize":
            send("M-p")
            frame("LAST EXCHANGE", "Question about trail")
            for size in [(130, 40), (78, 27), (68, 23), (56, 20), (95, 27)]:
                send(size)
                # tmux first reflows its old rows, then each editor repaints
                # at the new size. The query is visible in both frames.
                time.sleep(0.25)
                frame("⌕ Search previous", "Question about trail", " NORMAL ")
                assert len(frames[-1][0]) == size[1]
            send("Escape")
            frame("NAV · a edit", "1 first", absent=("Previous sessions",))
            assert not messages(root, "thread/start")
        elif scenario == "scroll":
            send("Down")
            frame("▌ Earlier prompt")
            send("Down")
            frame("▌ Former draft")
            send("M-p")
            frame("LAST EXCHANGE", "Question about local-session")
            send("Up")
            frame("▌ Earlier prompt", "Question about third")
            send("M-p")
            frame("Former draft", absent=("LAST EXCHANGE",))
            send("zzz")
            frame("No matching sessions")
            send("C-u")
            frame("▌ Cafe notes", "Earlier prompt")
            send("Escape")
            frame("NAV · a edit", "1 first", absent=("Previous sessions",))
            assert not messages(root, "thread/start")
        elif scenario in ("cancel", "search"):
            send("M-p")
            frame("LAST EXCHANGE", "Question about trail", "Earlier answer for trail.")
            if scenario == "search":
                send("Tab")
                frame("Terminal tasks", "Question about cafe", absent=("Project elsewhere",))
                send("M-s")
                frame("Project elsewhere", "Question about cafe")
                send("orchard")
                frame("⌕ orchard", "▌ Plan a trail", "· visi", "Question about trail",
                      absent=("Cafe notes",))
                assert messages(root, "thread/search")[-1]["searchTerm"] == "orchard"
            send("Escape")
            if previous:
                frame("› unsent", "Fixture answer 1.", absent=("Previous sessions",))
                send("M-s")
                frame("▌ Plan a trail", "Question about trail")
                send("Escape")
                frame("› unsent", "Fixture answer 1.", absent=("Previous sessions",))
            else:
                frame("NAV · a edit", "1 first", absent=("Previous sessions",))
            assert not messages(root, "thread/inject_items")
            assert len(messages(root, "thread/start")) == int(previous)
            assert len(messages(root, "turn/start")) == int(previous)
        else:
            send("Enter" if scenario != "pointer" else "\x1b[<0;6;11M\x1b[<0;6;11m")
            frame("Agent session restored", f"Question about {target}", f"Earlier answer for {target}.")
            assert len(messages(root, "turn/start")) == int(previous)
            send(" A")
            if previous:
                frame("› unsent", "Enter send · Esc normal")
                send(" further")
            else:
                frame("Ask a follow-up", "Enter send · Esc normal")
                send("continue")
            send("Enter")
            answer(1 + int(previous))
            transfer, = messages(root, "thread/inject_items")
            assert [m["role"] for m in transfer["items"]] == ["user", "assistant"]
            sent = messages(root, "turn/start")[-1]
            assert sent["threadId"] == transfer["threadId"] != target
            assert sent["input"][0]["text"] == ("unsent further" if previous else "continue")

        methods = ("thread/list", "thread/search", "thread/turns/list", "thread/inject_items", "turn/start")
        calls = {name: messages(root, name) for name in methods}
        normalized = json.loads(json.dumps(calls).replace(str(root), "$PROJECT"))
    return frames, normalized


def compare(red):
    total = matches = 0
    for scenario in ("search", "cancel", "switch", "cli", "pointer", "scroll", "resize"):
        expected, requests = trial(red, True, scenario)
        actual, calls = trial(BINARY, False, scenario)
        for name in calls:
            assert requests[name] == calls[name], (scenario, name, requests[name], calls[name])
        print(f"{scenario} matched {sum(map(len, calls.values()))} provider requests", flush=True)
        for i, (left, right) in enumerate(zip(expected, actual, strict=True)):
            total += 1
            if left == right:
                matches += 1
                continue
            print(f"{scenario} step {i} caret {left[1]} / {right[1]}")
            for y, (a, b) in enumerate(zip(left[0], right[0], strict=True)):
                if a != b:
                    print(f"row {y} Red {a!r}\n       K1 {b!r}")
    print(f"{matches}/{total} session browser screens matched.")
    if total != matches:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    compare(parser.parse_args().red.resolve())
