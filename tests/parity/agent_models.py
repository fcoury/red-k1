"""Compare model selection in real terminals against the same two-page catalog."""

import argparse
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conversation import BINARY, messages, setup, terminal, wait


def provider(root, helper, cfg):
    setup(False)(root, helper, cfg)
    (root / "models").touch()


def trial(exe, reference, scenario):
    frames = []
    with terminal(exe, reference, setup=provider) as (root, view, send, _):
        def frame(*labels, absent=()):
            lines, caret = wait(view, *labels, absent=absent)
            # The spinner clock and elapsed time start at process-local instants.
            clean = []
            for line in lines:
                line = re.sub(r"[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏] Writing… · \d+s", "⠋ Writing… · 0s", line)
                line = re.sub(r"Worked for (?:<1|\d+)s +│", "Worked for Ns │", line)
                clean.append(line)
            frames.append((clean, caret))

        def pick_second():
            frame("Agent model", "This conversation only", "› ✓ First", "Another option",
                  absent=("Duplicate", "secret"))
            send("Down")
            frame("›   Second")
            send("Enter")
            frame("Reasoning effort", "›   medium", "Choose reasoning effort")
            send("Up")
            frame("›   low")
            send("Enter")
            frame("Agent model selected: second · low")

        if scenario == "before":
            send(":AgentModel")
            send("Enter")
            pick_second()
            assert not messages(root, "thread/start")
            assert not messages(root, "turn/start")
        send(" A")
        frame("Agent prompt")
        running = scenario == "during"
        send("await interrupt" if running else "message")
        send("Enter")
        if running:
            frame("Partial answer▌", "agent working", "Writing…")
        else:
            frame("Fixture answer 1.", "Worked for", "Ask a follow-up",
                  absent=("agent working", "Writing…", "Working…"))
        thread, = messages(root, "thread/start")
        if scenario == "before":
            assert thread["model"] == "second" and thread["config"]["model_reasoning_effort"] == "low"
        else:
            send("M-m")
            pick_second()
        if running:
            frame("first → second", "Partial answer▌", "agent working")
            assert not messages(root, "turn/interrupt")
            send("C-c")
            frame("Stopped at your request.", "Agent stopped", "Agent · second · low",
                  absent=("agent working", "Writing…", "late after stop"))
        else:
            send("M-m")
            frame("› ✓ Second", "This conversation only")
            if scenario == "before":
                send("Down")
                frame("›   Rejected")
                send("Enter")
                frame("Could not change Codex model: model unavailable", "Agent · second · low")
            else:
                send("Up")
                frame("›   First")
                send("Enter")
                frame("Agent model selected: first", "Agent · first ")
                send("follow up")
                send("Enter")
                frame("Fixture answer 2.", "Ask a follow-up",
                      absent=("agent working", "Pondering…", "Writing…", "Working…"))

        calls = messages(root, "thread/settings/update")
        assert all(call["threadId"] == "local-session" for call in calls)
        assert all("model" not in m for m in messages(root, "turn/start"))
        pages = messages(root, "model/list")
        assert any(page["cursor"] == "page-2" for page in pages)
        assert all(page["limit"] == 100 and not page["includeHidden"] for page in pages)
    return frames, calls


def compare(red):
    matched = total = 0
    for scenario in ("before", "after", "during"):
        expected, updates = trial(red, True, scenario)
        actual, calls = trial(BINARY, False, scenario)
        assert updates == calls, (scenario, updates, calls)
        print(f"{scenario} first turn, {len(updates)} matching settings changes", flush=True)
        for n, (old, new) in enumerate(zip(expected, actual, strict=True)):
            total += 1
            if old == new:
                matched += 1
                continue
            print(f"{scenario} step {n} caret {old[1]} / {new[1]}")
            for i, (left, right) in enumerate(zip(old[0], new[0], strict=True)):
                if left != right:
                    print(f"row {i} Red {left!r}\n       K1 {right!r}")
    print(f"{matched}/{total} Agent model screens matched.")
    if matched != total:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    compare(parser.parse_args().red.resolve())
