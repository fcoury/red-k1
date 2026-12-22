"""Actions run through the production Lua and line-delimited RPC workers."""

import shutil
import tempfile
import unittest
from pathlib import Path

from terminal_test import Editor

HERE = Path(__file__).resolve().parent


class PluginCommandDefaultsTest(unittest.TestCase):
    def test_short_guide_is_opt_in_and_leaves_key_reference_available(self):
        with tempfile.TemporaryDirectory(prefix="red-k1-guide-") as tmp:
            root = Path(tmp).resolve()
            (root / "plain.txt").write_text("plain")
            ed = Editor(root, ["-c", "k1_help_commands=true", "plain.txt"])
            self.addCleanup(ed.close)
            ed.sees("NORMAL")
            for key in (":help\r", ":h\r"):
                ed.send(key, frame=False)
                ed.sees("EDIT")
                ed.send("\x1b", frame=False)
                ed.wait(lambda: "EDIT" not in ed.screen)
            ed.send(":keys\r", frame=False)
            ed.sees("Keyboard shortcuts")
            ed.send("\x1b", frame=False)
            ed.wait(lambda: "Keyboard shortcuts" not in ed.screen)
            ed.quit()

    def test_command_does_not_start_an_unconfigured_worker_by_default(self):
        with tempfile.TemporaryDirectory(prefix="red-k1-commands-") as tmp:
            root = Path(tmp).resolve()
            shutil.copyfile(HERE / "example.lua", root / "example.lua")
            (root / "plain.txt").write_text("plain")
            for options in ([], ["-c", "k1_plugin_commands=false"]):
                ed = Editor(root, [*options, "plain.txt"])
                try:
                    ed.sees("NORMAL")
                    ed.send(":PluginLoad example.lua\r")
                    ed.sees('unknown command "PluginLoad example.lua"')
                    ed.send(":ExampleCommand\r")
                    ed.sees('unknown command "ExampleCommand"')
                    ed.quit()
                finally:
                    ed.close()


class PluginsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-k1-plugins-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.root = root
        self.file = root / "one.txt"
        self.file.write_text("a👨‍👩‍👧‍👦b\n")
        (root / "two.txt").write_text("another")
        self.e = Editor(root, ["-c", "k1_plugin_commands=true", "one.txt", "two.txt"])
        self.addCleanup(self.e.close)
        self.e.sees("NORMAL")

    def test_search_events_report_motion_and_utf16_in_order(self):
        (self.root / "observe.lua").write_text("""
local red = require("red")
local seen = {}
local function record(s) seen[#seen + 1] = s end

red.on("search:highlighted", function(ctx, event)
    record(event.term .. "/" .. event.direction .. "/" .. event.source)
end)
red.on("search:cleared", function(ctx, event)
    record("clear:" .. event.term)
end)
red.on("mode:changed", function(ctx, event)
    if event.to == "Insert" then record(event.from .. "->" .. event.to) end
end)
red.on("cursor:moved", function(ctx, event)
    if event.mode == "Normal" and event.cause == "MoveRight" then
        record(event.x .. "/" .. event.lsp_character)
    end
end)
red.command {
    name = "Observed",
    run = function(ctx) ctx.ui.message(table.concat(seen, " ")) end,
}
""")
        e = self.e
        e.send(":PluginLoad observe.lua\r")
        e.sees("Loaded observe")
        e.send("ll0/b\r:noh\ri")
        e.sees("INSERT")
        e.send("\x1b")
        e.sees("NORMAL")
        e.send(":Observed\r")
        e.sees("1/1 2/12 b/Forward/CommitSearch clear:b Normal->Insert")
        e.quit()
        self.assertEqual(self.file.read_text(), "a👨‍👩‍👧‍👦b\n")

    def test_external_change_points_to_the_dirty_document_and_resolves(self):
        (self.root / "watch.lua").write_text("""
local red = require("red")
local seen = {}
red.on("file:external_change", function(_, event)
    local path = event.file:match("[^/]+$")
    seen[#seen + 1] = table.concat({
        path, event.document_id, event.buffer_index, event.change, tostring(event.dirty)
    }, "/")
end)
red.command {
    name = "Watched",
    run = function(ctx) ctx.ui.message("watched " .. table.concat(seen, " ")) end,
}
""")
        e = self.e
        e.send(":PluginLoad watch.lua\r")
        e.sees("Loaded watch")
        e.send("iuser ")
        e.send("\x1b")
        e.sees("user a")
        original = self.file.read_bytes()
        self.file.write_bytes(b"other writer\n")
        e.wait(lambda: "[CONFLICT] [+]" in e.screen and "needs attention" in e.screen)
        e.send(":Watched\r", frame=False)
        e.sees("watched one.txt/1/0/modified/true")
        self.assertIn("user a", e.screen)
        self.assertEqual(self.file.read_bytes(), b"other writer\n")
        self.file.write_bytes(original)
        e.wait(lambda: "[CONFLICT]" not in e.screen and "[+]" in e.screen)
        e.send("0")
        self.assertNotIn("needs attention", e.screen)
        e.quit()

    def test_bundled_lua_picker_and_theme(self):
        e = self.e
        e.send(":BufferPicker\r")
        e.sees("Search open buffers")
        e.sees("Buffers")
        e.send("two\x16")
        # The split can paint before the Lua worker publishes both bars.
        e.wait(
            lambda: "NORMAL" in e.screen and "another" in e.screen and "│" in e.screen
            and "one.txt" in e.lines.get(1, "") and "two.txt" in e.lines.get(1, "")
        )
        left, right = e.lines[1].split("│")
        self.assertIn("one.txt", left)
        self.assertIn("two.txt", right)
        e.send(":ThemeBrowser\r")
        e.sees("134 themes")
        # The Lua preview and picker dismissal can paint separate frames.
        # Require the selected paper on the live grid after returning to Normal.
        e.send("\x0e\r", frame=False)
        e.wait(lambda: "NORMAL" in e.screen and "134 themes" not in e.screen
               and any(b"48;2;250;248;247" in row for row in e.ansi_rows.values()))
        e.quit()

    def test_picker_without_a_preview_uses_the_width_for_its_labels(self):
        name = "src/tower/" + "long-directory-" * 2 + "/two.txt"
        (self.root / "choices.lua").write_text("""
local red = require("red")
red.command {
    name = "ShowChoices",
    run = function(ctx)
        ctx.ui.picker {
            title = "Choose a file",
            items = { { id = "different", label = "src/tower/one.txt" },
                      { id = "target", label = "%s" },
                      { id = "long", label = "/" .. string.rep("folder/", 22) .. "last.txt" } },
            selected = function(item) ctx.ui.message("chosen " .. item.id) end,
        }
    end,
}
""" % name)
        e = self.e
        e.send(":PluginLoad choices.lua\r")
        e.sees("Loaded choices")
        e.send(":ShowChoices\r")
        e.sees("Choose a file")
        e.sees(name)
        # Rust clips the right edge but filters on the complete label.
        e.sees("/" + "folder/" * 9)
        self.assertNotIn("last.txt", e.screen)
        e.send("last.txt\r")
        e.sees("chosen long")
        e.send(":ShowChoices\r")
        e.sees("Choose a file")
        e.send("two\r")
        e.sees("chosen target")
        e.quit()

    def test_opt_in_summary_and_unload(self):
        e = self.e
        shutil.copyfile(HERE / "example.lua", self.root / "example.lua")
        e.send(":PluginLoad example.lua\r")
        e.sees("Loaded example")
        e.send(":Plugins\r")
        e.sees("BUILT-IN LUA")
        e.send("\x1b")
        e.send(":PluginUnload example\r")
        e.sees("Unloaded example")
        e.send(":ExampleCommand\r")
        e.sees('unknown command "ExampleCommand"')
        e.quit()

    def test_example_commands_and_bad_reload(self):
        e = self.e
        target = self.root / "example.lua"
        shutil.copyfile(HERE / "example.lua", target)
        e.send(":PluginLoad example.lua\r")
        e.sees("Loaded example")
        e.send(":ExampleCommand\r")
        e.sees("Hello from the example Lua plugin")
        target.write_text("deliberately invalid Lua source here")
        e.send(":PluginLoad example.lua\r")
        e.sees("Stopped example")
        e.send(":plugin-status\rexample")
        e.wait(lambda: "Plugin: example" in e.screen and "active, reload rejected" in e.screen)
        e.send("\x1b")
        # The status filter or a resize may paint once more before Esc.
        # Wait for the picker to close before sending the next command.
        e.wait(lambda: "Plugin status" not in e.screen and "NORMAL" in e.screen)
        e.send(":ExampleCommand\r")
        e.sees("Hello from the example Lua plugin")
        shutil.copyfile(HERE / "example.lua", target)
        e.send(":PluginLoad example.lua\r")
        e.sees("Loaded example")
        e.send(":plugin-status\rexample")
        e.wait(lambda: "Plugin: example" in e.screen and "State: active" in e.screen)
        self.assertNotIn("reload rejected", e.screen)
        e.send("\x1b")
        e.wait(lambda: "Plugin status" not in e.screen and "NORMAL" in e.screen)
        e.send(f":PluginLoad {HERE / 'panel.lua'}\r")
        e.sees("Loaded panel")
        e.send(":HelloPanel\r")
        e.dismiss_panel("Hello from a package")
        e.quit()
        self.assertEqual(self.file.read_text(), "a👨‍👩‍👧‍👦b\n")

    def test_native_modules_and_infinite_loop_rejected(self):
        e = self.e
        script = self.root / "limited.lua"
        script.write_text(
            "assert(os==nil and io==nil and debug==nil and load==nil and package==nil)\n"
            'require("red").command{name="Spin",run=function(ctx) '
            'ctx.ui.message("staged"); while true do end end}\n'
        )
        e.send(":PluginLoad limited.lua\r")
        e.sees("Loaded limited")
        e.send(":Spin\r")
        e.sees("instruction limit")
        self.assertNotIn("staged", e.screen)
        e.quit()

    def test_lua_package_suspends_for_input_then_applies_one_edit(self):
        plugin = self.root / "draft"
        plugin.mkdir()
        (plugin / "init.lua").write_text('require("handlers")')
        (plugin / "handlers.lua").write_text("""
local red = require("red")
red.command {
    name = "Draft",
    args = { initial = "string" },
    run = function(ctx, args)
        local snap = assert(ctx.documents.snapshot()).document
        local text = ctx.ui.input { title = "Write prefix", initial = args.initial }
        if not text then return ctx.ui.message("Discarded draft") end
        local start = { line = 0, character = 0 }
        local result, err = ctx.documents.apply {
            path = snap.path, expected_revision = snap.revision,
            edits = { { range = { start = start, ["end"] = start }, text = text } },
        }
        if not result then return nil, err end
        ctx.ui.message("Inserted " .. text)
    end,
}
""")
        e = self.e
        e.send(":PluginLoad draft\r")
        e.sees("Loaded draft")
        e.send(":Draft initial=one\r")
        e.sees("Write prefix")
        e.send("\x1b")
        e.sees("Discarded draft")
        e.send(":Draft initial=one\r")
        e.sees("Write prefix")
        e.send("\x1b[D雪")
        e.sees("on雪e")
        e.send("\r")
        e.sees("Inserted on雪e")
        e.sees("on雪ea👨‍👩‍👧‍👦b")
        e.send("u")
        e.send(":w\r")
        e.saved(self.file)
        self.assertEqual(self.file.read_text(), "a👨‍👩‍👧‍👦b\n")
        e.quit()

    def test_lua_timer_cannot_apply_to_a_different_buffer(self):
        plugin = self.root / "later.lua"
        plugin.write_text("""
local red = require("red")
red.command {
    name = "Later",
    run = function(ctx)
        local doc = assert(ctx.documents.snapshot()).document
        ctx.time.debounce("delay", 350, function()
            local start = { line = 0, character = 0 }
            local result = ctx.documents.apply {
                path = doc.path, expected_revision = doc.revision,
                edits = { { range = { start = start, ["end"] = start }, text = "wrong" } },
            }
            if not result then ctx.ui.message("Stale change rejected") end
        end)
        ctx.ui.message("Scheduled change")
    end,
}
""")
        e = self.e
        e.send(":PluginLoad later.lua\r")
        e.sees("Loaded later")
        e.send(":Later\r")
        e.sees("Scheduled change")
        e.send(":bn\r")
        e.sees("another")
        e.sees("Stale change rejected")
        self.assertNotIn("wrong", e.screen)
        e.send(":w\r")
        e.saved(self.root / "two.txt")
        self.assertEqual((self.root / "two.txt").read_text(), "another")
        e.quit()

    def test_late_effect_cancels_just_the_stale_handler(self):
        (self.root / "late.lua").write_text("""
local red = require("red")
local state = "initial"
red.command {
    name = "Late",
    run = function(ctx)
        state = "before yield"
        local message = "FROM PREVIOUS BUFFER"
        for _ = 1, 64 do message = ctx.text.lower(message) end
        ctx.ui.message(message)
        state = "resumed stale handler"
    end,
}
red.command {
    name = "Report",
    run = function(ctx) ctx.ui.message("Same worker: " .. state) end,
}
""")
        e = self.e
        e.send(":PluginLoad late.lua\r")
        e.sees("Loaded late")
        # The buffer switch runs in the same input batch as the first command.
        e.send(":Late\r:bn\r:Report\r")
        e.sees("another")
        e.sees("Same worker: before yield")
        self.assertNotIn(b"from previous buffer", e.raw)
        self.assertNotIn(b"Stopped late", e.raw)
        e.quit()

    def test_restore_rejects_a_late_callback_even_in_the_same_document(self):
        (self.root / "layout.lua").write_text("""
local red = require("red")
local saved
red.command {name="Capture", run=function(ctx)
    saved = ctx.editor.state()
    ctx.ui.message("saved layout")
end}
red.command {name="Delayed", run=function(ctx)
    for _ = 1, 32 do ctx.text.lower("waiting") end
    local report, err = ctx.editor.restore(saved)
    ctx.ui.message(err and err.message or "restored unexpectedly")
end}
""")
        e = self.e
        e.send(":PluginLoad layout.lua\r")
        e.sees("Loaded layout")
        e.send(":Capture\r")
        e.sees("saved layout")
        e.send(":Delayed\rl")
        e.sees("Plugin command context changed")
        e.send("x:w\r")
        e.saved(self.file)
        self.assertEqual(self.file.read_bytes(), b"ab\n")
        e.send("u:w\r")
        e.saved(self.file)
        self.assertEqual(self.file.read_text(), "a👨‍👩‍👧‍👦b\n")
        e.quit()

    def test_restore_never_opens_an_unseen_file_outside_the_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            other = Path(folder).resolve() / "outside.txt"
            other.write_text("external document")
            (self.root / "linked.txt").symlink_to(other)
            (self.root / "restore.lua").write_text("""
local red = require("red")
red.command {name="LoadLayout", run=function(ctx)
    local state = ctx.editor.state()
    state.buffers[1].path = "linked.txt"
    state.buffers[2].path = "missing.txt"
    local report = ctx.editor.restore(state)
    if not report.restored and #report.skipped_files == 2 and #report.opened_files == 0 then
        ctx.ui.message("neither file opened")
    end
end}
""")
            e = self.e
            e.send(":PluginLoad restore.lua\r")
            e.sees("Loaded restore")
            e.send(":LoadLayout\r")
            e.sees("neither file opened")
            self.assertNotIn(b"external document", e.raw)
            e.send(":bn\r")
            e.sees("another")
            e.quit()
            self.assertEqual(other.read_bytes(), b"external document")
            self.assertFalse((self.root / "missing.txt").exists())

    def test_repopulating_history_previews_the_edit_that_will_be_reverted(self):
        ed = self.e
        ed.send("iart ")
        ed.send("\x1b")
        ed.sees("NORMAL")
        ed.send("A two")
        ed.send("\x1b")
        ed.sees("NORMAL")
        ed.send(":AgentHistory\r")
        ed.sees("2 edits in 1 file")
        ed.sees("+  two")
        ed.send("j", frame=False)
        ed.sees("+ art")
        ed.send("a", frame=False)
        ed.sees("No agent edits yet")
        ed.send("a", frame=False)
        ed.sees("+  two")
        self.assertNotIn("+ art", ed.screen)
        ed.send("r", frame=False)
        ed.sees("3 edits in 1 file")
        ed.send("q", frame=False)
        ed.sees("art a👨‍👩‍👧‍👦b")
        self.assertNotIn(" two", ed.screen)
        self.assertEqual(self.file.read_text(), "a👨‍👩‍👧‍👦b\n")
        ed.send("u")
        ed.sees("b two")
        ed.quit()

    def test_history_query_and_paste_never_trigger_row_shortcuts(self):
        ed = self.e
        ed.send("iart ")
        ed.send("\x1b")
        ed.sees("NORMAL")
        ed.send(":AgentHistory\r")
        ed.sees("1 edit in 1 file")
        ed.send("/story", frame=False)
        ed.sees("Changes /story")
        ed.sees("No matching files")
        ed.sees("FILTER")
        # Even after accepting the filter, r has no visible row to target.
        ed.send("\rr", frame=False)
        ed.sees("FILES")
        ed.send("/\x1b[200~:rqa\nq\x1b[201~", frame=False)
        ed.sees("Changes /story:rqa")
        ed.send("\x7f", frame=False)
        ed.wait(lambda: "Changes /story:rq" in ed.screen and "Changes /story:rqa" not in ed.screen)
        ed.send("\x1b")
        ed.sees("FILES")
        ed.sees("1 edit in 1 file")
        ed.send("q", frame=False)
        ed.sees("art a👨‍👩‍👧‍👦b")
        self.assertNotIn(b"Reverted edit", ed.raw)
        self.assertEqual(self.file.read_text(), "a👨‍👩‍👧‍👦b\n")
        ed.send("u")
        ed.wait(lambda: "art a" not in ed.screen)
        self.assertNotIn("[+]", ed.screen)
        ed.quit()

    def test_workspace_history_selective_revert_via_bundled_agent(self):
        e = self.e
        e.send("ifirst ")
        e.send("\x1b")
        e.send("A last")
        e.send("\x1b")
        e.send(":AgentHistory\r")
        e.sees("Edit history")
        e.sees("2 edits")
        e.sees("last")
        e.send("j")
        e.sees("first")
        e.send("r")
        e.sees("3 edits")
        e.send("q")
        e.sees("a👨‍👩‍👧‍👦b last")
        self.assertNotIn("first", e.screen)
        e.send("u")
        e.sees("first a👨‍👩‍👧‍👦b last")
        e.send(":AgentHistory\r")
        e.sees("3 edits")
        e.send("q\x12")
        e.sees("a👨‍👩‍👧‍👦b last")
        e.send(":AgentHistory\r")
        e.sees("3 edits")
        self.assertNotIn(b"Stopped agent", e.raw)
        e.send("q")
        e.quit()
        self.assertEqual(self.file.read_text(), "a👨‍👩‍👧‍👦b\n")

    def test_lazy_activation_uses_overrides_and_honors_disabled_plugins(self):
        folder = self.root / "config/red-k1/plugins"
        folder.mkdir(parents=True)
        (folder / "theme_browser.lua").write_text(
            'local red = require("red")\n'
            'red.command {name="ThemeBrowser", run=function(ctx) '
            'ctx.ui.message("Custom browser") end}\n'
        )
        self.e.send(":ThemeBrowser\r")
        self.e.sees("Custom browser")
        self.e.quit()
        other = Editor(
            self.root, ["-c", 'disabled_plugins=["theme_browser"]', "one.txt"]
        )
        self.addCleanup(other.close)
        other.sees("NORMAL")
        other.send(":ThemeBrowser\r")
        other.sees("Esc to resume · Theme picker unavailable")
        self.assertNotIn("Custom browser", other.screen)
        other.send("dd", frame=False)
        other.pump_for(0.1)
        self.assertNotIn("[+]", other.screen)
        other.send("\x1b", frame=False)
        other.wait(lambda: "Esc to resume" not in other.screen)
        other.quit()

    def test_bundled_project_search_opens_utf8_byte_location(self):
        folder = self.root / "src"
        folder.mkdir()
        target = folder / "sample.rs"
        target.write_text("abc\n雪 found_here\n")
        e = self.e
        e.send(":ProjectSearch\r")
        e.sees("Find in Files")
        e.send("found_here")
        e.sees("sample.rs src/:2:5")
        e.sees("1 matches")
        e.send("\r")
        e.sees("NORMAL")
        # The picker reports a UTF-8 byte offset. The status line counts
        # graphemes and the physical cursor also includes the four-cell gutter.
        e.sees("2:3")
        self.assertEqual(e.cursor[0], 8)
        self.assertIn("雪 found_here", e.lines[e.cursor[1]])
        e.send("i!")
        e.sees("2:4")
        e.sees("雪 !found_here")
        e.send("\x1b")
        e.sees("NORMAL")
        e.send(":w\r")
        e.saved(target)
        self.assertEqual(target.read_text(), "abc\n雪 !found_here\n")
        e.quit()

    def test_search_toggle_hidden_persists_and_cancel_closes_busy_picker(self):
        (self.root / ".hidden.txt").write_text("unique_test_phrase\n")
        e = self.e
        e.send(":ProjectSearch\r")
        e.sees("Find in Files")
        e.send("unique_test_phrase")
        e.sees("0 matches")
        e.send("\x1bh")
        e.sees("+hidden")
        e.sees(".hidden.txt :1:1")
        e.send("\x1b")
        e.wait(lambda: "Find in Files" not in e.screen and "NORMAL" in e.screen)
        e.send(":ProjectSearch\r")
        e.sees("+hidden")
        e.send("mismatch")
        e.send("\x1b")
        e.wait(lambda: "Find in Files" not in e.screen and "NORMAL" in e.screen)
        e.quit()

    def test_rpc_edits_are_versioned_and_undo_belongs_to_plugin(self):
        e = self.e
        e.send(f":RpcLoad {HERE / 'rpc-hello'}\r")
        e.sees("Loaded rpc-hello")
        e.send(":RpcHello K1\r")
        e.sees("Hello, K1, from Python RPC")
        e.send(":RpcApply xyz\r")
        e.sees("RPC edit applied")
        e.sees("a👨‍👩‍👧‍👦b xyz")
        e.send(":RpcUndo\r")
        e.sees("RPC edit undone")
        e.send(":RpcApply more\r")
        e.sees("RPC edit applied")
        e.send("i!")
        e.send("\x1b")
        e.send(":RpcUndo\r")
        e.sees("plugin transaction is no longer the document's latest change")
        e.sees("more")
        e.quit()

    def test_rpc_event_picker_and_storage(self):
        e = self.e
        e.send(f":RpcLoad {HERE / 'rpc-hello'}\r")
        e.sees("Loaded rpc-hello")
        e.send(":RpcPicker\r")
        e.sees("Python RPC picker")
        e.sees("RPC picker ready")
        e.send("Beta")
        e.wait(lambda: "Beta" in e.screen and "Alpha" not in e.screen)
        e.send("\r")
        e.wait(lambda: "Python RPC picker" not in e.screen)
        e.send(":RpcLastEvent\r")
        e.sees("picker:selected (python-choice/beta)")
        for count in (1, 2):
            e.send(":RpcStorage\r")
            e.sees(f"Persistent RPC count: {count}")
        e.send(":w\r")
        e.saved(self.file)
        e.send(":RpcLastEvent\r")
        e.sees("file:saved")
        e.quit()


if __name__ == "__main__":
    unittest.main(verbosity=2)
