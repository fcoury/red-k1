"""Check file operation errors and a private freedesktop Trash through real Lua."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

from terminal_test import Editor


class FileOperationsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="rk-file-ops-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "folder").mkdir()
        self.entry = self.root / "folder/space # 海.txt"
        self.entry.write_bytes(b"original\0bytes")
        (self.root / "demo.txt").write_bytes(b"keep\n")
        (self.root / "files.lua").write_text("""
local red = require("red")
local function run(kind, paths)
    local reply, err = red.workspace.file_operation {kind=kind, paths=paths}
    if err then reply = err.result end
    red.storage.set("latest", reply)
    red.ui.message(kind .. " done")
end
local targets = {"folder/space # 海.txt"}
red.command {name="TryTrash", run=function() run("trash", targets) end}
red.command {name="TryRestore", run=function() run("undo_trash", targets) end}
red.command {name="TryDelete", run=function() run("delete", {"folder", "absent"}) end}
""")
        self.data = self.root / "private-data"
        args = ["-c", "updates.mode=off", "-c", "k1_plugin_commands=true", "demo.txt"]
        self.ed = Editor(self.root, args, {"XDG_DATA_HOME": str(self.data)})
        self.addCleanup(self.ed.close)
        self.ed.sees("keep")
        self.ed.send(":PluginLoad files.lua\r", frame=False)
        self.ed.sees("Loaded files")

    def call(self, name, operation):
        self.ed.send(":Try" + name + "\r", frame=False)
        self.ed.sees(operation + " done")
        return json.loads((self.root / "state/red-k1/plugin-files.latest.json").read_bytes())

    def test_preflight_failure_keeps_all_selected_entries(self):
        reply = self.call("Delete", "delete")
        self.assertEqual(reply, {"ok": False, "error": f"{self.root}/absent does not exist"})
        self.assertEqual(self.entry.read_bytes(), b"original\0bytes")
        self.ed.quit()

    @unittest.skipUnless(sys.platform == "darwin", "Finder does not offer restore through this API")
    def test_restore_reports_the_mac_limitation_without_touching_the_trash(self):
        reply = self.call("Restore", "undo_trash")
        self.assertFalse(reply["ok"])
        self.assertIn("not supported on this platform", reply["error"])
        self.assertEqual(self.entry.read_bytes(), b"original\0bytes")
        self.ed.quit()

    @unittest.skipUnless(sys.platform.startswith("linux"), "uses an isolated freedesktop Trash")
    def test_private_trash_survives_a_restore_collision(self):
        reply = self.call("Trash", "trash")
        names = ["folder/space # 海.txt"]
        self.assertEqual(reply, {"ok": True, "error": None, "removed": names, "undo_supported": True})
        self.assertFalse(self.entry.exists())
        trashed = self.data / "Trash/files" / self.entry.name
        record = self.data / "Trash/info" / (self.entry.name + ".trashinfo")
        self.assertIn("space%20%23%20", record.read_text())
        self.assertEqual(trashed.read_bytes(), b"original\0bytes")
        self.entry.write_bytes(b"external writer")
        self.assertFalse(self.call("Restore", "undo_trash")["ok"])
        self.assertEqual(self.entry.read_bytes(), b"external writer")
        self.assertEqual(trashed.read_bytes(), b"original\0bytes")
        self.entry.unlink()
        self.ed.send(":echo clear\r", frame=False)
        self.ed.wait(lambda: "undo_trash done" not in self.ed.screen)
        restored = self.call("Restore", "undo_trash")
        self.assertEqual(restored, {"ok": True, "error": None, "restored": names})
        self.assertEqual(self.entry.read_bytes(), b"original\0bytes")
        self.assertFalse(trashed.exists())
        self.assertFalse(record.exists())
        self.ed.quit()
