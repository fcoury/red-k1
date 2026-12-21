"""Live Markdown commands should not operate on stale or literal text."""

from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor


class MarkdownTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-md-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / "notes.md"

    def start(self, *args):
        flags = ["-c", "clipboard.enabled=false", "-c", "lsp.enabled=false"]
        e = Editor(self.root, [*flags, *args, self.path])
        self.addCleanup(e.close)
        e.sees("NORMAL")
        return e

    def test_toggle_task_preserves_the_other_bytes_and_cannot_change_code(self):
        raw = "# Title\r\n\r\n> 1. [X] confirm 👋\r\n\r\n~~~\r\n- [ ] code\r\n~~~\r\n".encode()
        self.path.write_bytes(raw)
        e = self.start()
        e.send("2jgT")
        e.sees("[ ] confirm")
        e.send("3jgT")
        e.sees("No Markdown task on this line")
        e.quit(":wq\r")
        self.assertEqual(self.path.read_bytes(), raw.replace(b"[X]", b"[ ]"))

    def test_many_headings_go_to_the_active_line_and_filter_unsaved_titles(self):
        raw = "".join(f"## Section {i}\n" for i in range(2700))
        self.path.write_text(raw)
        e = self.start()
        e.send("G o")
        e.sees("Section 2699")
        e.send("\r")
        e.sees("2700:1")
        e.send("o# Pending")
        e.send("\x1b")
        e.send(":MarkdownOutline\rpen")
        e.sees("Pending")
        e.send("\r")
        e.sees("2701:1")
        e.quit()
        self.assertEqual(self.path.read_text(), raw)

    def test_yank_includes_empty_lines_and_works_outside_markdown(self):
        self.path = self.root / "notes.txt"
        self.path.write_bytes(b"first\n~~~~\nx\n\n~~~\ny\n~~~~\nlast\n")
        e = self.start()
        e.send(":MarkdownOutline\r")
        e.sees("Markdown outline works in Markdown buffers")
        e.send("6j:yank-code-block\rGp")
        e.sees("9:1")
        e.quit(":wq\r")
        self.assertEqual(self.path.read_bytes(), b"first\n~~~~\nx\n\n~~~\ny\n~~~~\nlast\nx\n\n~~~\ny\n")
