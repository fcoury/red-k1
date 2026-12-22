"""Exercise the production formatter process and the on-disk save boundary."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

from terminal_test import Editor


class FormatterTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-fmt-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / "child/test #雪.rs"
        self.file.parent.mkdir()
        self.file.write_bytes(b"before   \r\n")
        self.log = self.root / "request.json"
        self.formatter = self.root / "node_modules/.bin/format-test"
        self.formatter.parent.mkdir(parents=True)
        self.formatter.write_text("#!" + sys.executable + "\n" + """
import json,os,sys,time
from pathlib import Path

data = sys.stdin.buffer.read()
Path("request.json").write_text(json.dumps(dict(
    args=sys.argv[1:], env=os.environ["FMT_LOCATION"],
    cwd=os.getcwd(), input=data.decode("utf-8"))))
if "fail" in sys.argv:
    print("bad format",file=sys.stderr)
    sys.exit(4)
if "wait" in sys.argv:
    time.sleep(0.5)
if "hold" in sys.argv:
    until = time.monotonic() + 10
    while not Path("release").exists() and time.monotonic() < until:
        time.sleep(0.01)
if "binary" in sys.argv:
    sys.stdout.buffer.write(b"\\xff")
else:
    sys.stdout.buffer.write(data.replace(b"before","after 雪".encode()))
""")
        self.formatter.chmod(0o755)
        (self.root / "marker.txt").write_text("workspace")

    def start(self, mode="ok", provider="auto"):
        cfg = self.root / "config/red-k1/config.toml"
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text(
            f'[formatting]\nprovider="{provider}"\n'
            "[lsp]\nenabled=false\n"
            '[languages.rust.formatter]\nname="Test tool"\ncommand="format-test"\n'
            'root_markers=["marker.txt"]\n'
            'env={FMT_LOCATION="{workspace}::{file}"}\n'
            'args=["{workspace}", "{file}", "literal $(echo hi)", "' + mode + '"]\n'
        )
        e = Editor(self.root, [str(self.file)])
        self.addCleanup(e.close)
        e.sees("before")
        return e

    def test_local_formatter_receives_trimmed_input_and_literal_arguments(self):
        e = self.start()
        e.send(":w\r")
        e.saved(self.file)
        self.assertEqual(self.file.read_bytes(), "after 雪\r\n".encode())
        request = json.loads(self.log.read_text())
        self.assertEqual(request["input"], "before\r\n")
        self.assertEqual(request["cwd"], str(self.root))
        self.assertEqual(
            request["args"],
            [str(self.root), str(self.file), "literal $(echo hi)", "ok"],
        )
        self.assertEqual(request["env"], f"{self.root}::{self.file}")
        e.send("u")
        e.sees("before")
        e.send("u")
        e.send(":w!\r")
        e.saved(self.file)
        self.assertEqual(self.file.read_bytes(), b"before   \r\n")
        e.quit()

    def test_manual_format_is_unsaved_and_undoable(self):
        e = self.start()
        e.send(" f")
        e.sees("formatted with Test tool")
        e.sees("after 雪")
        self.assertEqual(self.file.read_bytes(), b"before   \r\n")
        e.send("u")
        e.sees("before")
        e.quit(":q\r")

    def test_failed_formatter_reports_the_unformatted_save(self):
        e = self.start("fail")
        e.send(":w\r")
        e.sees("saved unformatted")
        e.sees("exited with 4")
        self.assertEqual(self.file.read_bytes(), b"before\r\n")
        e.quit()

    def test_non_utf8_output_does_not_replace_text(self):
        e = self.start("binary")
        e.send(" f")
        e.sees("non-UTF-8")
        e.sees("before")
        e.quit(":q\r")

    def test_user_edit_cancels_pending_write_and_quit(self):
        e = self.start("wait")
        e.send(":wq\r")
        e.wait(self.log.exists)
        e.send("iNEW ")
        e.sees("NEW before")
        e.send("\x1b")
        e.sees("Ignored stale formatter result")
        self.assertEqual(self.file.read_bytes(), b"before   \r\n")
        self.assertIsNone(e.proc.poll())
        e.quit()

    def test_ctrl_c_and_force_write_do_not_run_another_formatter(self):
        e = self.start("wait")
        e.send(":w\r")
        e.wait(self.log.exists)
        e.send("\x03")
        e.sees("Formatting cancelled")
        original = self.log.stat().st_mtime_ns
        e.quit(":wq!\r")
        self.assertEqual(self.log.stat().st_mtime_ns, original)

    def test_write_all_never_saves_edits_made_while_waiting_for_another_file(self):
        other = self.root / "other.rs"
        other.write_bytes(b"before\n")
        e = self.start("hold")
        e.send("iOne ")
        e.send("\x1b")
        e.sees("NORMAL")
        e.send(":e other.rs\r")
        e.sees("other.rs")
        e.send("iTwo ")
        e.send("\x1b")
        e.sees("NORMAL")
        e.send(":wqa\r")
        e.wait(self.log.exists)
        self.assertEqual(json.loads(self.log.read_text())["args"][1], str(self.file))
        e.send("0iNew ")
        e.sees("New Two before")
        e.send("\x1b")
        e.sees("NORMAL")
        (self.root / "release").touch()
        e.sees("buffer changed")
        self.assertIsNone(e.proc.poll())
        self.assertEqual(self.file.read_bytes(), "One after 雪\r\n".encode())
        self.assertEqual(other.read_bytes(), b"before\n")
        e.send(":w!\r")
        e.saved(other)
        self.assertEqual(other.read_bytes(), b"New Two before\n")
        self.assertIsNone(e.proc.poll())
        e.quit()

    def test_lsp_provider_does_not_run_the_external_tool(self):
        e = self.start(provider="lsp")
        e.quit(":wq\r")
        self.assertFalse(self.log.exists())
        self.assertEqual(self.file.read_bytes(), b"before\r\n")

    def test_exclusions_keep_markdown_hard_breaks(self):
        self.file = self.file.with_suffix(".md")
        self.file.write_bytes(b"before  \n")
        e = self.start()
        e.quit(":wq\r")
        self.assertEqual(self.file.read_bytes(), b"before  \n")
