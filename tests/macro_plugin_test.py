"""Commands in nested or counted macros wait for exactly their own reply."""

from pathlib import Path
import tempfile
import unittest

from terminal_test import BINARY, Editor
from parity.macro_plugins import (
    ORIGINAL, SESSION, apply_before_save, expect_snapshot, mapping, run, settle, start, trial,
)

WRITE = "dd:w<CR>"


class MacroPluginTest(unittest.TestCase):
    def test_lazy_command_resumes_only_on_success(self):
        for result in ("allow", "deny", "exit", "invalid"):
            with self.subTest(result=result):
                run(BINARY, False, result, warm=False)

    def test_plugin_edit_stops_recorded_keys_but_allows_a_mapped_save(self):
        apply_before_save(BINARY, False)

    def test_mapped_actions_wait_before_delete_and_save(self):
        mapping(BINARY, False)

    def test_nested_counted_macro_keeps_one_undo_group_across_replies(self):
        with trial(BINARY, False) as (ed, path):
            ed.send(":register c :DocumentProbe count<CR>iX<Esc>\r")
            start(ed, "2@cA!<Esc>:w<CR>")
            expect_snapshot(ed, path, "count1").touch()
            expect_snapshot(ed, path, "count2", b"X" + ORIGINAL).touch()
            ed.wait(lambda: path.read_bytes() == b"XX" + ORIGINAL.replace(b"abc", b"abc!"))
            ed.send("u")
            ed.wait(lambda: "X🌿abc" not in ed.screen)
            ed.sees("🌿abc")
            ed.send(":w\r", frame=False)
            ed.wait(lambda: path.read_bytes() == ORIGINAL)

    def test_busy_worker_rejects_the_next_command_and_its_macro(self):
        with trial(BINARY, False) as (ed, path):
            ed.send(":DocumentProbe first\r")
            gate = expect_snapshot(ed, path, "first")
            start(ed, ":DocumentProbe second<CR>" + WRITE)
            ed.sees("RPC plugin `rpc-document` is busy")
            self.assertEqual(path.read_bytes(), ORIGINAL)
            gate.touch()
            ed.sees("approved first")
            settle(ed)
            self.assertFalse((path.parent / "second.json").exists())
            self.assertEqual(path.read_bytes(), ORIGINAL)

    def test_input_cancels_the_rest_even_after_undo(self):
        for keys in ("iX", "\x1b[200~X\x1b[201~"):
            with self.subTest(keys=keys), trial(BINARY, False) as (ed, path):
                start(ed, ":DocumentProbe wait<CR>" + WRITE)
                gate = expect_snapshot(ed, path, "wait")
                ed.send(keys)
                ed.sees("X🌿")
                if "INSERT" in ed.screen:
                    ed.send("\x1b")
                ed.send("u")
                ed.wait(lambda: "X🌿" not in ed.screen)
                gate.touch()
                ed.sees("approved wait")
                settle(ed)
                self.assertEqual(path.read_bytes(), ORIGINAL)
                self.assertIn("🌿abc", ed.screen)

    def test_mouse_input_stops_the_macro_but_the_original_command_can_finish(self):
        with trial(BINARY, False) as (ed, path):
            start(ed, ":DocumentProbe recheck<CR>" + WRITE)
            gate = expect_snapshot(ed, path, "recheck")
            ed.send("\x1b[<0;6;2M\x1b[<0;6;2m")
            ed.sees("2:2")
            gate.touch()
            ed.sees("approved recheck")
            self.assertEqual((path.parent / "recheck.done").read_bytes(), ORIGINAL)
            self.assertEqual(path.read_bytes(), ORIGINAL)

    def test_a_rejected_host_edit_cannot_be_overridden_by_a_success_reply(self):
        with trial(BINARY, False) as (ed, path):
            start(ed, ":DocumentProbe reject<CR>" + WRITE)
            expect_snapshot(ed, path, "reject").touch()
            ed.sees("approved reject")
            settle(ed)
            self.assertEqual(path.read_bytes(), ORIGINAL)

    def test_resize_preserves_the_wait_and_replays_after_success(self):
        with trial(BINARY, False) as (ed, path):
            start(ed, ":DocumentProbe wait<CR>" + WRITE)
            gate = expect_snapshot(ed, path, "wait")
            ed.resize(73, 21)
            ed.wait(lambda: "NORMAL" in ed.lines.get(20, ""))
            self.assertEqual(path.read_bytes(), ORIGINAL)
            gate.touch()
            ed.wait(lambda: path.read_bytes() == b"tail")

    def test_detach_does_not_cancel_owner_playback(self):
        with trial(BINARY, False) as (ed, path):
            start(ed, ":DocumentProbe wait<CR>" + WRITE)
            gate = expect_snapshot(ed, path, "wait")
            ed.quit("\x1c")
            gate.touch()
            other = Editor(path.parent, ["--attach", SESSION], ed.env)
            try:
                other.wait(lambda: path.read_bytes() == b"tail")
                other.sees("tail")
                other.quit("\x1c")
            finally:
                other.close()

    def test_resumed_macro_still_requires_direct_input_for_shell_commands(self):
        with trial(BINARY, False) as (ed, path):
            start(ed, ":DocumentProbe wait<CR>:!touch unexpected<CR>" + WRITE)
            expect_snapshot(ed, path, "wait").touch()
            ed.sees("Run shell commands directly")
            self.assertFalse((path.parent / "unexpected").exists())
            self.assertEqual(path.read_bytes(), ORIGINAL)

    def test_lua_success_resumes_and_failure_aborts_without_unloading(self):
        with tempfile.TemporaryDirectory(prefix="rk-lua-") as tmp:
            root = Path(tmp).resolve()
            path = root / "source.txt"
            path.write_bytes(ORIGINAL)
            (root / "step.lua").write_text("""
local red = require("red")
red.command {
    name="Deny",
    run=function(ctx)
        assert(ctx.documents.snapshot())
        error("Cannot continue")
    end,
}
red.command {
    name="Allow",
    run=function(ctx)
        assert(ctx.documents.snapshot())
        ctx.ui.message("Checked the source")
    end,
}
""")
            ed = Editor(root, ["-c", "k1_plugin_commands=true", "source.txt"])
            try:
                ed.sees("NORMAL")
                ed.send(":PluginLoad step.lua\r")
                ed.sees("Loaded step")
                start(ed, ":Deny<CR>" + WRITE)
                ed.sees("step:")
                ed.resize(168, 28)
                ed.sees("Cannot continue")
                self.assertEqual(path.read_bytes(), ORIGINAL)
                start(ed, ":Allow<CR>" + WRITE)
                ed.wait(lambda: path.read_bytes() == b"tail")
                ed.quit()
            finally:
                ed.close()


if __name__ == "__main__":
    unittest.main()
