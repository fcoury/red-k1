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

    def test_concealed_label_hit_test_keyboard_reveal_and_per_window_toggle(self):
        raw = "top\nSee [read](#dest) now **bold** and ==marked==.\n\n# Dest\n"
        self.path.write_text(raw)
        e = self.start()
        e.sees("See read now bold and marked.")
        row = next(y for y, text in e.lines.items() if "See read" in text)
        col = e.lines[row].index("read") + 1
        e.send(f"\x1b[<0;{col};{row}M\x1b[<0;{col};{row}m")
        e.sees("2:6")
        self.assertEqual(e.cursor, (col, row))
        e.send("gx")
        e.sees("4:1")
        e.send("\x0f")
        e.sees("2:6")
        e.send("i")
        e.sees("See [read](#dest) now **bold** and ==marked==.")
        e.send("\x1b")
        e.send("gg0")
        e.send("\x17s:markdown-conceal\r")
        e.sees("Markdown conceal disabled")
        e.sees("See read now bold and marked.")
        e.sees("See [read](#dest) now **bold**")
        e.send(":markdown-conceal\r")
        e.sees("Markdown conceal enabled")
        e.send(":markdown-extended-marks\r")
        e.sees("See read now bold and ==marked==.")
        e.quit()
        self.assertEqual(self.path.read_text(), raw)

    def test_wrap_counts_visible_columns_and_preserves_literal_code(self):
        url = "https://example.invalid/" + "long/" * 33
        raw = ("intro\n" + f"go [there]({url}) now\n" +
               "~~~md\n[raw](url) **literal**\n~~~\nend\n")
        self.path.write_text(raw)
        e = self.start()
        e.resize(40, 12)
        e.sees("go there now")
        e.sees("[raw](url) **literal**")
        e.send("j0gj")
        e.sees("3:1")
        e.send("gk")
        e.sees("2:1")
        e.send("4l")
        e.sees("2:5")
        e.send("h")
        e.sees("go [there](https://example.invalid/")
        e.send("l")
        e.sees("go there now")
        e.quit()
        self.assertEqual(self.path.read_text(), raw)

    def test_table_source_reveal_escape_and_raw_byte_preservation(self):
        raw = b"| A | B |\r\n| --- | --- |\r\n| one |\r\n\r\nend\r\n"
        self.path.write_bytes(raw)
        e = self.start("-c", "window_borders_ascii=true")
        e.sees("+-----+-----+")
        e.sees("| one |     |")
        e.send("i")
        e.sees("| --- | --- |")
        e.send("\x1b")
        e.sees("+-----+-----+")
        e.send(":markdown-tables\r")
        e.sees("| --- | --- |")
        e.quit(":q\r")
        self.assertEqual(self.path.read_bytes(), raw)

    def test_table_mouse_maps_link_label_to_source_and_navigation(self):
        self.path.write_text("Name | Link\n--- | ---\n界 | [Take me](#here)\n\n# Here\n")
        e = self.start()
        e.sees("│ 界   │ Take me │")
        row = next(y for y, text in e.lines.items() if "Take me" in text)
        # One wide CJK character before the label adds an extra cell.
        col = e.lines[row].index("Take me") + 2
        e.send(f"\x1b[<0;{col};{row}M\x1b[<0;{col};{row}m")
        e.send("gx")
        e.sees("5:1")
        e.send("\x0f")
        e.wait(lambda: e.cursor == (col, row))
        e.quit()

    def test_metadata_and_formulas_preserve_source_and_undo_history(self):
        raw = (
            '---\ntitle: "K1 note"\ntags:\n  - port\n  - editor\n---\n\n'
            '# Title\n\nenergy $E = mc^2$ and $20$ and $\\unknown$.\n'
            '$$\n\\frac{1}{\\alpha} + \\sqrt{x^2}\n$$\n\nend\n'
        )
        self.path.write_text(raw)
        e = self.start()
        e.sees('title: "K1 note"')
        e.send("G")
        e.sees("port, editor")
        e.sees("energy $E = mc^2$")
        e.send(":markdown-math\r")
        e.sees("1/α + √(x²)")
        e.sees("energy E = mc² and $20$ and $\\unknown$.")
        e.send("kk")
        e.sees("10:1")
        e.send("7l")
        e.sees("energy $E = mc^2$")
        e.send("gg0")
        e.sees('title: "K1 note"')
        e.send(":markdown-frontmatter\rG")
        e.sees('title: "K1 note"')
        e.quit(":q\r")
        self.assertEqual(self.path.read_text(), raw)

    def test_diagram_reflows_and_direct_navigation_reveals_original_fence(self):
        raw = (
            "above\n\n~~~mermaid\nflowchart LR\n"
            "A[AlphaStart] --> B[BetaMiddle] --> C[GammaEnd]\n~~~\n\nbelow\n"
        )
        self.path.write_text(raw)
        e = self.start()
        e.sees("AlphaStart")
        self.assertNotIn("flowchart LR", e.screen)
        e.send("jj")
        e.sees("7:1")
        e.resize(28, 25)
        e.sees("▼")
        e.sees("GammaEnd")
        e.send(":4\r")
        e.sees("flowchart LR")
        e.send(":markdown-mermaid\rG")
        e.sees("~~~mermaid")
        e.send(":markdown-mermaid\r")
        e.sees("GammaEnd")
        e.quit(":q\r")
        self.assertEqual(self.path.read_text(), raw)

    def test_mermaid_literal_and_failure_keep_source(self):
        self.path.write_text(
            "start\n\n~~~~text\n~~~mermaid\nA --> B\n~~~\n~~~~\n\n"
            "~~~mermaid\ninvalid input\n~~~\n"
        )
        e = self.start()
        e.sees("A --> B")
        e.sees("invalid input")
        e.sees("mermaid: could not render")
        e.quit()
