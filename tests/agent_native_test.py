"""Provider messages for the native approval and activity trials."""

import json
import time

from agent_tools_test import AgentFixture


def command(ident=11, **overrides):
    args = {"itemId": "run", "command": 'check "a b" && echo 雪', "cwd": "/work", "kind": "command"}
    return {"id": ident, "method": "item/commandExecution/requestApproval", "params": args | overrides}


def patch(ident="patch-1", **overrides):
    return {"id": ident, "method": "item/fileChange/requestApproval", "params": {"itemId": "patch"} | overrides}


def changes(text="+updated\n-\tplate\n"):
    return [
        {"kind": {"type": "update", "move_path": "renamed file"}, "path": "demo.txt", "diff": text},
        {"kind": {"type": "add"}, "path": "new.txt", "diff": "+line\n"},
    ]


def item(complete=False, **fields):
    return {"method": "item/completed" if complete else "item/started", "params": {"item": fields}}


def ask(event):
    return [event, {"wait_for": event["id"]}]


def sequence(case):
    if case in ("bad", "restricted"):
        messages = [
            command(101, kind="network"), command(102, availableDecisions=["acceptForSession", "decline"]),
            command(103, cwd=None), command(104, turnId="retired"), command(105, threadId="elsewhere"),
            command(106, command=None), command(107, command="x" * 16_384),
            command(108, itemId=None), command(109, command=""), command(110, reason="bad\u202e"),
            patch(111), patch(112, itemId="other"),
            {"id": 113, "method": "item/permissions/requestApproval", "params": {"permissions": {"network": {}}}},
            {"id": 114, "method": "unknown/tool/request"},
        ]
        if case == "restricted":
            messages.extend([command(115), patch(116)])
        return [entry for msg in messages for entry in ask(msg)]
    if case == "queued":
        return [command(), {"barrier": "another"}, command("queued", itemId="other", command="another"),
                {"wait_for": 11}, {"wait_for": "queued"}]
    if case == "resolved":
        return [
            command(), {"barrier": "withdraw"},
            {"method": "serverRequest/resolved", "params": {"requestId": 11}},
            *ask(command("new", command="replacement", itemId="next")),
        ]
    if case == "repeat":
        return [*ask(command()), *ask(command("again", reason="repeat once"))]
    if case in ("patch", "scroll", "updated", "invalid_patch", "long_patch"):
        entries = changes("".join(f"+line {i}\n" for i in range(35))) if case == "scroll" else changes()
        if case == "invalid_patch":
            entries[-1]["kind"]["type"] = "unknown"
        if case == "long_patch":
            entries[-1]["diff"] = "+" * 16_384
        start = item(type="fileChange", id="patch", changes=entries)
        done = item(True, type="fileChange", id="patch", status="completed", changes=entries)
        request = patch(grantRoot="/work", reason="test changes")
        if case == "updated":
            return [
                start, request, {"barrier": "withdraw"},
                {"method": "item/fileChange/patchUpdated", "params": {"itemId": "patch", "changes": changes("+edited")}},
                {"wait_for": request["id"]}, *ask(patch("new")), done,
            ]
        return [start, *ask(request), done]
    if case in ("running", "failed", "cancelled"):
        cmd = dict(type="commandExecution", id="run", command="fixture --check")
        status = "declined" if case == "cancelled" else "completed"
        output = {"method": "item/commandExecution/outputDelta", "params": {"itemId": "run", "delta": "text\n"}}
        return [
            item(**cmd), *ask(command(command=cmd["command"])), output,
            item(True, **cmd, status=status, exitCode=1 if case == "failed" else 0),
        ]
    if case == "details":
        return ask(command(command="test\n\t\u001b[2J\\a", cwd="/work tree", environmentId="one",
                           networkApprovalContext={"host": "local"}, additionalPermissions={"temp": True},
                           reason="a\nb"))
    return ask(command())


def replies(root):
    log = root / "conversation.events"
    if not log.exists():
        return []
    return [data for line in log.read_bytes().split(b"\n")[:-1]
            if line and ("result" in (data := json.loads(line)) or "error" in data)]


class NativeApprovalTest(AgentFixture):
    native = True

    def begin(self, case):
        (self.root / "server-events.json").write_text(json.dumps(sequence(case)))
        ed = self.editor
        ed.send(" A", frame=False)
        ed.sees("Agent prompt")
        ed.send("local permission\r", frame=False)
        ed.sees("Trust this workspace?")
        time.sleep(0.42)
        ed.send("\t\r", frame=False)
        return ed

    def check_results(self, *decisions):
        self.editor.sees("Fixture answer 1.")
        self.assertEqual(replies(self.root), [
            {"id": ident, "result": {"decision": answer}} for ident, answer in decisions
        ])
        self.assertEqual(self.file.read_bytes(), self.original)
        self.assertFalse((self.root / "new.txt").exists())

    def test_only_explicit_choice_approves_once(self):
        ed = self.begin("repeat")
        ed.sees("Allow once")
        ed.send("\t\r", frame=False)
        time.sleep(0.43)
        self.assertFalse(replies(self.root))
        ed.send("\x1b[200~\t\r\x1b[201~u", frame=False)
        time.sleep(0.12)
        self.assertFalse(replies(self.root))
        ed.send("\t\r", frame=False)
        ed.sees("repeat once")
        time.sleep(0.42)
        ed.send("\r", frame=False)
        self.check_results((11, "accept"), ("again", "decline"))

    def test_resolved_request_withdraws_the_current_selection(self):
        ed = self.begin("resolved")
        ed.sees("Agent approval")
        time.sleep(0.42)
        ed.send("\t")
        (self.root / "withdraw").touch()
        ed.sees("replacement")
        self.assertFalse(replies(self.root))
        time.sleep(0.42)
        ed.send("\r", frame=False)
        self.check_results(("new", "decline"))

    def test_changed_patch_requires_another_decision(self):
        ed = self.begin("updated")
        ed.sees("+updated")
        ed.sees(r"-\tplate")
        time.sleep(0.42)
        ed.send("\t")
        (self.root / "withdraw").touch()
        ed.sees("+edited")
        self.assertNotIn("+updated", ed.screen)
        time.sleep(0.42)
        ed.send("\r", frame=False)
        self.check_results(("patch-1", "decline"), ("new", "decline"))

    def test_grant_removed_between_display_and_confirmation(self):
        ed = self.begin("allow")
        ed.sees("Allow once")
        prefs = self.root / "config/red-k1/preferences.json"
        data = json.loads(prefs.read_text())
        data["native_codex_workspaces"] = []
        prefs.write_text(json.dumps(data))
        time.sleep(0.42)
        ed.send("\t\r", frame=False)
        self.check_results((11, "decline"))

    def test_queued_dialog_has_its_own_arming_delay_and_default(self):
        ed = self.begin("queued")
        ed.sees("Allow once")
        (self.root / "another").touch()
        time.sleep(0.42)
        ed.send("\t\r", frame=False)
        ed.sees("another")
        ed.send("\t\r", frame=False)
        time.sleep(0.42)
        ed.send("\r", frame=False)
        self.check_results((11, "accept"), ("queued", "decline"))

    def test_malformed_or_stale_requests_do_not_prompt(self):
        ed = self.begin("bad")
        ed.sees("Fixture answer 1.")
        results = replies(self.root)
        self.assertEqual(len(results), 14)
        self.assertTrue(all(row["result"] == {"decision": "decline"} for row in results[:12]))
        self.assertEqual(results[12]["result"], {"permissions": {}, "scope": "turn", "strictAutoReview": True})
        self.assertEqual(results[13]["error"]["code"], -32601)
        self.assertNotIn(b"Allow once", ed.raw)
