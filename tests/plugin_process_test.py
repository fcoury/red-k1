"""Run the live Lua process boundary with disposable scripts and file watches."""

import json
from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor


class ProcessTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-plugin-process-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.config = self.root / "config/red-k1"
        self.config.mkdir(parents=True)
        (self.root / "sample.txt").write_text("keep me\n")
        (self.root / "work").mkdir()

    def start(self, body, *, grant=("python3",), name="sample"):
        plugin = self.root / f"{name}.lua"
        plugin.write_text(
            'local red = require("red")\n'
            'red.on("editor:ready", function(ctx) ctx.ui.message("Process fixture ready") end)\n'
            + body
        )
        settings = "[plugins]\n" + f"{name}={json.dumps(str(plugin))}\n"
        if grant is not None:
            settings += f"[plugin_permissions.{name}]\nprocess={json.dumps(grant)}\n"
        (self.config / "config.toml").write_text(settings)
        ed = Editor(self.root, ["sample.txt"], {"PLUGIN_TEST_SECRET": "private"})
        self.addCleanup(ed.close)
        ed.sees("Process fixture ready")
        return ed

    def launch(self, source, extra="", *, grant=("python3",)):
        (self.root / "work/process.py").write_text(source)
        ed = self.start(
            r"""
local out, err, failures = {}, {}, {}
red.command {
    name = "Probe",
    run = function()
        local id = red.process.spawn {
            command = "python3", args = {"process.py", "one two", "$HOME"}, cwd = "work",
            """
            + extra
            + r"""
        }
        red.on("process:" .. id, function(_, event)
            assert(event.process_id == id)
            assert(event.plugin_name == "sample")
            if event.type == "stdout" then table.insert(out, event.line)
            elseif event.type == "stderr" then table.insert(err, event.line)
            elseif event.type == "error" then table.insert(failures, event.message)
            elseif event.type == "exit" then
                red.ui.message(tostring(event.code) .. " | " .. table.concat(out, ",") .. " | " ..
                               table.concat(err, ",") .. " | " .. table.concat(failures, ","))
            end
        end)
    end,
}
""",
            grant=grant,
        )
        ed.send(":Probe\r")
        return ed

    def test_argument_boundaries_stdin_environment_and_nonzero_exit(self):
        ed = self.launch(
            r"""
import os, sys
assert sys.argv[1:] == ["one two", "$HOME"]
assert "PLUGIN_TEST_SECRET" not in os.environ
assert os.environ["LANG"] == "C"
assert sys.stdin.buffer.read() == "hello 👋\n".encode()
sys.stdout.buffer.write(b"one\r\n\ntwo\nlast")
sys.stderr.buffer.write(b"err\xffor\n")
sys.exit(7)
""",
            r'stdin = "hello 👋\n", env = { LANG = "C" },',
        )
        ed.sees("7 | one,,two,last | err�or |")
        ed.quit()

    def test_raw_stream_preserves_nul_line_endings_and_unicode(self):
        (self.root / "work/output.py").write_text('import sys\nsys.stdout.buffer.write("雪\\0file\\r\\n".encode())\n')
        ed = self.start(r"""
red.command { name = "Probe", run = function()
    local id = red.process.spawn { command = "python3", args = {"output.py"}, cwd = "work", raw_output = true }
    local seen = 0
    red.on("process:" .. id, function(_, event)
        if event.type == "stdout" then
            assert(event.line == "雪\0file\r\n")
            seen = seen + 1
        elseif event.type == "exit" then
            assert(seen == 1 and event.code == 0)
            red.ui.message("raw stream complete")
        end
    end)
end }
""")
        ed.send(":Probe\r")
        ed.sees("raw stream complete")
        ed.quit()

    def test_many_records_arrive_in_order_before_exit(self):
        (self.root / "work/output.py").write_text("for i in range(180): print(i)\n")
        ed = self.start(r"""
red.command { name = "Probe", run = function()
    local id = red.process.spawn { command = "python3", args = {"output.py"}, cwd = "work" }
    local seen = 0
    red.on("process:" .. id, function(_, event)
        if event.type == "stdout" then
            assert(event.line == tostring(seen))
            seen = seen + 1
        elseif event.type == "exit" then
            red.ui.message("delivered " .. seen .. " records")
        end
    end)
end }
""")
        ed.send(":Probe\r")
        ed.sees("delivered 180 records")
        ed.quit()

    def test_reload_does_not_follow_a_replaced_entry_or_reopen_an_unloaded_plugin(self):
        entry = self.root / "local.lua"
        other = self.root / "other.lua"

        def program(label):
            return f'''
local red = require("red")
red.on("editor:ready", function(ctx) ctx.ui.message("Ready {label}") end)
red.lifecycle("activate", function(ctx) ctx.ui.message("Starting {label}") end)
red.command {{name="Report", run=function(ctx) ctx.ui.message("Current {label}") end}}
'''

        entry.write_text(program("old"))
        other.write_text(program("different"))
        (self.config / "config.toml").write_text(f"[plugins]\nlocal={json.dumps(str(entry))}\n")
        ed = Editor(self.root, ["-c", "k1_plugin_commands=true", "sample.txt"])
        self.addCleanup(ed.close)
        ed.sees("NORMAL")
        # The initial frame can precede the plugin registration. Wait for
        # the old generation to publish its activation, just as for fixed.
        ed.sees("Starting old")
        ed.send(":Report\r", frame=False)
        ed.sees("Current old")

        entry.unlink()
        entry.symlink_to(other)
        ed.pump_for(0.7)
        ed.send(":plugin-status\r", frame=False)
        ed.sees("active, reload rejected")
        ed.send("\x1b", frame=False)
        ed.wait(lambda: "Plugin status" not in ed.screen)
        ed.send(":Report\r", frame=False)
        ed.sees("Current old")

        entry.unlink()
        entry.write_text(program("fixed"))
        ed.sees("Starting fixed")
        ed.send(":Report\r", frame=False)
        ed.sees("Current fixed")
        ed.send(":PluginUnload local\r", frame=False)
        ed.sees("Unloaded local")
        entry.write_text(program("disabled"))
        ed.pump_for(0.7)
        ed.send(":Report\r", frame=False)
        ed.sees('unknown command "Report"')
        self.assertEqual(other.read_text(), program("different"))
        ed.quit()

    def test_reject_program_without_launching_it(self):
        ed = self.launch('open("denied", "w").close()', grant=("git",))
        ed.sees("stopped for this session")
        ed.resize(168, 28)
        ed.sees("plugin `sample` is not allowed to run `python3`")
        self.assertFalse((self.root / "work/denied").exists())
        ed.quit()

    def test_unconfigured_file_cannot_claim_a_bundled_plugins_grant(self):
        (self.root / "git.lua").write_text("""local red = require("red")
red.command { name = "Claim", run = function()
    red.process.spawn { command = "git", args = {"--version"} }
end }
""")
        ed = Editor(self.root, ["-c", "k1_plugin_commands=true", "sample.txt"])
        self.addCleanup(ed.close)
        ed.sees("NORMAL")
        ed.send(":PluginLoad git.lua\r")
        ed.sees("Loaded git")
        ed.send(":Claim\r")
        ed.sees("does not have process permissions")
        ed.quit()

    def test_reject_environment_override(self):
        ed = self.launch('open("denied", "w").close()', 'env = { PATH = "/tmp" },')
        ed.sees("stopped for this session")
        ed.resize(168, 28)
        ed.sees("plugin process environment variable `PATH` is not allowed")
        self.assertFalse((self.root / "work/denied").exists())
        ed.quit()

    def test_long_line_does_not_consume_the_next_record(self):
        ed = self.launch(r'print("x"*300000); print("retained")')
        ed.sees("0 | retained |  | process output line exceeds 262144 bytes")
        ed.quit()

    def test_raw_output_overflow(self):
        ed = self.launch('print("x"*2400000)', "raw_output = true,")
        ed.sees("0 |  |  | raw process output exceeds 2097152 bytes")
        ed.quit()

    def test_directory_subscription(self):
        ed = self.start(
            r"""
red.command {name = "BeginWatch", run = function()
    red.workspace.watch("work", 82, false, 100)
    red.ui.message("watching")
end}
red.on("filesystem:changed:82", function(_, value)
    red.workspace.unwatch(82)
    red.ui.message(value.path .. ":" .. value.entries[1].name)
end)
""",
            grant=None,
        )
        ed.send(":BeginWatch\r")
        ed.sees("watching")
        (self.root / "work/file.txt").write_text("new file")
        ed.sees("work:file.txt")
        ed.quit()
