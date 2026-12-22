"""Agent prompts and plugin composers keep input separate from project text."""

from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor


class AgentPromptTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="rk-agent-prompt-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / "notes.txt"
        self.path.write_text("original\n")
        self.marker = self.root / "unexpected"
        helper = self.root / "provider"
        helper.write_text("#!/bin/sh\ntouch unexpected\nexit 1\n")
        helper.chmod(0o700)
        self.ed = Editor(self.root, [
            "-c", "k1_plugin_commands=true", "-c", f'agent.command="{helper}"', "-c", "lsp.enabled=false",
            "-c", "updates.mode=off", "-c", "clipboard.enabled=false", "notes.txt",
        ])
        self.addCleanup(self.ed.close)
        self.ed.sees("NORMAL")

    def test_early_input_belongs_to_the_opening_prompt(self):
        ed = self.ed
        ed.send(" Aifast draft", frame=False)
        # A cold plugin launch can include several redraws under emulation.
        # Require the prompt and the complete draft to coexist on one frame.
        ed.wait(lambda: "Agent prompt" in ed.screen and "ifast draft" in ed.screen, timeout=12)
        self.assertIn("original", ed.screen)
        self.assertEqual(self.path.read_bytes(), b"original\n")
        self.assertFalse(self.marker.exists())
        self.assertNotIn("[+]", ed.screen)
        ed.send("\x13", frame=False)
        ed.send("\x1b")
        ed.sees("Esc cancel")
        ed.send("\x1b")
        ed.wait(lambda: "Agent prompt" not in ed.screen)
        ed.quit(":q\r")
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.path.read_bytes(), b"original\n")

    def test_plugin_gets_the_exact_multiline_submission_and_undo_is_private(self):
        script = self.root / "draft.lua"
        script.write_text("""
local red = require("red")
red.command {name="Draft", run=function(ctx)
    ctx.ui.open_composer("Review note", "", {"newest", "older"}, {
        submitted=function(value)
            assert(value == "東京\\nkeep both", value)
            ctx.ui.message("Received the exact draft")
        end,
        cancelled=function() ctx.ui.message("Cancelled") end,
    })
end}
""")
        ed = self.ed
        ed.send(":PluginLoad draft.lua\r")
        ed.sees("Loaded draft")
        ed.send(":Draft\r")
        ed.sees("Review note")
        ed.send("\x1b[200~東京\r\nkeep both\x1b[201~")
        ed.sees("keep both")
        ed.send("\x10")
        ed.sees("newest")
        ed.send("\x10")
        ed.sees("older")
        ed.send("\x0e\x0e")
        ed.sees("keep both")
        ed.send("\x1b")
        ed.sees("Esc cancel")
        ed.send("bdw")
        ed.wait(lambda: "keep both" not in ed.screen)
        ed.send("u")
        ed.sees("keep both")
        ed.send("\r")
        ed.sees("Received the exact draft")
        ed.send(":Draft\r")
        ed.sees("Review note")
        ed.send("\x03")
        ed.sees("Cancelled")
        ed.quit(":q\r")
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.path.read_bytes(), b"original\n")


if __name__ == "__main__":
    unittest.main()
