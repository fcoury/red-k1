"""Actions run through the production Lua and line-delimited RPC workers."""
import shutil
import tempfile
import unittest
from pathlib import Path

from terminal_test import Editor

HERE = Path(__file__).resolve().parent


class PluginsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-k1-plugins-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.root = root
        self.file = root / "one.txt"
        self.file.write_text("a👨‍👩‍👧‍👦b\n")
        (root / "two.txt").write_text("another")
        self.e = Editor(root, ["one.txt", "two.txt"])
        self.addCleanup(self.e.close)
        self.e.sees("NORMAL")

    def test_bundled_lua_picker_and_theme(self):
        e = self.e
        e.send(":BufferPicker\r")
        e.sees("PICKER")
        e.sees("Buffers")
        e.send("two\x16")
        e.sees("another")
        self.assertIn("one.txt", e.screen)
        e.send(":ThemeBrowser\r")
        e.sees("Red Light")
        e.send("\x0e\r")
        self.assertIn(b"250;248;247", e.raw)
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
        e.send(":ExampleCommand\r")
        e.sees("Hello from the example Lua plugin")
        e.send(f":PluginLoad {HERE / 'panel.lua'}\r")
        e.sees("Loaded panel")
        e.send(":HelloPanel\r")
        e.sees("Hello from a package")
        e.send("\x1b")
        e.quit()

    def test_native_modules_and_infinite_loop_rejected(self):
        e = self.e
        script = self.root / "limited.lua"
        script.write_text('assert(os==nil and io==nil and debug==nil and load==nil and package==nil)\n'
                          'require("red").command{name="Spin",run=function(ctx) '
                          'ctx.ui.message("staged"); while true do end end}\n')
        e.send(":PluginLoad limited.lua\r")
        e.sees("Loaded limited")
        e.send(":Spin\r")
        e.sees("instruction limit")
        self.assertNotIn("staged", e.screen)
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
        e.sees("no longer the most recent")
        e.sees("more")
        e.quit()

    def test_rpc_event_picker_and_storage(self):
        e = self.e
        e.send(f":RpcLoad {HERE / 'rpc-hello'}\r")
        e.sees("Loaded rpc-hello")
        e.send(":RpcPicker\r")
        e.sees("Python RPC picker")
        e.send("Beta\r")
        e.send(":RpcLastEvent\r")
        e.sees("picker:selected")
        for count in (1, 2):
            e.send(":RpcStorage\r")
            e.sees(f"Persistent RPC count: {count}")
        e.send(":w\r")
        e.sees("written")
        e.send(":RpcLastEvent\r")
        e.sees("file:saved")
        e.quit()


if __name__ == "__main__":
    unittest.main(verbosity=2)
