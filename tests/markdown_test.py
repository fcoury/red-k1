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
        e.sees("Markdown outline")
        e.wait(lambda: any("›" in s and "Section 2699" in s for s in e.lines.values()))
        e.send("\r")
        e.wait(lambda: "Markdown outline" not in e.screen and "2700:1" in e.screen)
        e.send("o# Pending")
        e.sees("# Pending")
        e.send("\x1b")
        e.sees("NORMAL")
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

    def test_failed_split_does_not_change_the_layout_buffer_or_jump_history(self):
        self.path.write_text("[broken](missing.md)\n[b](other.md#absent)\n[ok](other.md#real)\n")
        other = self.root / "other.md"
        other.write_text("Intro\n\n# Real\n")
        e = self.start()
        for index, reason in enumerate(("Cannot open linked file", "Markdown heading not found")):
            e.send("\x17x")
            e.sees(reason)
            e.sees(f"{index + 1}:1")
            self.assertNotIn("[1/2]", e.screen)
            self.assertFalse((self.root / "missing.md").exists())
            e.send(":ls\r")
            self.assertNotIn('"other.md"', e.lines[e.rows])
            e.send("j")
        e.send("\x17x")
        e.sees("3:1 [1/2]")
        e.send("\x17w")
        e.sees("3:1 [2/2]")
        e.send("\x0f")
        e.sees("other.md")
        e.quit()

    def test_link_target_focus_reuse_reorder_and_manual_clear(self):
        self.path.write_text("[a](other.md#top)\n[b](other.md#next)\n")
        other = self.root / "other.md"
        other.write_text("# Top\n\n# Next\n")
        e = self.start("-c", "markdown_link_split_focus=target", "-c",
                       "keys.normal.F3=ClearLinkDestination")
        e.send("\x17x")
        e.sees("1:1 [2/2]")
        e.send("\x17H")
        e.sees("1:1 [1/2]")
        e.send("\x17wjgx")
        e.sees("3:1 [1/2]")
        e.send("\x0f")
        e.sees("1:1 [1/2]")
        e.send("\x17w")
        e.sees("2:1 [2/2]")
        e.send("\x1bOR")
        e.send("gx")
        e.sees("3:1 [2/2]")
        e.send("\x0f")
        e.sees("notes.md")
        e.sees("2:1 [2/2]")
        e.quit()

    def test_ctrl_o_restores_exact_column_after_an_unsaved_heading_jump(self):
        self.path.write_text("[word](#new)\n\n# Old\n")
        e = self.start()
        e.send("G0fOCNew")
        e.send("\x1b")
        e.send("gg03l")
        e.sees("1:4")
        e.send("gx")
        e.sees("3:1")
        e.send("\x0f")
        e.sees("1:4")
        e.send("\t")
        e.sees("3:1")
        e.quit()
        self.assertEqual(self.path.read_text(), "[word](#new)\n\n# Old\n")
