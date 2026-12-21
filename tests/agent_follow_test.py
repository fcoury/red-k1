"""Follow an Agent write in a private workspace without changing prompt context."""

import json

from agent_tools_test import AgentFixture, request, replies
from agent_writes_test import write


STORY = "dir/story.txt"
README = "README.txt"
OLD = "".join(f"row {n:02d}\n" for n in range(1, 43))
NEW = OLD.replace("row 03", "changed 03").replace("row 20", "changed 20").replace("row 33\nrow 34\n", "")


def script(root, case):
    (root / STORY).write_text(OLD)
    calls = [request("get_editor_state")]
    if case == "unsaved":
        calls += [
            request("read_file", path="demo.txt"),
            {**write("demo.txt", "user first\nchanged second\nthird\n"), "from_read": 1},
        ]
    elif case != "create":
        calls += [request("read_file", path=STORY), write(STORY, NEW)]
    if case in ("primary", "create"):
        calls.append(write(README, "summary\nbody\n"))
    calls.append(request("get_editor_state"))
    (root / "tool-calls.json").write_text(json.dumps(calls))


def check_focus(root, case):
    results = replies(root)
    before, *edits, after = [item["result"]["contentItems"][0]["text"] for item in results]
    if case == "unsaved":
        assert before["dirty"] and after["dirty"] and before["file"] == after["file"] == "demo.txt"
        assert edits[-1]["applied"] and not edits[-1]["saved"]
        assert (root / "demo.txt").read_bytes() == b"first\nsecond\nthird\n"
        return results
    assert before == after
    assert after["file"] == "demo.txt" and after["cursor"] == {"line": 1, "character": 2}
    assert (root / "demo.txt").read_text() == "first\nsecond\nthird\n"
    assert (root / STORY).read_text() == (OLD if case == "create" else NEW)
    expected = 2 if case == "primary" else 1
    assert len([reply for reply in edits if reply.get("saved")]) == expected
    if case in ("primary", "create"):
        assert (root / README).read_text() == "summary\nbody\n"
    return results


class FollowTest(AgentFixture):
    def configure(self):
        path = self.root / "config/red-k1"
        path.mkdir(parents=True, exist_ok=True)
        (path / "config.toml").write_text("[agent]\nfollow_tool_calls=true\nreduced_motion=true\n")

    def run_write(self, case="jump"):
        script(self.root, case)
        ed = self.editor
        ed.send("jll A", frame=False)
        ed.sees("Agent prompt")
        ed.send("use the fixture\r", frame=False)
        ed.sees("Fixture answer 1.")
        ed.sees("Worked for")
        check_focus(self.root, case)
        return ed

    def test_follow_up_uses_the_original_document_and_protects_the_draft(self):
        ed = self.run_write()
        ed.sees("◆ 3+ changed 03")
        ed.send("\x1bj")
        ed.sees("◆20+ changed 20")
        ed.send("\x1bq")
        ed.sees("About dir/story.txt at line 20:")
        ed.send("\x1bj")
        ed.sees("◆33− row 35")
        ed.send("\x1bq", frame=False)
        (self.root / "tool-calls.json").unlink()
        ed.send("details\r", frame=False)
        ed.sees("Fixture answer 2.")
        packets = (self.root / "conversation.events").read_text().splitlines()
        calls = [record["params"]["input"] for line in packets
                 if (record := json.loads(line)).get("method") == "turn/start"]
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1][0]["text"], "About dir/story.txt at line 20: details")
        self.assertEqual(calls[1][1], calls[0][1])
        self.assertIn("Active file: demo.txt", calls[1][1]["text"])
        self.assertIn("Cursor: line 2, column 3", calls[1][1]["text"])
        self.assertNotIn("changed 20", calls[1][1]["text"])

    def test_temporary_supporting_file_gives_way_to_source(self):
        ed = self.run_write("primary")
        ed.sees("◆ dir/story.txt · Saved +2 −4")
        self.assertIn(b"README.txt", ed.raw)
        ed.send("\x1bf")
        ed.sees("1 first")
        self.assertIn("2:3", ed.screen)
        ed.send("\x1bf")
        ed.sees("◆ 3+ changed 03")

    def test_click_opens_the_preview_target_and_preserves_file_undo(self):
        ed = self.run_write()
        ed.sees("◆ 3+ changed 03")
        ed.send("\x1b[<65;63;11M")
        ed.sees("◆ 6  row 06")
        ed.send("\x1b[<0;59;14M\x1b[<0;59;14m", frame=False)
        ed.sees("13:1")
        self.assertNotIn("Alt-q ask", ed.screen)
        ed.send("u")
        ed.sees("row 03")
        self.assertIn("[+]", ed.screen)
        self.assertEqual((self.root / STORY).read_text(), NEW)
        ed.send("\x12")
        ed.sees("changed 03")
        self.assertNotIn("[+]", ed.screen)
