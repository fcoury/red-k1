"""Assert context disclosure, review, save, cancellation and stale-edit checks."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from terminal_test import Editor

HERE = Path(__file__).resolve().parent


class AssistTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-k1-assist-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / "file.txt"
        self.file.write_text("first\nsecond\n")
        self.provider = self.root / "provider"
        shutil.copyfile(HERE / "agent_fixture.py", self.provider)
        self.provider.chmod(0o755)
        self.log = self.root / "provider.events"

    def start(self, backend="codex", path="file.txt"):
        option = "command" if backend == "codex" else "claude_command"
        e = Editor(
            self.root,
            [
                "-c",
                f"agent.{option}={json.dumps(str(self.provider))}",
                "-c",
                f"agent.backend={backend}",
                path,
            ],
        )
        self.addCleanup(e.close)
        e.sees("NORMAL")
        return e

    def test_context_apply_and_undo(self):
        e = self.start()
        e.send("jvll i")
        e.sees("CONTEXT TO SEND")
        e.sees("3 bytes")
        e.send("rewrite")
        self.assertFalse(self.log.exists())
        e.send("\x13")
        e.sees("PROPOSED")
        sent = [json.loads(line) for line in self.log.read_text().splitlines()]
        turn = next(x for x in sent if x.get("method") == "turn/start")
        self.assertEqual(
            json.loads(turn["params"]["input"][0]["text"])["source"], "sec"
        )
        e.send("a")
        e.sees("Editedond")
        self.assertEqual(self.file.read_text(), "first\nsecond\n")
        e.send("u")
        e.sees("second")
        e.quit(":q\r")

    def test_decline_and_save(self):
        e = self.start("claude")
        e.send(" ireplace\x13")
        e.sees("PROPOSED")
        e.send("d")
        e.sees("declined")
        e.send(" ireplace\x13")
        e.sees("Claude fixture")
        e.send("s")
        e.sees("written")
        self.assertEqual(self.file.read_text(), "Edited\nsecond\n")
        e.quit(":q\r")

    def test_background_edit_invalidates_proposal(self):
        e = self.start()
        e.send(" islow\x13")
        e.sees("Waiting")
        e.send("\x1b")
        e.send("iX")
        e.send("\x1b")
        e.sees("Agent result ready")
        e.send(":AgentResult\ra")
        e.sees("Target changed")
        e.send("d")
        e.quit(":wq\r")
        self.assertEqual(self.file.read_text(), "Xfirst\nsecond\n")

    def test_stop_and_read_only_chat(self):
        e = self.start()
        e.send(" islow\x13")
        e.sees("Waiting")
        e.send("\x03")
        e.sees("stopped")
        e.send(" Aask\x13")
        e.sees("Test proposal")
        self.assertNotIn("PROPOSED", e.screen)
        e.send("\x1b")
        e.quit(":q\r")

    def test_refuse_tool_requirement_and_sensitive_paths(self):
        e = self.start()
        (self.root / "hooks").touch()
        e.send(" itest\x13")
        e.sees("Managed tool")
        self.assertNotIn("thread/start", self.log.read_text())
        e.send("\x1b")
        e.send(":e .env\r i")
        e.sees("Sensitive path")
        e.quit()


if __name__ == "__main__":
    unittest.main(verbosity=2)
