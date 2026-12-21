"""Recovery displays saved requests without resubmitting anything."""

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from terminal_test import BINARY, Editor
from parity.inline_recovery import snapshot


class InlineHistoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-inline-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.data = snapshot(self.root)
        self.history = self.data["inline_history"]
        self.source = self.root / "import.json"
        self.export = self.root / "export.json"

    def start(self, *options):
        self.source.write_text(json.dumps(self.data))
        ed = Editor(
            self.root,
            ["-c", "disable_ai=true", "-c", "lsp.enabled=false", *options, "--import-red", self.source],
        )
        self.addCleanup(ed.close)
        ed.sees("NORMAL")
        return ed

    def test_inline_prompt_recalls_only_this_workspace_and_restores_unsent_input(self):
        self.history["conversations"][0]["cwd"] = str(self.root / "other")
        ed = self.start("-c", "disable_ai=false", "-c", 'agent.command="no-live-provider"')
        ed.send(" iunsent draft")
        ed.sees("> unsent draft")
        for key, expected in [
            ("\x10", "Give an example"),
            ("\x10", "Explain this name"),
            ("\x10", "Explain this name"),
            ("\x0e", "Give an example"),
            ("\x0e", "unsent draft"),
        ]:
            ed.send(key)
            ed.sees("> " + expected)
        ed.send("\x1b")
        ed.sees("Unsent inline prompt")
        ed.send("d")
        ed.sees("NORMAL")
        ed.quit()

    def test_pending_turn_is_cancelled_and_unknown_metadata_survives(self):
        turn = self.history["conversations"][1]["turns"][1]
        turn.update(state="pending", result=None, answer="", future={"key": "unchanged"})
        ed = self.start()
        original = self.source.read_bytes()
        ed.send(" H")
        ed.sees("cancelled")
        ed.send("q:InlineHistoryExport export.json\r")
        ed.sees("exported inline history")
        report = json.loads(self.export.read_text())
        recovered = report["conversations"][1]["turns"][1]
        self.assertEqual(recovered["state"], "cancelled")
        self.assertIn("editor stopped", recovered["error"])
        self.assertEqual(recovered["future"], turn["future"])
        self.assertEqual(self.export.stat().st_mode & 0o777, 0o600)
        ed.quit()
        self.assertEqual(self.source.read_bytes(), original)

    def test_opt_out_skips_restore_and_the_next_snapshot(self):
        ed = self.start("-c", "persist_inline_history=false")
        ed.send(" H")
        ed.sees("No inline conversations")
        ed.send("q:SessionSave private\r")
        ed.sees("Saved workspace")
        ed.quit()
        data = json.loads((self.root / "state/red-k1/workspace-private.json").read_text())
        self.assertEqual(data["inline_history"], {"conversations": [], "sources": {}})
        self.assertNotIn("A red coat", json.dumps(data))

    def test_forgetting_is_confirmed_and_releases_only_unused_sources(self):
        for i, group in enumerate(self.history["conversations"]):
            text = f"source {i}"
            key = hashlib.sha256(text.encode()).hexdigest()
            self.history["sources"][key] = text
            group["turns"][0]["comment_source_ids"] = [key]
        ed = self.start()
        ed.send(" HD")
        ed.sees("forget conversation")
        ed.send("n")
        ed.sees("Give an example")
        ed.send("Dy")
        ed.wait(lambda: "Give an example" not in ed.screen)
        ed.sees("Review the name")
        ed.send("q:InlineHistoryExport export.json\r")
        ed.sees("exported inline history")
        report = json.loads(self.export.read_text())
        self.assertEqual([g["id"] for g in report["conversations"]], ["archived"])
        self.assertEqual(list(report["sources"].values()), ["source 0"])
        ed.quit()

    def test_export_never_follows_existing_symlink(self):
        ed = self.start()
        target = self.root / "notes.txt"
        target.write_text("original")
        self.export.symlink_to(target)
        ed.send(":InlineHistoryExport export.json\r")
        ed.sees("could not export")
        ed.quit()
        self.assertEqual(target.read_text(), "original")
        self.assertTrue(self.export.is_symlink())
        self.assertFalse(list(self.root.glob(".red-history-*")))

    def test_invalid_history_fails_without_writing_the_import(self):
        turn = self.history["conversations"][1]["turns"][0]
        for field, value, message in [
            ("request_id", "id-0", "duplicate inline history request"),
            ("answer", "x" * 65537, "exceeds its limits"),
            ("comment_source_ids", ["unknown"], "missing inline history source"),
        ]:
            with self.subTest(field=field):
                next_turn = {**turn, field: value}
                self.history["conversations"][1]["turns"][0] = next_turn
                encoded = json.dumps(self.data)
                self.source.write_text(encoded)
                proc = subprocess.run(
                    [BINARY, "--import-red", self.source], cwd=self.root, capture_output=True,
                    text=True, timeout=6, env={"HOME": str(self.root), "PATH": "/usr/bin:/bin"},
                )
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn(message, proc.stderr)
                self.assertEqual(self.source.read_text(), encoded)
