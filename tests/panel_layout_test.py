"""Exercise panel layout persistence with NeoTree and a second Lua panel."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest

from terminal_test import Editor, existing_user


class PanelLayoutTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-panels-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.source = self.root / "main.txt"
        self.source.write_text("the editor\n")
        existing_user(self.root)
        self.file = self.root / "config/red-k1/preferences.json"
        self.foreign = {"neotree": {"side": "top", "horizontal_size": 5}}
        self.file.write_text(json.dumps({
            "welcome_completed": True, "last_seen_version": "0.1.0",
            "future": {"data": [1, 2, 3]},
            "panel_layouts": {"/other": self.foreign},
        }))

    def start(self, args=None):
        e = Editor(self.root, args or ["main.txt"])
        self.addCleanup(e.close)
        e.sees("the editor")
        return e

    def open_tree(self, ed):
        ed.send("\x05", frame=False)
        ed.wait(lambda: "󰈙 main.txt" in ed.screen and ed.cursor is None)

    def layouts(self):
        data = json.loads(self.file.read_text())
        self.assertEqual(data["panel_layouts"]["/other"], self.foreign)
        self.assertEqual(data["future"]["data"], [1, 2, 3])
        return data["panel_layouts"].get(str(self.root), {})

    def test_both_axes_survive_resize_restart_and_reset(self):
        e = self.start()
        self.open_tree(e)
        e.send("\x17>\x17J\x17+\x17K")
        expected = {"side": "top", "horizontal_size": 9, "vertical_size": 31}
        e.wait(lambda: self.layouts().get("neotree") == expected)
        e.send("\x17j")
        e.wait(lambda: "the editor" in e.lines.get(12, "") and e.cursor is not None)
        e.resize(35, 11)
        e.wait(lambda: "the editor" in e.lines.get(6, ""))
        # Shrinking a dock must not put a live document caret on top of
        # the file tree. Verify both the visible target and saved bytes.
        self.assertEqual(e.cursor, (5, 6))
        e.send("x:w\r", frame=False)
        e.wait(lambda: "he editor" in e.lines.get(6, "") and self.source.read_bytes() == b"he editor\n")
        e.send("u:w\r", frame=False)
        e.wait(lambda: "the editor" in e.lines.get(6, "") and self.source.read_bytes() == b"the editor\n")
        self.assertEqual(self.layouts()["neotree"], expected)
        e.quit()
        e = self.start()
        self.open_tree(e)
        e.wait(lambda: "the editor" in e.lines.get(12, ""))
        e.send("\x17H", frame=False)
        e.wait(lambda: e.lines.get(2, "").find("the editor") == 36)
        e.send("\x17l:panel-layout-reset neotree\r", frame=False)
        e.wait(lambda: e.lines.get(2, "").find("the editor") == 35)
        self.assertEqual(self.layouts(), {})
        e.quit()

    def test_drag_focus_zoom_and_close_do_not_corrupt_the_window_layout(self):
        e = self.start()
        self.open_tree(e)
        e.send("\x1b[<0;31;3M\x1b[<32;50;4M\x1b[<0;50;4m")
        e.wait(lambda: self.layouts().get("neotree", {}).get("vertical_size") == 49)
        e.send("\x17w\x17v")
        e.sees("[2/2]")
        e.send("\x17w\x17z")
        e.sees("ZOOM")
        self.assertNotIn("the editor", e.screen)
        e.send("\x17z\x17w")
        e.sees("[1/2]")
        e.send("\x17o", frame=False)
        e.wait(lambda: e.lines.get(2, "").find("the editor") == 4)
        self.assertNotIn("󰈙 main.txt", e.screen)
        e.quit()
        self.assertEqual(self.source.read_text(), "the editor\n")

    def test_plugin_and_tree_can_be_reset_independently(self):
        shutil.copyfile(Path(__file__).with_name("panel.lua"), self.root / "panel.lua")
        e = self.start(["-c", "k1_plugin_commands=true", "main.txt"])
        self.open_tree(e)
        e.send("\x17>\x17l")
        e.send(":PluginLoad panel.lua\r")
        e.sees("Loaded panel")
        e.send(":HelloPanel\r")
        e.focused_panel_text("Hello from a package")
        e.send("\x17K")
        e.wait(lambda: self.layouts().get("external-hello", {}).get("side") == "top")
        e.send("\x17j:panel-layout-reset neotree\r")
        e.wait(lambda: set(self.layouts()) == {"external-hello"})
        e.send(":panel-layout-reset wrong\r")
        e.sees('unknown panel "wrong"')
        e.send(":panel-layout-reset bad arguments\r")
        e.sees("usage: panel-layout-reset")
        e.send(":panel-layout-reset\r")
        self.assertEqual(self.layouts(), {})
        e.sees("Hello from a package")
        e.quit()
