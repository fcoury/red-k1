"""Use only local executables for release metadata and external links."""

import json
import os
from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor

PROJECT = "https://github.com/fcoury/red-k1"
TAG = "v0.1.0"


class ReleaseNotesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="rk-news-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.source = self.root / "work.txt"
        self.source.write_text("original\n")
        self.tools = self.root / "bin"
        self.tools.mkdir()
        self.response = self.root / "response"
        self.visits = self.root / "visits"
        self.request = self.root / "request"
        for name in ("open", "xdg-open"):
            self.stub(name, 'for arg do last="$arg"; done\nprintf "%s\\n" "$last" >> visits')
        self.stub("curl", 'printf "%s\\n" "$@" > request\n/bin/cat response')

    def stub(self, name, script):
        path = self.tools / name
        path.write_text("#!/bin/sh\nset -eu\n" + script + "\n")
        path.chmod(0o700)

    @staticmethod
    def record(ed, path):
        # The shell creates the file before printf or echo has written
        # the URL or PID. Wait for the line terminator before reading it.
        ed.wait(lambda: path.exists() and path.read_bytes().endswith(b"\n"))
        return path.read_text()

    def start(self, fetch=True):
        args = ["-c", "updates.mode=off", "-c", "lsp.enabled=false", "-c", "disable_ai=true",
                "-c", f"fetch_release_notes={str(fetch).lower()}", "work.txt"]
        # The test PATH cannot resolve the real browser opener or curl.
        ed = Editor(self.root, args, {"PATH": str(self.tools)})
        self.addCleanup(ed.close)
        ed.sees("original")
        ed.send(":changelog\r")
        ed.sees("RELEASE NOTES")
        return ed

    def test_published_notes_replace_the_installed_section(self):
        self.response.write_text(json.dumps({
            "tag_name": TAG,
            "published_at": "2026-12-09T03:04:00Z",
            "draft": False,
            "body": "### Features\n\n- Downloaded preview\n\n## Installation\nUnneeded setup",
        }))
        ed = self.start()
        ed.sees("Downloaded preview")
        ed.sees("v0.1.0 · Dec 9, 2026")
        self.assertNotIn("Unneeded setup", ed.screen)
        args = self.request.read_text().splitlines()
        self.assertEqual(args[-1], "https://api.github.com/repos/fcoury/red-k1/releases/tags/v0.1.0")
        self.assertNotIn(str(self.source), args)
        ed.send("o", frame=False)
        self.assertEqual(self.record(ed, self.visits), f"{PROJECT}/releases/tag/{TAG}\n")
        ed.send("q")
        ed.sees("original")
        ed.quit()
        self.assertEqual(self.source.read_bytes(), b"original\n")

    def test_offline_tabs_links_and_mouse_target_survive_reflow(self):
        ed = self.start(fetch=False)
        ed.sees("same editor")
        ed.send("]", frame=False)
        ed.send("\r", frame=False)
        self.assertEqual(self.record(ed, self.visits).strip(), f"{PROJECT}/blob/main/README.md")
        ed.resize(68, 22)
        ed.wait(lambda: "NORMAL" in ed.lines.get(21, ""))
        y, line = next((i, text) for i, text in ed.lines.items() if i <= 22 and "Full changelog" in text)
        x = line.index("Full changelog") + 1
        ed.send(f"\x1b[<0;{x};{y}M\x1b[<0;{x};{y}m")
        ed.sees("Tab Highlights")
        ed.sees("0.1.0 · Preview")
        ed.send("G")
        ed.sees("port log")
        self.assertFalse(self.request.exists())
        ed.send("q")
        ed.sees("original")
        ed.quit()

    def test_dismissal_stops_a_pending_release_request(self):
        self.stub("curl", 'echo $$ > request\nexec /bin/sleep 30')
        ed = self.start()
        pid = int(self.record(ed, self.request))
        ed.send("q")
        ed.sees("original")
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        ed.quit()

    def test_timeout_leaves_the_bundled_notes_and_editor_responsive(self):
        self.stub("curl", 'echo $$ > request\nexec /bin/sleep 30')
        ed = self.start()
        pid = int(self.record(ed, self.request))
        ed.send("\t")
        ed.sees("Tab Highlights")

        def expired():
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
            return False

        ed.wait(expired, timeout=8)
        ed.sees("0.1.0 · Preview")
        ed.send("q")
        ed.sees("original")
        ed.quit()


if __name__ == "__main__":
    unittest.main()
