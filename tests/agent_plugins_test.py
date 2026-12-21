"""Agent-facing Lua tools in a private Red process."""

from agent_tools_test import AgentFixture, request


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
