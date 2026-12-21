"""Check the Agent transcript through a local editor and a protocol fixture."""

import json
import time

from agent_native_test import item
from agent_tools_test import AgentFixture


def commands(multiple=False):
    events = []
    names = ["fixture --check", "fixture --verify"] if multiple else ["fixture --check"]
    for i, text in enumerate(names):
        cmd = dict(id=f"command-{i}", type="commandExecution", command=text)
        events.extend([
            item(**cmd),
            {"method": "item/commandExecution/outputDelta",
             "params": {"itemId": cmd["id"], "delta": ["one\n", "second\n"][i]}},
            item(True, **cmd, status="completed", exitCode=i),
        ])
    return events


class ActivityTest(AgentFixture):
    native = True

    def begin(self, events):
        (self.root / "server-events.json").write_text(json.dumps(events))
        ed = self.editor
        ed.send(" A", frame=False)
        # First use starts the Lua worker and then opens the composer.
        # Give both phases time to run under emulation. Fail immediately
        # if the worker stops, before sending any prompt or approval.
        ed.wait(lambda: "Agent prompt" in ed.screen or "Stopped agent" in ed.screen, timeout=10)
        self.assertIn("Agent prompt", ed.screen)
        ed.send("review activity\r", frame=False)
        ed.sees("Trust this workspace?")
        time.sleep(0.42)
        ed.send("\t\r", frame=False)
        ed.sees("Fixture answer 1.")
        ed.sees("Worked for")
        return ed

    def click(self, label):
        ed = self.editor
        ed.sees(label)
        row = next(i for i, line in enumerate(ed.screen.splitlines()) if label in line)
        pos = f"9;{row + 1}"
        ed.send(f"\x1b[<0;{pos}M\x1b[<0;{pos}m", frame=False)

    def test_return_expands_action_and_keeps_the_draft(self):
        ed = self.begin(commands())
        ed.send("preserve draft")
        ed.send("\tj\r", frame=False)
        ed.sees("View all details")
        ed.send("\r", frame=False)
        ed.wait(lambda: "View all details" not in ed.screen)
        ed.send("\t!")
        ed.sees("preserve draft!")
        self.assertNotIn("[+]", ed.screen)
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_inspector_owns_clicks_and_keys_until_closed(self):
        ed = self.begin(commands(True))
        self.click("Activity ·")
        self.click("View all details")
        ed.sees("Agent activity")
        ed.sees("Exit 0 · one")
        self.click("fixture --verify")
        ed.sees("Exit 1 · second")
        ed.send("k", frame=False)
        ed.sees("Exit 0 · one")
        ed.send("q", frame=False)
        ed.sees("View all details")
        ed.send("afollow up")
        ed.sees("› follow up")
        self.assertNotIn("[+]", ed.screen)
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_other_threads_and_old_turns_cannot_create_activity(self):
        events = commands()
        for event, change in zip(events, [{"turnId": "retired"}, {"threadId": "other"}, {"turnId": "retired"}]):
            event["params"].update(change)
        ed = self.begin(events)
        self.assertNotIn("fixture --check", ed.screen)
        self.assertNotIn("Activity ·", ed.screen)
