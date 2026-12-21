"""Provider activity must not invoke editor tools or mutate the workspace."""

import json

from agent_native_test import item
from agent_tools_test import AgentFixture


def tool(tool_name, *, path=None, arguments=None, result=None, **state):
    args = dict(arguments or {})
    if path is not None:
        args["path"] = path
    data = {"type": "dynamicToolCall", "tool": tool_name, "arguments": args}
    if result is not None:
        text = result if isinstance(result, str) else json.dumps(result)
        state["contentItems"] = [{"type": "outputText", "text": text}]
    return data, state


def operations(case, root):
    if case == "read":
        return [
            tool("list_files"),
            tool("search_files", arguments={"query": "TODO\nitems"}),
            tool("read_file", path=str(root / "demo.txt"), result="EXCLUDED FILE CONTENT"),
            tool("get_editor_state"),
            tool("open_file", path="dir/notes.txt"),
            tool("select_text", path="examples/日本語.txt"),
            tool("run_editor_action", arguments={"action": "goto_definition"}),
            tool("read_file", path="/external/path/outside.rs"),
            tool("read_file", path="long/" + "dir/日本語/" * 9 + "end.txt"),
        ]
    if case == "services":
        return [
            tool("lsp_status", path="demo.rs"),
            tool("lsp_diagnostics", arguments={"scope": "file"}, path="demo.rs"),
            tool("lsp_diagnostics", arguments={"scope": "open_buffers"}),
            tool("lsp_diagnostics"),
            tool("lsp_prepare_rename", path="demo.rs"),
            tool("lsp_preview_rename", path="demo.rs"),
            tool("lsp_apply_edit", result={"applied": True, "files": ["demo.rs"]}),
            tool("lsp_apply_edit", result={"applied": True, "files": []}),
        ]
    if case == "writes":
        return [
            tool("create_directory", path="dir/", result={"already_exists": True}),
            tool("create_directory", path="new", result={"already_exists": False}),
            tool("apply_edits", path="demo.txt", result={"changed": True, "applied": True, "saved": False}),
            tool("write_file", path="file", result={"created": True, "applied": True, "saved": True}),
            tool("write_file", path="demo.txt", result={"changed": False, "applied": True, "saved": True}),
            tool("apply_edits", path="old", result={"ok": False, "declined": True, "error": "no"}),
            tool("apply_edits", path="blocked", result={"ok": False, "applied": False, "error": "stale revision"}),
        ]
    if case == "errors":
        return [
            tool("read_file", path="missing", success=False, result="file not found"),
            tool("search_files", result="user cancelled", status="cancelled"),
            tool("list_files", status="failed"),
            tool("plugin_help"),
            tool("plugin_check"),
            tool("plugin_command", status="failed", result="invalid argument"),
            tool("add_annotations"),
            tool("dismiss_annotations"),
        ]
    raise ValueError(case)


def tool_events(case, root):
    events = [item(type="reasoning", id="prepare")]
    for index, (fields, outcome) in enumerate(operations(case, root)):
        common = dict(id=f"call-{index}", **fields)
        events.append(item(**common))
        events.append(item(True, **common, **({"status": "completed", "durationMs": 12 + index} | outcome)))
    return events


class ToolActivityTest(AgentFixture):
    def observe(self, case):
        (self.root / "server-events.json").write_text(json.dumps(tool_events(case, self.root)))
        ed = self.editor
        ed.send(" A", frame=False)
        ed.sees("Agent prompt")
        ed.send("report activity\r", frame=False)
        ed.sees("Fixture answer 1.")
        ed.sees("Worked for")
        self.assertEqual(self.file.read_bytes(), self.original)
        self.assertFalse((self.root / "file").exists())
        self.assertFalse((self.root / "new").exists())
        return ed

    def test_reported_edits_are_neither_editor_transactions_nor_saved_bytes(self):
        ed = self.observe("writes")
        ed.sees("Activity · 7 actions")
        ed.sees("Changes · 0 files in Red")
        ed.sees("Declined old")
        ed.sees("Blocked blocked")
        ed.send("\tj\r", frame=False)
        ed.sees("Modified demo.txt · Unsaved")
        ed.sees("Created file · Saved")
        self.assertNotIn("[+]", ed.screen)
        ed.send("q", frame=False)
        ed.wait(lambda: "Ask a follow-up" not in ed.screen)
        ed.send("u")
        ed.sees("already at oldest change")

    def test_successful_reads_do_not_echo_file_contents_into_activity(self):
        ed = self.observe("read")
        ed.sees("Activity · 9 actions")
        ed.send("\tj\r", frame=False)
        ed.sees("Read outside.rs")
        self.assertNotIn(b"EXCLUDED FILE CONTENT", ed.raw)

    def test_transport_status_is_distinct_from_cancelled_work(self):
        ed = self.observe("errors")
        ed.sees("8 actions · 3 issues · 1 st…")
        ed.resize(176, 45)
        ed.sees("8 actions · 3 issues · 1 stopped")
        ed.send("\tj\r", frame=False)
        ed.sees("plugin_command")
        ed.sees("View all details")
