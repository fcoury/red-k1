"""Agent-facing Lua tools in a private Red process."""

import json
from pathlib import Path

from agent_tools_test import AgentFixture, request


TEMPLATES = Path(__file__).resolve().parents[1] / "runtime/lua/templates"


def install_drafts(root):
    (root / "loose.lua").write_bytes((TEMPLATES / "command.lua").read_bytes())
    (root / "bad.lua").write_text('print("x"\n')
    (root / "outside.lua").symlink_to("loose.lua")
    (root / "bundle/tests").mkdir(parents=True)
    (root / "bundle/init.lua").write_bytes((TEMPLATES / "command.lua").read_bytes())
    (root / "bundle/tests/test.lua").write_bytes((TEMPLATES / "command.test.lua").read_bytes())
    (root / "bundle/red-plugin.toml").write_text("""schema_version=1
[plugin]
id="demo"
name="Plugin demo"
entry="init.lua"
version="0.1.0"
red_api="^0.23.0"
""")
    (root / "broken.lua").write_text('require("red").ui.what()\n')
    (root / "isolated.lua").write_text(
        'assert(not os and not io and not debug and not source_trace and not source_location)\n'
    )
    (root / "secret.lua").write_text('error("should not run")\n')


def drafts():
    checks = [
        ("loose.lua", False), ("loose.lua", True), ("bad.lua", False),
        ("bundle", False), ("bundle/init.lua", True), ("bundle/red-plugin.toml", False),
        ("secret.lua", False), ("outside.lua", False), ("isolated.lua", False),
        ("broken.lua", False), ("demo.txt", False), ("missing.lua", False),
    ]
    return [request("plugin_check", path=p, tests=t) for p, t in checks]


def overlay():
    return [request("plugin_check", path="loose.lua"), request("get_editor_state")]


def command_plugin(root, cfg):
    cfg.mkdir(exist_ok=True, parents=True)
    plugin = root / "sample.lua"
    plugin.write_text((TEMPLATES / "agent.lua").read_text() + """
red.command { name = "Change", agent = true, result = "string",
    run = function(ctx) ctx.ui.message("must not run"); return "bad" end }
red.command { name = "Plain", run = function() end }
red.command {
    name = "Lineage", agent = true, result = "string", args = { column = "integer" },
    run = function(ctx, args)
        local function position(column) return { line = 1, character = column } end
        local function symbol(id, parent, depth, first, last)
            return {
                file = "file.lua", id = id, depth = depth, parent_id = parent,
                range = { start = position(first), ["end"] = position(last) },
            }
        end
        local symbols = red.array()
        symbols[1] = symbol("outer", nil, 0, 0, 10)
        symbols[2] = symbol("inner", "outer", 1, 2, 7)
        local ids = {}
        for i, item in ipairs(ctx.lsp.symbol_chain(symbols, position(args.column), "file.lua")) do
            ids[i] = item.id
        end
        return table.concat(ids, "/")
    end,
}
red.command { name = "NotGranted", agent = true, result = "string", run = function() return "hidden" end }
""")
    config = cfg / "config.toml"
    if not config.exists():
        config.write_text('[agent]\n')
    with config.open("a") as out:
        out.write('plugin_commands = ["sample/CountBuffers","sample/Change","sample/Plain","absent/Read","sample/Lineage"]\n')
        out.write(f'\n[plugins]\nsample = {json.dumps(str(plugin))}\n')


def commands():
    def call(command, owner="sample", **fields):
        return request("plugin_command", owner=owner, command=command, **fields)
    return [
        request("plugin_command"), call("CountBuffers"), call("CountBuffers", args={"dirty": True}),
        call("CountBuffers", args={"dirty": "true"}), call("CountBuffers", args={"typo": True}),
        call("Change"), call("Plain"), call("Read", "absent"), call("NotGranted"),
        call("CountBuffers", args=[]), request("plugin_command", command="CountBuffers"),
        request("plugin_command", args={}), call("Lineage"),
        call("Lineage", args={"column": 2}), call("Lineage", args={"column": 7}),
        call("Lineage", args={"column": 10}), request("get_editor_state"),
    ]


def help_requests():
    queries = [
        "red.ui.message", "ctx.editor.open_location", "editor.open_location",
        "search:highlighted", "events cursor", "file:external_change",
        "example command", "example unknown", "skill author", "skill missing",
        "configure a picker", "unknown", "a" * 129, "", "request completion", "OpenLocation",
        "skill use", "skill port", "skill red-plugin-author", "events agent:",
    ]
    return [*(request("plugin_help", query=q) for q in queries), request("plugin_help")]


class AgentPluginTest(AgentFixture):
    def test_help_uses_bundled_api_examples_and_guides(self):
        rows = self.ask(help_requests())
        self.assertEqual(rows[0]["signature"], "ui.message(message: string) -> nil")
        self.assertEqual(rows[0]["example"], rows[6]["source"])
        self.assertEqual(rows[1], rows[2])
        self.assertEqual(rows[2], rows[15])
        self.assertEqual(rows[3]["event"], "search:highlighted")
        self.assertIn("cursor:moved", rows[4])
        self.assertEqual(rows[5]["phase"], "handler")
        self.assertIn("unknown template", rows[7]["error"])
        self.assertIn("red-k1 plugin", rows[8]["guide"])
        self.assertEqual(rows[8], rows[18])
        self.assertIsNone(rows[9]["guide"])
        self.assertEqual(rows[12]["error"]["message"], "query too long")
        self.assertEqual(rows[-1]["error"]["code"], "invalid_argument")
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_checks_only_use_eligible_sources_in_an_isolated_worker(self):
        install_drafts(self.root)
        rows = self.ask(drafts())
        self.assertEqual(rows[0]["report"]["commands"][0]["name"], "SayHello")
        self.assertIn("no red.test declarations", rows[1]["diagnostic"])
        self.assertIn("bad.lua: syntax error", rows[2]["diagnostic"])
        self.assertEqual(rows[3]["revisions"], rows[4]["revisions"])
        self.assertEqual(rows[3]["revisions"], rows[5]["revisions"])
        self.assertEqual(set(rows[4]["revisions"]), {
            "bundle/init.lua", "bundle/tests/test.lua", "bundle/red-plugin.toml",
        })
        self.assertEqual(rows[4]["report"], {"passed": 1, "id": "demo", "tests": ["greets by name"]})
        self.assertEqual(rows[6]["error"]["code"], "sensitive_path")
        self.assertIn("symlink", rows[7]["error"]["message"])
        self.assertTrue(rows[8]["ok"])
        self.assertIn("stack traceback:", rows[9]["diagnostic"])
        self.assertNotIn("xpcall", rows[9]["diagnostic"])
        self.assertNotIn("should not run", str(rows))
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_plugin_checks_use_unsaved_contents_without_overwriting_the_source(self):
        install_drafts(self.root)
        before = (self.root / "loose.lua").read_bytes()
        self.editor.send(":edit loose.lua\r")
        self.editor.sees("SayHello")
        self.editor.send("i-- hi")
        self.editor.send("\x1b")
        self.editor.sees("-- hi")
        failed, state = self.ask(overlay())
        self.assertFalse(failed["ok"])
        self.assertIn("loose.lua:3:", failed["diagnostic"])
        self.assertIn("runtime error:", failed["diagnostic"])
        self.assertEqual(failed["revisions"]["loose.lua"], state["revision"])
        self.assertTrue(state["dirty"])
        self.assertEqual((self.root / "loose.lua").read_bytes(), before)


class GrantedCommandTest(AgentFixture):
    def configure(self):
        command_plugin(self.root, self.root / "config/red-k1")
        with (self.root / "sample.lua").open("a") as script:
            script.write('red.on("editor:ready", function(ctx) ctx.ui.message("Sample ready") end)\n')

    def test_agent_uses_loaded_source_and_refuses_ungranted_effects(self):
        self.editor.sees("Sample ready")
        (self.root / "sample.lua").write_text('error("must not re-read")')
        rows = self.ask(commands())
        self.assertEqual([r["command"] for r in rows[0]], ["CountBuffers", "Change", "Lineage"])
        self.assertEqual(rows[1]["generation"], rows[0][0]["generation"])
        self.assertEqual(rows[1]["result"], 1)
        self.assertEqual(rows[2]["result"], 0)
        self.assertEqual(rows[3]["error"]["code"], "invalid_argument")
        self.assertIn("unknown argument", rows[4]["error"]["message"])
        self.assertIn("cannot call Print", rows[5]["error"]["message"])
        self.assertIn("no agent declaration", rows[6]["error"]["message"])
        self.assertIn("not active", rows[7]["error"]["message"])
        self.assertIn("no user grant", rows[8]["error"]["message"])
        self.assertEqual(rows[12]["error"]["message"], "Lineage requires column (integer)")
        self.assertEqual([row["result"] for row in rows[13:16]], ["outer/inner", "outer", ""])
        self.assertNotIn("must not run", self.editor.screen)
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_filtered_snapshot_hides_sensitive_and_ignored_buffers(self):
        self.editor.sees("Sample ready")
        for name in ("hidden.txt", "notes.pem", "demo.txt"):
            self.editor.send(f":edit {name}\r")
            self.editor.sees(name)
        rows = self.ask(commands()[:3])
        self.assertEqual(rows[1]["result"], 1)
        self.assertEqual(rows[2]["result"], 0)
