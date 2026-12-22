"""Shell work remains interactive and cancellable across surface changes."""

from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor


class JobsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-tasks-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / "original.txt"
        self.file.write_text("project text\n")
        self.e = Editor(self.root, ["original.txt"])
        self.addCleanup(self.e.close)
        self.e.sees("project text")

    def close_panel(self):
        self.e.send("\x1b")
        self.e.wait(lambda: " · all · " not in self.e.screen)
        self.e.sees("project text")

    def test_separate_commands_stream_and_cancel_independently(self):
        e = self.e
        (self.root / "first.sh").write_text(
            "echo FIRST_READY\n"
            "while [ ! -e go ]; do sleep .1; done\n"
            "echo FIRST_FINISHED\n"
        )
        (self.root / "second.sh").write_text(
            "echo SECOND_READY\nsleep 30\ntouch should-not-run\n"
        )
        e.send(":!sh first.sh\r")
        e.sees("Jobs · all")
        e.sees("FIRST_READY")
        self.close_panel()
        e.send(":!sh second.sh\r")
        e.sees("SECOND_READY")
        e.sees("2 active · 2 retained")
        e.send("\x03")
        e.sees("Shell cancelled")
        e.send("d")
        e.sees("Acknowledged")
        e.send("D")
        e.sees("1 retained")
        e.sees("FIRST_READY")
        (self.root / "go").touch()
        e.sees("FIRST_FINISHED")
        e.sees("Shell finished")
        self.close_panel()
        e.send(":jobs\r")
        e.sees("FIRST_FINISHED")
        e.send("dD")
        e.sees("0 retained")
        self.close_panel()
        e.quit()
        self.assertFalse((self.root / "should-not-run").exists())
        self.assertEqual(self.file.read_bytes(), b"project text\n")

    def test_terminal_controls_stripped_and_errors_remain_searchable(self):
        (self.root / "report.sh").write_text(
            "printf '\\033[31mRed text\\033[0m\\r\\n'\n"
            "printf '\\033]52;c;DO_NOT_EMIT\\007after\\n'\n"
            "echo 'stderr example' >&2\nexit 7\n"
        )
        e = self.e
        e.send(":!sh report.sh\r")
        e.sees("Shell failed")
        e.sees("Red text")
        e.sees("stderr example")
        e.sees("after")
        self.assertNotIn(b"DO_NOT_EMIT", e.raw)
        e.send("/absent")
        e.sees("No matching messages")
        e.send("\x1b\x7fstderr\r")
        e.sees("stderr example")
        e.send("fff")
        e.sees("warnings/errors")
        e.send("q")
        e.sees("project text")
        e.send(":messages\r")
        e.sees("No matching messages")
        self.assertNotIn("stderr example", e.screen)
        self.close_panel()
        e.quit()

    def test_command_errors_are_transient_and_issues_can_be_filtered_and_dismissed(self):
        self.e.quit()
        script = self.root / "sample.lua"
        script.write_text("""
local red = require("red")
red.on("editor:ready", function(ctx) ctx.ui.message("Issue publisher ready") end)
red.command{name="Problem", run=function(ctx)
    ctx.ui.publish_issue("build", "Build failed", "See the compiler output")
end}
""")
        e = Editor(self.root, ["-c", f'plugins.sample="{script}"', "original.txt"])
        self.addCleanup(e.close)
        e.sees("Issue publisher ready")
        e.send(":UnknownThing\r")
        e.sees('× unknown command "UnknownThing"')
        e.send(":messages\r")
        e.sees("No matching messages")
        self.assertNotIn("UnknownThing", e.screen)
        e.send("q")
        e.send(":Problem\r")
        e.sees("Build failed")
        e.send(":messages\r")
        e.sees("See the compiler output")
        e.send("/absent")
        e.sees("No matching messages")
        e.send("\x1b\x7fcompiler\r")
        e.sees("Build failed")
        e.send("d")
        e.sees("No matching messages")
        e.send("q")
        e.sees("project text")
        e.quit()

    def test_only_display_output_is_stripped_from_filters(self):
        e = self.e
        e.send(":%!printf 'first\\r\\nnext\\r\\n'\r")
        e.sees("Filter applied")
        self.close_filter(e)
        e.quit(":wq\r")
        self.assertEqual(self.file.read_bytes(), b"first\r\nnext\r\n")

    def close_filter(self, editor):
        editor.send("\x1b")
        editor.wait(lambda: "Jobs · all" not in editor.screen)
        editor.sees("next")

    def test_truncated_output_keeps_the_end_and_can_be_paged(self):
        (self.root / "long.sh").write_text(
            "printf head; head -c 100000 /dev/zero | tr '\\000' a; printf '\\nlast-line\\n'\n"
        )
        e = self.e
        e.send(":!sh long.sh\r")
        e.sees("Shell finished")
        e.sees("Earlier output truncated")
        # PageDown advances five detail rows. At 54 columns, the
        # retained 60 KiB tail takes over 1,100 rows to display.
        e.send("\x1b[6~" * 240)
        e.sees("last-line")
        self.close_panel()
        e.quit()

    def test_manual_update_in_a_source_checkout_reports_the_unmanaged_install(self):
        e = self.e
        e.send("idraft ")
        e.send("\x1b")
        e.send(":update\r")
        e.sees("not managed by the standalone updater")
        e.send(":jobs\r")
        e.sees("failed")
        self.close_panel()
        e.sees("draft project text")
        e.quit()
        self.assertEqual(self.file.read_bytes(), b"project text\n")
