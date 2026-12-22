"""Consent, document boundaries and real JSON-RPC with a local stand-in."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

from terminal_test import Editor


MOCK = Path(__file__).with_name("copilot_fixture.py").resolve()


class CopilotTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-inline-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "repo"
        self.root.mkdir()
        self.source = self.root / "main.txt"
        self.source.write_bytes(b"text\n")
        self.log = self.root / "events.jsonl"
        self.cfg = self.root / "config/red-k1/config.toml"
        self.cfg.parent.mkdir(parents=True)

    def start(self, file=None, *options, mode="normal"):
        flags = [
            f"copilot.command={json.dumps(sys.executable)}",
            f"copilot.args={json.dumps([str(MOCK), str(self.log), mode])}",
            "copilot.debounce_ms=50", "lsp.enabled=false",
            "clipboard.enabled=false", "updates.mode=off", *options,
        ]
        args = [token for flag in flags for token in ("-c", flag)]
        e = Editor(self.root, [*args, file or self.source])
        self.addCleanup(e.close)
        e.sees("NORMAL")
        return e

    def records(self, method=None):
        if not self.log.exists():
            return []
        rows = self.log.read_text().split("\n")[:-1]
        return [msg for row in rows if (msg := json.loads(row)) and
                (method is None or msg.get("method") == method)]

    def expect(self, e, method, n=1):
        e.wait(lambda: len(self.records(method)) >= n)
        return self.records(method)[n - 1]["params"]

    def save_accepted(self, e):
        # A pending repaint of the accepted text may arrive first. Wait
        # until Escape leaves Insert before sending a colon command.
        e.send("\x1b", frame=False)
        e.sees("NORMAL")
        e.quit(":wq\r")

    def test_already_enabled_automatic_then_manual_acceptance(self):
        e = self.start(None, "copilot.enabled=true")
        self.assertFalse(self.log.exists())
        e.send("i🌿abc")
        request = self.expect(e, "textDocument/inlineCompletion")
        self.assertEqual(request["context"], {"triggerKind": 2})
        self.assertEqual(request["position"], {"line": 0, "character": 5})
        self.assertEqual(self.expect(e, "textDocument/didOpen")["textDocument"]["text"], "🌿abctext\n")
        self.assertEqual(self.expect(e, "workspace/didChangeConfiguration")["settings"],
                         {"telemetry": {"telemetryLevel": "off"}})
        self.assertEqual(self.expect(e, "textDocument/didShowCompletion")["item"]["providerData"],
                         {"marker": "fixture"})
        e.sees("Ctrl-L accept")
        e.sees("🌿abcsuggestedtext")
        self.assertIn("[+]", e.screen)
        self.assertEqual(self.source.read_bytes(), b"text\n")
        e.send("\x1b\\")
        request = self.expect(e, "textDocument/inlineCompletion", 2)
        self.assertEqual(request["context"]["triggerKind"], 1)
        self.expect(e, "textDocument/didShowCompletion", 2)
        e.send("\x0c")
        self.expect(e, "workspace/executeCommand")
        e.sees("🌿abcsuggestedtext")
        self.save_accepted(e)
        self.assertEqual(self.source.read_text(), "🌿abcsuggestedtext\n")
        self.assertEqual(len(self.records("textDocument/didOpen")), 1)

    def test_enable_persists_restart_reopens_and_disable_stops_worker(self):
        self.cfg.write_text('wrap=false\n[copilot]\nenabled = false # keep me\n')
        e = self.start()
        e.send(":Copilot\r")
        e.sees("Copilot: Disabled")
        e.send(":Copilot enable\r")
        e.sees("Copilot enabled")
        self.expect(e, "initialized")
        self.assertFalse(self.records("textDocument/didOpen"))
        e.send(":Copilot restart\r")
        self.expect(e, "initialized", 2)
        self.assertEqual(self.cfg.read_text(), 'wrap=false\n[copilot]\nenabled = true # keep me\n')
        e.quit()
        e = self.start()
        e.send("iX")
        self.expect(e, "textDocument/inlineCompletion")
        e.sees("Ctrl-L accept")
        e.send("\x1b")
        e.send("\x1b")
        e.send(":Copilot disable\r")
        e.sees("Copilot disabled")
        self.assertEqual(self.cfg.read_text(), 'wrap=false\n[copilot]\nenabled = false # keep me\n')
        e.quit()
        self.assertEqual(self.source.read_bytes(), b"text\n")

    def test_global_disable_and_invalid_rules_prevent_requests(self):
        for options in (("disable_ai=true",), ('copilot.excluded_patterns=["["]',),
                        ("copilot.max_file_bytes=2",)):
            with self.subTest(options=options):
                e = self.start(None, "copilot.enabled=true", *options)
                e.send("ix\x1b\\")
                e.sees("disabled" if options[0].startswith("disable") else "excluded")
                e.send("\x1b")
                e.quit()
                self.assertFalse(self.log.exists())

    def test_file_aliases_do_not_bypass_exclusions(self):
        secret = self.root / ".env.test"
        secret.write_text("placeholder\n")
        (self.root / ".env").symlink_to(self.source)
        (self.root / "alias.txt").symlink_to(secret)
        other = self.root.parent / "outside.txt"
        other.write_text("other\n")
        (self.root / "outside.txt").symlink_to(other)
        (self.root / "generated").mkdir()
        (self.root / "generated/safe.txt").write_text("generated\n")
        for path in (".env.test", ".env", "alias.txt", "outside.txt", "generated/safe.txt"):
            with self.subTest(path=path):
                e = self.start(path, "copilot.enabled=true", 'copilot.excluded_patterns=["generated/"]')
                e.send("ix\x1b\\")
                e.sees("excluded")
                e.send("\x1b")
                e.quit()
                self.assertFalse(self.log.exists())

    def test_server_cancellation_precedes_newer_text_and_late_result_is_ignored(self):
        e = self.start(None, "copilot.enabled=true", mode="delayed")
        e.send("iA")
        self.expect(e, "textDocument/inlineCompletion")
        e.send("B")
        self.expect(e, "$/cancelRequest")
        self.expect(e, "textDocument/inlineCompletion", 2)
        update = self.expect(e, "textDocument/didChange")["contentChanges"]
        self.assertEqual(update, [{"text": "ABtext\n"}])
        e.send("\x1b")
        e.sees("NORMAL")
        self.assertNotIn("stale", e.screen)
        e.quit(":wq\r")
        self.assertEqual(self.source.read_text(), "ABtext\n")

    def test_inline_preview_has_no_edit_until_tab_and_esc_dismisses(self):
        e = self.start(None, "copilot.enabled=true")
        e.send(":Copilot complete\r")
        e.sees("suggestedtext")
        self.assertIn("INSERT", e.screen)
        self.assertNotIn("[+]", e.screen)
        self.assertEqual(self.source.read_bytes(), b"text\n")
        e.send("\x1b")
        e.sees("NORMAL")
        self.assertNotIn("suggestedtext", e.screen)
        self.assertFalse(self.records("workspace/executeCommand"))
        e.send(":Copilot complete\r")
        e.sees("suggestedtext")
        e.send("\t")
        self.expect(e, "workspace/executeCommand")
        self.save_accepted(e)
        self.assertEqual(self.source.read_text(), "suggestedtext\n")

    def test_multiline_range_preserves_crlf_and_wide_text(self):
        self.source.write_bytes(b"tail\r\nlast\r\n")
        e = self.start(None, "copilot.enabled=true", mode="prefix")
        e.send("i🌿")
        self.expect(e, "textDocument/didShowCompletion")
        e.sees("🌿fix")
        e.sees("nexttail")
        e.sees("last")
        self.assertEqual(self.source.read_bytes(), b"tail\r\nlast\r\n")
        e.send("\x0c")
        self.save_accepted(e)
        self.assertEqual(self.source.read_bytes(), "🌿fix\r\nnexttail\r\nlast\r\n".encode())

    def test_replacement_must_keep_suffix_and_honor_insert_remap(self):
        self.source.write_text("call()\n")
        e = self.start(
            None, "copilot.enabled=true", "keys.insert.Ctrl-g=AcceptInlineCompletion",
            "keys.insert.Tab=DismissInlineCompletion", mode="suffix",
        )
        e.send("5l")
        e.send(":Copilot complete\r")
        e.sees("call(arg)")
        e.send("\t")
        e.wait(lambda: "call(arg)" not in e.screen)
        self.assertFalse(self.records("workspace/executeCommand"))
        e.send("\x1b\\")
        e.sees("call(arg)")
        e.send("\x07")
        self.expect(e, "workspace/executeCommand")
        self.save_accepted(e)
        self.assertEqual(self.source.read_text(), "call(arg)\n")

    def test_unrecognized_provider_commands_are_never_executed(self):
        e = self.start(None, "copilot.enabled=true", mode="bad")
        e.send(":Copilot complete\r")
        e.sees("suggestedtext")
        e.send("\x0c")
        self.save_accepted(e)
        self.assertEqual(self.source.read_text(), "suggestedtext\n")
        self.assertFalse(self.records("workspace/executeCommand"))

    def test_signin_needs_consent_and_does_not_sync_text(self):
        e = self.start()
        e.send(":Copilot signin\r")
        e.sees("Enable GitHub Copilot?")
        e.send("\r")
        e.wait(lambda: "Enable GitHub Copilot?" not in e.screen)
        self.assertFalse(self.log.exists())
        self.assertFalse(self.cfg.exists())
        e.send(":Copilot signin\r")
        e.sees("Enable GitHub Copilot?")
        e.send("\x1b[D\r")
        e.sees("FAKE-1234")
        self.assertFalse(self.records("workspace/executeCommand"))
        e.send("\x1b")
        e.wait(lambda: "FAKE-1234" not in e.screen)
        e.send(":Copilot signin\r")
        e.sees("FAKE-1234")
        e.send("\r")
        e.sees("Copilot signed in")
        self.assertEqual(
            self.expect(e, "workspace/executeCommand")["command"],
            "github.copilot.finishDeviceFlow",
        )
        e.send(":Copilot signout\r")
        self.expect(e, "signOut")
        e.quit()
        self.assertIn("enabled = true", self.cfg.read_text())
        self.assertFalse(self.records("textDocument/didOpen"))
        for path in (self.cfg.parent / "preferences.json", self.cfg, self.cfg.parent / "red.log"):
            self.assertNotIn("FAKE-1234", path.read_text())

    def test_invalid_device_flow_never_executes_unrecognized_commands(self):
        e = self.start(None, "copilot.enabled=true", mode="bad")
        e.send(":Copilot signin\r")
        e.sees("Invalid device authorization response")
        e.send("y")
        self.expect(e, "signIn", 2)
        e.sees("Invalid device authorization response")
        self.assertFalse(self.records("workspace/executeCommand"))
        e.send("\x1b")
        e.quit()

    def test_available_hint_is_shown_once_without_starting_the_server(self):
        e = self.start()
        e.sees("GitHub Copilot is available")
        self.assertFalse(self.log.exists())
        e.quit()
        path = self.cfg.parent / "preferences.json"
        self.assertTrue(json.loads(path.read_text())["copilot_setup_hint_seen"])
        e = self.start()
        e.send("iX")
        e.send("\x1b")
        e.quit()
        self.assertNotIn(b"GitHub Copilot is available", e.raw)
        self.assertFalse(self.log.exists())

    def test_global_ai_disable_prevents_consent_and_launch(self):
        e = self.start(None, "disable_ai=true")
        for operation in ("enable", "signin", "complete"):
            e.send(f":Copilot {operation}\r")
            e.sees("Copilot is disabled by disable_ai")
        e.send("\x1b")
        e.quit()
        self.assertFalse(self.cfg.exists())
        self.assertFalse(self.log.exists())
        self.assertFalse(json.loads((self.cfg.parent / "preferences.json").read_text())["copilot_setup_hint_seen"])

    def test_requests_keep_ids_and_payloads_and_decline_external_side_effects(self):
        e = self.start(mode="prompts")
        e.send(":Copilot enable\r")
        e.sees("Question first")
        e.sees("1. One")
        e.sees("2. Two")
        e.send("\x1b[B\r")
        e.sees("Question 41")
        e.send("\x1b")
        e.sees("NORMAL")

        def answers():
            return {v["id"]: v["result"] for v in self.records() if "result" in v}

        e.wait(lambda: "first" in answers() and 41 in answers())
        result = answers()
        self.assertEqual(result["first"], {"title": "Two", "extra": 2})
        self.assertIsNone(result[41])
        self.assertFalse(result["open"]["success"])
        self.assertFalse(result["edit"]["applied"])
        self.assertEqual(result["settings"], ["off", None, {"telemetry": {"telemetryLevel": "off"}}])
        self.assertFalse(self.records("textDocument/didOpen"))
        e.quit()
        self.assertEqual(self.source.read_text(), "text\n")
