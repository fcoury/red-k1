"""Exercise owner-specific snapshots using temporary editors and synthetic drafts."""

import json
from pathlib import Path
import tempfile
import unittest

from parity.lua_host import BINARY, settle, with_plugin

PLUGIN = r"""
local red = require("red")
local saved
local function panel()
    red.ui.create_text_panel("notes",{
        side="left", width=35, title="Notes", composer={placeholder="Type here",rows=2}
    })
end
local function current(ctx)
    return ctx.editor.state().panels.panels[1].text.composer
end
red.command { name="NotesOpen", run=function(ctx)
    panel()
    red.ui.focus_text_panel_composer("notes")
end }
red.command { name="NotesCapture", run=function(ctx)
    saved=ctx.editor.state()
    ctx.storage.set("first",current(ctx))
end }
red.command { name="NotesResume", run=function(ctx)
    red.ui.focus_text_panel_composer("notes")
end }
red.command { name="NotesRestore", run=function(ctx)
    local result=ctx.editor.restore(saved)
    ctx.storage.set("same",{current=current(ctx),ok=result.restored})
end }
red.command { name="NotesReopen", run=function(ctx)
    red.ui.close_panel("notes")
    local result=ctx.editor.restore(saved)
    panel()
    ctx.storage.set("new",{current=current(ctx),ok=result.restored})
end }
red.on("editor:panes_restore",function(ctx,event)
    ctx.storage.set("layout",event)
end)
red.lifecycle("before_exit",function(ctx,event)
    ctx.storage.set("end",event.panels)
end)
"""


class PanelDraftTest(unittest.TestCase):
    def test_draft_restore_and_shutdown_respect_the_live_owner(self):
        with tempfile.TemporaryDirectory(prefix="red-owner-") as tmp:
            home = Path(tmp).resolve() / "editor"

            def text(panels):
                return panels["panels"][0]["text"]["composer"]

            with with_plugin(BINARY, False, home, PLUGIN) as (ed, read):
                ed.send(":NotesOpen\r", frame=False)
                ed.sees("Type here")
                ed.send("é🌊 test", frame=False)
                ed.sees("é🌊 test")
                ed.send("\x17l", frame=False)
                settle(ed, 0.13)
                ed.send(":NotesCapture\r", frame=False)
                saved = read("first")
                self.assertEqual(saved, {"text": "é🌊 test", "cursor": 7})
                ed.send(":NotesResume\r", frame=False)
                settle(ed, 0.18)
                ed.send("!", frame=False)
                ed.sees("test!")
                ed.send("\x17l", frame=False)
                settle(ed, 0.13)
                ed.send(":NotesRestore\r", frame=False)
                self.assertEqual(read("same"), {"current": {"text": "é🌊 test!", "cursor": 8}, "ok": True})
                ed.send(":NotesReopen\r", frame=False)
                self.assertEqual(read("new"), {"current": saved, "ok": True})
                self.assertIsNone(text(read("layout")))
                ed.sees("é🌊 test")
            stored = home / "state/red-k1/plugin-observe.end.json"
            self.assertEqual(text(json.loads(stored.read_bytes())), saved)
