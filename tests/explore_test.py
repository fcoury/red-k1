"""Exercise the shared Explore UI in a real terminal, with no LSP."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from terminal_test import BINARY, Editor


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

    def test_workspace_prefers_live_buffers_and_preserves_index_on_error(self):
        workspace = self.root / "work"
        workspace.mkdir()
        code = "fn main() { ask(); }\n"
        source = "fn ask() { }\n"
        lib = workspace / "lib.rs"
        lib.write_text(source)
        (workspace / "index.scip").write_bytes(b"\0not-a-parser-input")
        ed = self.start("work/main.rs", code)
        ed.send(" ee12l eR")
        ed.wait(lambda: "Indexed 2 project files" in ed.screen, timeout=10)
        ed.sees("lib.rs:1")
        ed.send(" ed")
        ed.sees("→ ask")
        ed.send("O// heading")
        ed.send("\x1b")
        ed.sees("NORMAL")
        ed.send(" eb")
        ed.sees("lib.rs:2")
        ed.send(":explore scan\r")
        ed.wait(lambda: "Indexed 2 project files" in ed.screen, timeout=10)
        ed.sees("lib.rs:2")
        ed.send(":explore pr\r")
        ed.wait(lambda: "not a git repository" in ed.screen, timeout=8)
        ed.sees("lib.rs:2")
        ed.send(" ed")
        ed.sees("2:4")
        ed.quit()
        self.assertEqual(lib.read_text(), source)
        self.assertEqual((workspace / "main.rs").read_text(), code)

    def test_cancel_during_index_leaves_the_buffer_editable(self):
        workspace = self.root / "work"
        workspace.mkdir()
        for number in range(100):
            (workspace / f"{number}.rs").write_text("fn test() {}\n" * 100)
        code = "fn main() { }\n"
        ed = self.start("work/main.rs", code)
        ed.send(" ee eR\x03")
        ed.sees("Indexing cancelled.")
        ed.send("I// local ")
        ed.sees("// local fn main")
        ed.send("\x1b")
        ed.quit()
        self.assertEqual((workspace / "main.rs").read_text(), code)

    def test_worker_filters_paths_and_limits_individual_files(self):
        folder = self.root / "sources"
        folder.mkdir()
        (folder / "script").write_text("#!/usr/bin/env python3\ndef visible():\n    pass\n")
        (folder / "big.rs").write_bytes(b" " * (512 * 1024 + 1))
        (folder / "broken.rs").write_bytes(b"\xff")
        (folder / "secret.rs").symlink_to(self.root / "outside.rs")
        (self.root / "outside.rs").write_text("fn outside() {}\n")
        (folder / "index.scip").write_bytes(b"not read")
        for name in ["target", "vendor", "node_modules", ".hidden"]:
            (folder / name).mkdir()
            (folder / name / "other.rs").write_text("fn excluded() {}\n")
        result = subprocess.run(
            [BINARY, "--explore-worker", "project", ""], cwd=folder,
            capture_output=True, text=True, check=True, timeout=15,
            env={"HOME": str(self.root), "PATH": "/usr/bin:/bin"},
        )
        batches = [json.loads(line) for line in result.stdout.splitlines()]
        end = batches[-1]
        self.assertTrue(end["complete"] and end["scip"])
        self.assertEqual((end["scanned"], end["skipped"]), (1, 2))
        self.assertEqual([w["name"] for b in batches for w in b["words"]], ["visible"])
        self.assertNotIn("outside", result.stdout)

    def test_large_buffer_replaces_a_pending_parse_after_edits_and_switches(self):
        text = (
            "fn origin() {}\n"
            + "fn item() { let value = 1; value }\n" * 4000
            + "fn test() { origin(); }\n"
        )
        (self.root / "small.rs").write_text("fn small() {}\n")
        ed = self.start("large.rs", text)
        ed.send(":explore on\rG12l")
        ed.sees("4002:13")
        ed.send("inew_")
        ed.sees("new_origin();")
        ed.send("\x1b")
        ed.wait(lambda: "new_origin  call" in ed.screen, timeout=15)
        self.assertNotIn("large.rs:1 ", ed.screen)
        ed.send("u:e small.rs\r")
        ed.wait(lambda: "small.rs" in ed.screen and "small" in ed.lines[4])
        ed.send(":e large.rs\rG012l")
        ed.wait(lambda: "large.rs:1 " in ed.screen, timeout=15)
        ed.send(" ed")
        ed.sees("1:4")
        ed.send("Gk0fv ef")
        ed.wait(lambda: "Following value (2)" in ed.screen, timeout=10)
        ed.send(" eq")
        ed.sees("Code explore off.")
        ed.quit()
        self.assertEqual((self.root / "large.rs").read_text(), text)
