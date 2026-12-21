"""Exercise the shared Explore UI in a real terminal, with no LSP."""

from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor


def click(x, y):
    return f"\x1b[<0;{x};{y}M\x1b[<0;{x};{y}m"


class ExploreTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-explore-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def start(self, name, content):
        path = self.root / name
        path.write_text(content)
        flags = ["-c", "lsp.enabled=false", "-c", "clipboard.enabled=false",
                 "-c", 'disabled_plugins=["barbecue","indent_guides","git"]']
        ed = Editor(self.root, [*flags, path])
        self.addCleanup(ed.close)
        ed.sees("NORMAL")
        return ed

    def test_follow_click_jump_help_and_cancel(self):
        text = "fn one() {}\nfn run() {\n    one();\n    one();\n}\n"
        ed = self.start("main.rs", text)
        ed.send(" E")
        ed.sees("Code explore on.")
        ed.send(click(10, 3) * 2)
        ed.sees("Following one (2)")
        ed.sees("one  call")
        ed.send(" ej")
        ed.sees("4:5")
        ed.send(" ed")
        ed.sees("1:4")
        ed.send(" eb")
        ed.sees("4:5")
        ed.send(" e?")
        ed.sees("Go to written type")
        ed.send(click(14, 9))
        ed.sees("2/17")
        ed.send("\r")
        ed.sees("Dim on.")
        ed.send(" eq")
        ed.sees("Code explore off.")
        ed.quit()
        self.assertEqual((self.root / "main.rs").read_text(), text)

    def test_outline_keeps_active_heading_and_trail_after_resize(self):
        text = "\n".join(f"## Part {i}" for i in range(80)) + "\n"
        ed = self.start("guide.md", text)
        ed.send("G:explore on\r")
        ed.sees("Outline")
        ed.wait(lambda: any("Part 79" in row.split("│")[-1] for row in ed.lines.values() if "│" in row))
        ed.send(click(76, 22))
        ed.sees("→ Part 78")
        ed.resize(64, 20)
        ed.wait(lambda: "Outline" not in ed.screen)
        ed.send(" eb")
        ed.sees("80:1")
        ed.send(" en")
        ed.sees("79:1")
        ed.quit()
        self.assertEqual((self.root / "guide.md").read_text(), text)

    def test_non_source_commands_are_read_only(self):
        ed = self.start("demo.txt", "just words\n")
        for keys, detail in [
            (" ef", "point at a name"),
            (" ed", "point at a name"),
            (" ej", "no references"),
            (" et", "no explicit type"),
            (" eb", "Start of the review trail"),
            (" en", "End of the review trail"),
        ]:
            ed.send(keys)
            ed.sees(detail)
        ed.send(" eq")
        ed.sees("Code explore off.")
        ed.quit()
        self.assertEqual((self.root / "demo.txt").read_text(), "just words\n")
