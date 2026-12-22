"""Real directory reads with a Lua callback and no external tools."""

import os
from pathlib import Path
import sys
import tempfile
import unittest

from terminal_test import Editor


class DirectoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="rk-directories-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.tree = self.root / "tree"
        self.tree.mkdir()
        (self.root / "example.txt").write_text("keep\n")
        (self.root / "view.lua").write_text(r"""
local red = require("red")
local function show(data)
    assert(data.error == red.json.null and not data.truncated)
    local labels = {}
    for _, item in ipairs(data.entries) do
        assert(item.path == "alias/" .. item.name)
        table.insert(labels, item.name)
    end
    red.ui.message("Directory " .. table.concat(labels, " "))
end
red.command {name="Browse", run=function()
    red.workspace.list_directory("alias", show)
end}
red.command {name="Watch", run=function()
    red.workspace.watch("alias", 7, false, 100)
    red.ui.message("watching")
end}
red.on("filesystem:changed:7", function(_, data)
    red.workspace.unwatch(7)
    show(data)
end)
""")
        (self.root / "alias").symlink_to("tree", target_is_directory=True)

    def start(self):
        ed = Editor(self.root, ["-c", "k1_plugin_commands=true", "-c", "updates.mode=off", "example.txt"])
        self.addCleanup(ed.close)
        ed.sees("keep")
        ed.send(":PluginLoad view.lua\r", frame=False)
        ed.sees("Loaded view")
        return ed

    def test_watch_uses_the_same_directory_filter_and_keeps_the_alias(self):
        (self.tree / ".ignore").write_text("*.tmp\n")
        (self.tree / "hidden.tmp").touch()
        (self.tree / "Zoo").mkdir()
        (self.tree / "alpha.txt").touch()
        ed = self.start()
        ed.send(":Browse\r", frame=False)
        ed.sees("Directory Zoo .ignore alpha.txt")
        self.assertNotIn("hidden.tmp", ed.screen)
        ed.send(":Watch\r", frame=False)
        ed.sees("watching")
        (self.tree / "Second").mkdir()
        ed.sees("Directory Second Zoo .ignore alpha.txt")
        self.assertNotIn("hidden.tmp", ed.screen)
        ed.quit()

    @unittest.skipUnless(sys.platform.startswith("linux"), "requires a filesystem accepting non-UTF-8 names")
    def test_invalid_filename_bytes_are_replaced_only_in_the_listing(self):
        raw = os.fsencode(self.tree) + b"/invalid-\xff"
        with open(raw, "wb") as f:
            f.write(b"unchanged")
        ed = self.start()
        ed.send(":Browse\r", frame=False)
        ed.sees("Directory invalid-�")
        ed.quit()
        with open(raw, "rb") as f:
            self.assertEqual(f.read(), b"unchanged")
