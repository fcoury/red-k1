"""Run Git status through the production editor, plugin and child processes."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from terminal_test import Editor


class GitStatusTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-git-status-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = {"HOME": str(self.root), "PATH": "/usr/bin:/bin"}
        self.file = self.root / "sample.txt"
        self.file.write_text("original\n")
        self.git("init", "-q")
        self.git("add", "sample.txt")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "first")
        (self.root / ".git/info/exclude").write_text("/config/\n/state/\n*.lua\n")
        (self.root / "src").mkdir()
        (self.root / "src/new file.txt").write_text("new file\n")
        self.index = self.git("ls-files", "--stage", "-z")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "--no-optional-locks", *args], env=self.env, cwd=self.root, timeout=10,
        )

    def start(self, *options):
        ed = Editor(self.root, [*options, "-c", "updates.mode=off", "sample.txt"], self.env)
        self.addCleanup(ed.close)
        ed.sees("original")
        return ed

    def test_helix_changed_files_without_the_dashboard_plugin(self):
        ed = self.start("-c", "editing_model=helix", "-c", 'disabled_plugins=["git"]')
        ed.send(" gnew file", frame=False)
        ed.sees("Changed files")
        ed.sees("src/new file.txt")
        ed.sees("untracked")
        ed.send("\r", frame=False)
        ed.wait(lambda: "Changed files" not in ed.screen and "src/new file.txt" in ed.screen)
        ed.send("A!", frame=False)
        ed.wait(lambda: "new file!" in ed.screen and ed.lines[ed.rows - 1].startswith(" INS "))
        ed.send("\x1b", frame=False)
        # A Git status redraw can arrive before the standalone Escape is
        # decoded. Sending u in that frame would insert it into the file.
        ed.wait(lambda: ed.lines[ed.rows - 1].startswith(" NOR ") and "new file!" in ed.screen)
        ed.send("u")
        ed.wait(lambda: "new file!" not in ed.screen and "[+]" not in ed.lines[ed.rows - 1])
        ed.send("\x0f", frame=False)
        ed.sees("original")
        ed.quit()
        self.assertEqual(self.git("ls-files", "--stage", "-z"), self.index)
        self.assertEqual((self.root / "src/new file.txt").read_bytes(), b"new file\n")
        self.assertEqual(self.file.read_bytes(), b"original\n")

    def test_reloading_stops_an_outstanding_git_request(self):
        control = self.root / ".git"
        wrapper = control / "git"
        wrapper.write_text("""#!/bin/sh
case " $* " in
    *" --ignored=matching "*)
        if test ! -f "$HOME/.git/blocked"; then
            echo $$ > "$HOME/.git/blocked"
            exec sleep 20
        fi
        ;;
esac
exec /usr/bin/git "$@"
""")
        wrapper.chmod(0o700)
        self.env["PATH"] = f"{control}:{self.env['PATH']}"
        (self.root / "status.lua").write_text("""
local red = require("red")
red.command {
    name = "Changes",
    run = function()
        local status = red.workspace.git_status("sample.txt")
        assert(status.error == red.json.null)
        local folder = status.status_index[status.root .. "/src"]
        red.ui.message("folder status " .. folder)
    end,
}
""")
        ed = self.start("-c", "k1_plugin_commands=true")
        ed.send(":PluginLoad status.lua\r", frame=False)
        ed.sees("Loaded status")
        ed.send(":Changes\r", frame=False)
        pid_file = control / "blocked"
        ed.wait(lambda: pid_file.is_file() and pid_file.stat().st_size > 0)
        pid = int(pid_file.read_text())
        ed.send(":PluginLoad status.lua\r", frame=False)
        ed.sees("Loaded status")

        def exited():
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
            return False

        ed.wait(exited)
        self.assertNotIn(b"folder status", ed.raw)
        ed.send(":Changes\r", frame=False)
        ed.sees("folder status untracked")
        ed.quit()
        self.assertEqual(self.file.read_bytes(), b"original\n")
        self.assertEqual(self.git("ls-files", "--stage", "-z"), self.index)
