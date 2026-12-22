"""Exercise offline SDK discovery, validation and supervised editor fixtures."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from terminal_test import BINARY, ROOT


class PluginCatalogTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-k1-catalog-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(
            HOME=tmp.name,
            XDG_CONFIG_HOME=str(self.root / "config"),
            PATH="/usr/bin:/bin",
        )

    def cli(self, *args, check=True):
        return subprocess.run(
            [BINARY, *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            check=check,
            timeout=10,
            text=True,
        )

    def data(self, *args):
        result = json.loads(self.cli("plugin", *args, "--json").stdout)
        self.assertTrue(result["ok"])
        self.assertEqual(result["host_api"], "0.23.0")
        return result["data"]

    def test_worker_handles_pure_helpers_locally_and_yields_editor_calls_in_order(self):
        script = self.root / "helpers.lua"
        script.write_text("""
local red = require("red")
red.command {
    name = "Probe",
    run = function()
        local label = "MiXeD"
        for i = 1, 512 do label = red.text.lower(label) end
        red.buffers.text(function(result)
            local text = red.text.trim(result.text)
            red.editor.set_cursor_position(2, 3, true)
            red.ui.message(label .. "/" .. text)
        end)
    end,
}
""")
        steps = [{"command": "Probe", "args": ""}, {"value": {"text": "  café 🌊  "}}, {}, {}]
        wire = "".join(
            json.dumps(dict(jsonrpc="2.0", id=i, method="runtime/step", params=data)) + "\n"
            for i, data in enumerate(steps, 1)
        )
        result = subprocess.run(
            [BINARY, "--lua-worker", script], cwd=self.root, env=self.env,
            text=True, input=wire, capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        replies = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4])
        read, move, message, done = [r["result"] for r in replies]
        self.assertEqual((read["kind"], read["method"]), ("start", "GetBufferText"))
        self.assertEqual((move["method"], move["args"]), ("SetCursorPosition", [2, 3, True]))
        self.assertEqual((message["method"], message["args"]), ("Print", ["mixed/café 🌊"]))
        self.assertEqual(done["calls"], ["lower"] * 512 + ["GetBufferText", "trim", "SetCursorPosition", "Print"])

    def test_local_helpers_keep_the_call_limit(self):
        script = self.root / "limit.lua"
        script.write_text("""
local red = require("red")
red.command {
    name = "Limit",
    run = function()
        for i = 1, 4097 do red.text.lower("Element") end
        red.ui.message("past limit")
    end,
}
""")
        step = dict(jsonrpc="2.0", id=1, method="runtime/step", params={"command": "Limit", "args": ""})
        result = subprocess.run(
            [BINARY, "--lua-worker", script], cwd=self.root, env=self.env,
            text=True, input=json.dumps(step) + "\n", capture_output=True, check=True, timeout=10,
        )
        packet = json.loads(result.stdout)
        self.assertIn("Too many plugin host calls", packet["error"]["message"])
        self.assertNotIn("past limit", result.stdout)

    def test_lookup_by_symbol_and_host(self):
        info = self.data("api", "describe", "GetEditorInfo")
        for name in ["editor.info", "ctx.editor.info", "red.editor.info"]:
            self.assertEqual(self.data("api", "describe", name), info)
        self.assertIn("RedEditorInfo", info["signature"])
        bad = self.cli(
            "plugin", "api", "describe", "editor.ifno", "--json", check=False
        )
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("editor.info", json.loads(bad.stdout)["diagnostic"]["message"])

    def test_schema_and_events(self):
        symbols = self.data("api", "list")
        self.assertEqual(len(symbols), 208)
        schema = json.loads((ROOT / "runtime/host_api.json").read_text())
        self.assertEqual(
            {s["host"] for s in symbols if s["host"]},
            {s["name"] for s in schema["calls"]},
        )
        self.assertEqual(self.data("api", "events"), schema["events"])
        matches = self.data("api", "search", "picker")
        self.assertLessEqual(len(matches), 12)
        self.assertTrue(any("picker" in hit["symbol"] for hit in matches))
        self.assertIn("file:saved", self.data("api", "events", "file:"))

    def test_export_api_and_scaffold_all_templates(self):
        dest = Path(self.cli("plugin", "sdk", "export", ".").stdout.strip())
        sdk = (self.root / dest / "red.lua").read_bytes()
        self.assertIn(b"RedBuffer", sdk)
        templates = self.cli("plugin", "example").stdout.splitlines()
        self.assertEqual(len(templates), 7)
        for name in templates:
            plugin = self.root / ("sample-" + name)
            data = self.data("new", str(plugin), "--template", name)
            self.assertEqual(data["template"], name)
            self.assertEqual((plugin / ".red-sdk/red.lua").read_bytes(), sdk)
            expected = 2 if name in ("picker", "model") else 1
            self.assertEqual(self.data("test", plugin)["passed"], expected)
            self.assertIn("red.test", (plugin / "tests/main.lua").read_text())
            self.assertNotEqual(
                self.cli("plugin", "new", str(plugin), check=False).returncode, 0
            )

    def test_check_every_bundled_plugin(self):
        index = json.loads((ROOT / "runtime/plugins.json").read_text())
        entries = sorted((ROOT / "runtime/plugins").glob("*.lua"))
        self.assertEqual(len(entries), 13)
        for entry in entries:
            with self.subTest(name=entry.stem):
                info = self.data("check", "@" + entry.stem)
                self.assertEqual(info["id"], entry.stem)
                self.assertEqual(info["entry"], "red-bundled:///plugins/" + entry.name)
                self.assertTrue(info["test_files"])
                self.assertEqual(
                    index[entry.stem],
                    {k: info[k] for k in ("commands", "events", "hooks")},
                )
                for command in info["commands"]:
                    self.assertGreater(command["line"], 0)
                    self.assertIn("red-bundled:///plugins/", command["source"])

    def test_check_static_calls_and_declaration_locations(self):
        plugin = self.root / "sample"
        self.data("new", plugin)
        self.assertEqual(self.data("check", plugin)["commands"][0]["name"], "Sample")
        source = plugin / "init.lua"
        for call in (
            "ctx.editor.ifno()",
            "ctx.editor.info(1, 2)",
            "ctx.ui.message(true)",
        ):
            with self.subTest(call=call):
                source.write_text(
                    'local red = require("red")\n'
                    'red.command { name = "Broken", run = function(ctx)\n'
                    f"  {call}\n"
                    "end }\n"
                )
                result = self.cli("plugin", "check", source, "--json", check=False)
                self.assertNotEqual(result.returncode, 0)
                diagnostic = json.loads(result.stdout)["diagnostic"]
                self.assertEqual(diagnostic["line"], 3)
                self.assertEqual(diagnostic["column"], 3)
                self.assertEqual(Path(diagnostic["path"]).resolve(), source.resolve())

    def test_one_helper_value_and_unrelated_test_failure(self):
        source = self.root / "results.lua"
        source.write_text("""
local red = require("red")
red.command {name="Summary", run=function()
    local rows = red.array()
    table.insert(rows, red.diff.preview("@@ hunk\\n+one\\n-two\\n"))
    table.insert(rows, red.color.blend("#ffffff", "#000000", 0.5))
    return rows
end}
""")
        cases = self.root / "results/tests"
        cases.mkdir(parents=True)
        test = cases / "case.lua"
        test.write_text('error("failed to load a test")\n')
        summary, gray = self.data("try", source, "Summary")["result"]
        self.assertEqual((summary["added"], summary["removed"]), (1, 1))
        self.assertEqual(gray, {"Rgb": {"r": 128, "g": 128, "b": 128}})
        for op in ("check", "test"):
            failed = self.cli("plugin", op, source, "--json", check=False)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("failed to load a test", failed.stderr)
            self.assertIn("case.lua:1", failed.stderr)

    def test_each_test_has_its_own_resume_limit(self):
        source = self.root / "rounds.lua"
        source.write_text("""
local red = require("red")
red.command {name="Read",run=function(ctx) return ctx.buffers.text().text end}
""")
        cases = self.root / "rounds/tests"
        cases.mkdir(parents=True)
        test = cases / "rounds.lua"
        test.write_text("""
local red = require("red")
for _, name in ipairs({"first","second"}) do
    red.test(name, function(t)
        for i=1,63 do
            local path = name..i..".txt"
            local result = t:run{command="Read",buffers={{name=path,text="content-"..i}}}
            assert(result.text == "content-"..i and result.result == result.text)
        end
    end)
end
""")
        self.assertEqual(self.data("test", source)["passed"], 2)
        test.write_text(test.read_text().replace("1,63", "1,64"))
        failed = self.cli("plugin", "test", source, check=False)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("too many fixture runs in first", failed.stderr)

    def test_private_worker_limits_and_module_resolution(self):
        script = self.root / "local.lua"
        script.write_text(
            'assert(not os and not io and not package and not debug)\nrequire("commands")'
        )
        modules = script.with_suffix("")
        modules.mkdir()
        module = modules / "commands.lua"
        module.write_text('require("red").command {name = "Run", run = function() end}')
        self.assertEqual(self.data("check", script)["commands"][0]["name"], "Run")
        module.unlink()
        module.symlink_to(script)
        self.assertNotEqual(
            self.cli("plugin", "check", script, check=False).returncode, 0
        )
        module.unlink()
        for code in ('require("../secret")', "while true do end", "io.open('foo')"):
            script.write_text(code)
            self.assertNotEqual(
                self.cli("plugin", "check", script, check=False).returncode, 0
            )
        self.assertNotEqual(
            self.cli("--plugin-author", "check", script, check=False).returncode, 0
        )

    def test_bundled_scenarios_and_editor_state(self):
        cases = json.loads((ROOT / "tests/parity/plugins.json").read_text())
        self.assertEqual(len(cases), 13)
        self.assertEqual(sum(len(row["tests"]) for row in cases.values()), 39)
        fixture = self.root / "input.json"
        for name, case in cases.items():
            with self.subTest(plugin=name):
                tests = self.data("test", name)
                self.assertEqual(tests["tests"], case["tests"])
                self.assertEqual(tests["passed"], len(case["tests"]))
                fixture.write_text(json.dumps(case["fixture"]))
                actual = self.data("try", name, "--fixture", fixture)
                self.assertEqual(len(actual["screen"]), 24)
                self.assertEqual(actual, case["expected"])

    def test_try_arguments_dialogs_and_revisions(self):
        self.data("new", "hello")
        for options in (["name=Lua"], ["--args", '{"name":"Lua"}']):
            state = self.data("try", "hello", "Hello", *options)
            self.assertEqual(state["result"], "Hello, Lua")
            self.assertIn("Hello, Lua", "\n".join(state["screen"]))
        for invalid in (["name=a", "name=b"], ["--args", '{"name":21}'], ["other=x"]):
            result = self.cli("plugin", "try", "hello", "Hello", *invalid, check=False)
            self.assertNotEqual(result.returncode, 0)
        self.data("new", "mark", "--template", "edit")
        spec = {"buffers": [{"name": "doc.md", "text": "雪"}]}
        fixture = self.root / "doc.json"
        fixture.write_text(json.dumps(spec))
        state = self.data("try", "mark", "Mark", "--fixture", fixture)
        self.assertEqual((state["revision"], state["text"]), (1, "✓ 雪"))
        spec["steps"] = [{"command": "UnmarkDocument"}]
        fixture.write_text(json.dumps(spec))
        state = self.data("try", "mark", "Mark", "--fixture", fixture)
        self.assertEqual((state["revision"], state["text"]), (2, "雪"))
        self.assertFalse((self.root / "doc.md").exists())

    def test_fixture_blocks_real_services_and_escaped_paths(self):
        self.data("new", "probe", "--template", "process")
        result = self.cli("plugin", "try", "probe", "Probe", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("processes", result.stderr)
        path = self.root / "fixture.json"
        for spec in (
            {"buffers": [{"name": "../private"}]},
            {"buffers": [{"name": "/outside"}]},
            {"buffers": [{"name": "a"}] * 65},
            {"steps": [{"key": ":"}]},
            {"steps": [{"advance_ms": 1}] * 257},
            {"steps": [{"reply": "GetConfig", "value": {}}]},
            {"steps": [{"event": "x", "unrelated": True}]},
            {"defer": ["Print"]},
        ):
            path.write_text(json.dumps(spec))
            result = self.cli("plugin", "try", "probe", "--fixture", path, check=False)
            self.assertNotEqual(result.returncode, 0)

    def test_skill_launchers_only_manage_their_own_files(self):
        folder = self.root / "launchers"

        def statuses(op):
            data = self.cli("plugin", "skill", op, "--dir", folder).stdout
            rows = [json.loads(line) for line in data.splitlines()]
            return {row["name"]: row["status"] for row in rows}

        for name in ("author", "port", "use"):
            guide = self.cli("plugin", "skill", "show", "red-plugin-" + name)
            self.assertIn("name: red-plugin-" + name, guide.stdout)
        self.assertEqual(set(statuses("status").values()), {"absent"})
        self.assertFalse(folder.exists())
        self.assertEqual(set(statuses("setup").values()), {"installed"})
        custom = folder / "red-plugin-author/SKILL.md"
        self.assertIn("red-k1 plugin skill show author", custom.read_text())
        custom.write_text("private notes")
        link = folder / "red-plugin-port/SKILL.md"
        link.unlink()
        link.symlink_to(custom)
        self.assertEqual(
            statuses("setup"),
            {"author": "custom", "port": "custom", "use": "installed"},
        )
        self.assertEqual(
            statuses("remove"), {"author": "custom", "port": "custom", "use": "removed"}
        )
        self.assertEqual(custom.read_text(), "private notes")
        self.assertTrue(link.is_symlink())

    def test_shell_completions(self):
        for shell in ("bash", "zsh", "fish", "powershell", "elvish"):
            script = self.cli("completions", shell).stdout
            self.assertIn("red-k1", script)
            self.assertIn("plugin", script)
        self.assertNotEqual(
            self.cli("completions", "missing", check=False).returncode, 0
        )
