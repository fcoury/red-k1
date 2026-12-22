"""First-launch choices must never replace an existing file or execute a tool."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from terminal_test import BINARY, Editor, ROOT


class FirstRunTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-start-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "config/red-k1"
        self.prefs = self.home / "preferences.json"
        self.source = self.root / "demo.txt"
        self.source.write_text("untouched\n")

    def start(self, *options):
        args = ["-c", "updates.mode=off", "-c", "fetch_release_notes=false"]
        for flag in options:
            args.extend(["-c", flag])
        editor = Editor(self.root, [*args, "demo.txt"], fresh=True)
        self.addCleanup(editor.close)
        editor.wait(lambda: editor.frames > 0)
        return editor

    def state(self):
        return json.loads(self.prefs.read_text())

    def test_welcome_waits_for_a_decision_and_leaves_the_document_alone(self):
        e = self.start("show_whats_new=false")
        e.sees("WELCOME TO RED")
        e.sees("Take the guided tour")
        e.sees("An agent that knows your editor")
        self.assertFalse(self.prefs.exists())
        self.assertTrue((self.home / "red.log").is_file())
        e.send("\t")
        e.send("\r")
        e.sees("What’s new in Red")
        self.assertFalse(self.prefs.exists())
        e.send("q")
        e.sees("Take the guided tour")
        e.send("\x1b")
        self.assertTrue(self.state()["welcome_completed"])
        self.assertFalse((self.home / "config.toml").exists())
        e.sees("untouched")
        e.quit()
        e = self.start("show_whats_new=false")
        self.assertNotIn("WELCOME TO RED", e.screen)
        e.send("ihello ")
        e.send("\x1b")
        e.quit(":wq\r")
        self.assertEqual(self.source.read_text(), "hello untouched\n")

    def test_create_config_only_on_request_and_never_overwrite(self):
        e = self.start()
        path = self.home / "config.toml"
        self.assertFalse(path.exists())
        e.send("c")
        e.sees("starter config")
        template = path.read_text()
        self.assertTrue(template.startswith("# Red user config.\n"))
        uncommented = [s.removeprefix("# ") for s in template.splitlines()[5:]]
        self.assertEqual(uncommented, (ROOT / "runtime/default_config.toml").read_text().splitlines())
        self.assertFalse(self.prefs.exists())
        path.write_text("scrolloff=19\n")
        e.send("c")
        self.assertEqual(path.read_text(), "scrolloff=19\n")
        e.send("q")
        e.quit()
        self.assertEqual(self.source.read_text(), "untouched\n")

    def test_preferences_keep_unrelated_content_and_a_bad_file_is_not_rewritten(self):
        self.home.mkdir(parents=True)
        old = {"last_seen_version": "0.1.0", "plugin_storage": {"draft": "kept"}}
        self.prefs.write_text(json.dumps(old))
        e = self.start()
        self.assertNotIn("WELCOME TO RED", e.screen)
        e.send(":welcome\r")
        e.sees("WELCOME TO RED")
        e.send("q")
        self.assertEqual(self.state()["plugin_storage"], old["plugin_storage"])
        e.quit()
        self.prefs.write_text("{ incomplete")
        e = self.start("show_whats_new=false")
        e.send(":welcome\r")
        e.send("q")
        e.quit()
        self.assertEqual(self.prefs.read_text(), "{ incomplete")

    def test_existing_user_sees_the_current_notes_once(self):
        self.home.mkdir(parents=True)
        (self.home / "config.toml").write_text("show_whats_new=true\n")
        e = self.start()
        e.sees("RELEASE NOTES")
        self.assertEqual(self.state()["last_seen_version"], "0.1.0")
        e.send("\x1b")
        e.quit()
        e = self.start()
        self.assertNotIn("RELEASE NOTES", e.screen)
        e.send(":whats-new\r")
        e.sees("RELEASE NOTES")
        e.send("q")
        e.quit()

    def test_resume_without_a_snapshot_prepares_the_config_directory(self):
        result = subprocess.run(
            [BINARY, "--resume"],
            cwd=self.root,
            env={
                "PATH": "/usr/bin:/bin",
                "XDG_CONFIG_HOME": str(self.root / "config"),
                "HOME": str(self.root),
            },
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue((self.home / "red.log").is_file())
        self.assertFalse((self.home / "config.toml").exists())

    def test_guided_default_distinguishes_file_history_from_an_undo_action(self):
        e = self.start("show_whats_new=false", "keys.normal.x=Undo", "keys.normal.F6=Undo")
        e.sees("Take the guided tour")
        e.send("t")
        e.sees("Editing that feels familiar")
        e.send("iZ")
        e.sees("Z// Welcome to Red.")
        e.send("\x1b")
        e.sees("undo your practice edit")
        e.send(":undo\r")
        e.sees('unknown command "undo"')
        e.sees("Z// Welcome to Red.")
        e.send("x")
        e.wait(lambda: "Z// Welcome to Red." not in e.screen)
        progress = self.state()["tutorial_progress"]
        self.assertEqual((progress["lesson_index"], progress["phase"]), (0, 3))
        e.send("\x1b[17~")
        e.sees("Discover every command")
        self.assertEqual(self.state()["tutorial_progress"]["lesson_index"], 1)
        e.send(":tutorial quit\r")
        e.sees("untouched")
        e.quit()
        self.assertEqual(self.source.read_bytes(), b"untouched\n")

    def test_guided_tour_exercises_every_lesson_and_restores_unsaved_work(self):
        e = self.start("show_whats_new=false", "tutorial_auto_advance=true")
        e.send("q")
        e.send("iwork ")
        e.send("\x1b")
        e.send(":vsplit\r")
        e.send(":tutorial\r")
        e.sees("Editing that feels familiar")
        e.send("iZ")
        e.send("\x1b")
        e.sees("undo your practice edit")
        e.send("u")
        e.sees("Discover every command")
        for keys, title, instruction in [
            (" ?", "Commands", "open the fuzzy file picker"),
            ("\x10", "Find Files", "search the project"),
            (" g", "Search project", "Code intelligence"),
        ]:
            e.send(keys)
            e.sees(title)
            e.send("\x1b")
            e.sees(instruction)
        e.sees("Code intelligence")
        e.send("i")
        e.send("\x00")
        e.sees("Git without leaving Red")
        e.send("\x1b")
        e.send(" G")
        e.sees("GIT · SAFE PRACTICE DIFF")
        e.send("\x1b")
        e.send(" A")
        e.sees("AGENT · SAFE PRACTICE")
        e.send("a")
        e.sees("prices.iter().copied().sum()")
        e.sees("Make Red yours")
        e.send(" t")
        e.sees("Themes")
        e.send("\x1b")
        e.sees("Red tour complete")
        e.sees("work untouched")
        self.assertEqual(e.screen.count("work untouched"), 2)
        self.assertEqual(
            self.state()["tutorial_progress"],
            dict(curriculum_version=1, track="guided", lesson_index=7, phase=0, completed=True),
        )
        self.assertEqual(self.source.read_text(), "untouched\n")
        e.send(":only\r")
        e.send("u")
        # A split or resize frame can arrive before the undo. The old
        # line already contains "untouched", so wait for the exact row.
        e.wait(lambda: "  1 untouched" in e.lines.values())
        self.assertNotIn("work untouched", e.screen)
        self.assertNotIn("[+]", e.screen)
        e.quit()

    def test_quick_tour_resumes_in_a_new_process_and_honors_mappings(self):
        e = self.start("show_whats_new=false", "keys.normal.z=CommandPalette")
        e.send("i")
        e.sees("Press z to open the command palette")
        e.send("z")
        e.sees("Commands")
        e.send("\x1b")
        e.send("\x10")
        e.sees("Find Files")
        e.send("\x1b")
        # A job can paint its results before the terminal delivers Esc.
        # Wait for the coach, so the next command cannot enter the filter.
        e.sees("search the project")
        e.send(":tutorial quit\r")
        e.sees("untouched")
        e.quit()
        saved = self.state()["tutorial_progress"]
        self.assertEqual((saved["track"], saved["lesson_index"], saved["phase"]), ("quick", 1, 1))
        e = self.start("show_whats_new=false")
        e.send(":welcome\r")
        e.sees("Resume tour")
        e.send("r")
        e.sees("search the project")
        e.send(" g")
        e.sees("Search project")
        e.send("\x1b")
        e.sees("An agent that knows your editor")
        e.send(" A")
        e.sees("AGENT · SAFE PRACTICE")
        e.send("r")
        e.sees("Red tour complete")
        self.assertTrue(self.state()["tutorial_progress"]["completed"])
        e.quit()
        self.assertEqual(self.source.read_text(), "untouched\n")

    def test_practice_rejects_project_writes_and_provider_launches(self):
        tool = self.root / "blocked"
        tool.write_text("#!/bin/sh\ntouch invoked\n")
        tool.chmod(0o755)
        e = self.start("agent.command=" + json.dumps(str(tool)))
        e.send("t")
        e.send("iBAD")
        e.send("\x1b")
        for cmd in (":w! demo.txt\r", ":saveas new.txt\r", ":!touch invoked\r"):
            e.send(cmd)
            e.sees("Practice only")
        e.send(" A")
        e.sees("SAFE PRACTICE")
        e.send("r")
        e.send(":tutorial exit\r")
        e.sees("untouched")
        e.quit()
        self.assertEqual(self.source.read_text(), "untouched\n")
        self.assertFalse((self.root / "invoked").exists())
        self.assertFalse((self.root / "new.txt").exists())

    def test_small_windows_resize_without_leaking_welcome_keys(self):
        e = self.start()
        e.resize(38, 14)
        e.sees("Esc Edit")
        e.send("x")
        e.resize(108, 32)
        e.sees("Take the guided tour")
        e.send("q")
        e.sees("untouched")
        e.quit()

    def test_offline_completion_borrows_words_from_another_document(self):
        (self.root / "second.txt").write_text("undone_universe\n")
        self.home.mkdir(parents=True)
        (self.home / "config.toml").write_text("show_whats_new=false\n[lsp]\nenabled=false\n")
        e = self.start()
        e.send(":e second.txt\r")
        e.send(":b #\r")
        e.send("A und")
        e.send("\x00")
        e.sees("undone_universe")
        e.send("\r")
        e.send("\x1b")
        e.quit(":wq\r")
        self.assertEqual(self.source.read_text(), "untouched undone_universe\n")
