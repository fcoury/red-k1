"""Directory buffers keep path identity separate from writable file contents."""

import json
from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor


class DirectoryBufferTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="rk-folder-", dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "project"
        self.folder = self.root / "folder"
        self.folder.mkdir(parents=True)
        (self.folder / "two\nlines.txt").write_bytes(b"real contents\n")
        (self.folder / "two\\nlines.txt").write_bytes(b"literal backslash\n")

    def start(self, *args):
        e = Editor(self.home, ["--root", "project", *args])
        self.addCleanup(e.close)
        return e

    def test_each_escaped_row_opens_the_original_file(self):
        e = self.start("folder")
        e.sees("ITEMS 2")
        self.assertEqual(e.lines[7], r" two\nlines.txt")
        self.assertEqual(e.lines[8], r" two\\nlines.txt")
        e.send("jj\r", frame=False)
        e.sees("real contents")
        e.send("\x0f", frame=False)
        e.wait(lambda: "DIRECTORY" in e.screen and e.cursor == (2, 7))
        e.send("j\r", frame=False)
        e.sees("literal backslash")
        e.quit()

    def test_refresh_and_reopen_rebuild_rows_and_keep_directory_read_only(self):
        e = self.start("folder")
        e.sees("ITEMS 2")
        (self.folder / "added.txt").write_text("added\n")
        e.send("R", frame=False)
        e.sees("ITEMS 3")
        e.send("jj:SessionSave folders\r", frame=False)
        e.sees("Saved workspace")
        e.quit()
        file = self.home / "state/red-k1/workspace-folders.json"
        original = file.read_bytes()
        saved, = json.loads(original)["buffers"]
        self.assertIsNone(saved["path"])
        self.assertEqual(saved["directory"], str(self.folder))
        self.assertFalse(saved["dirty"])
        (self.folder / "changed.txt").write_text("changed\n")
        again = self.start("--session", "folders")
        again.sees("ITEMS 4")
        again.sees("changed.txt")
        again.send(":w! other.txt\r", frame=False)
        again.sees("Directory buffers are read-only")
        again.quit()
        self.assertEqual(file.read_bytes(), original)
        self.assertFalse((self.root / "other.txt").exists())

    def test_untrusted_directory_metadata_cannot_redirect_or_discard_a_draft(self):
        (self.home / "outside").mkdir()
        (self.home / "outside/keep-private.txt").touch()
        (self.root / "alias").symlink_to(self.home / "outside", target_is_directory=True)
        for path, dirty in [(self.root / "alias", False), (self.home / "outside", False), (self.folder, True)]:
            with self.subTest(path=path):
                snapshot = json.loads(Path(__file__).with_name("schema2-navigation.json").read_bytes())
                snapshot["cwd"] = str(self.root)
                snapshot["panels"] = {"panels": [], "focused": None}
                snapshot["buffers"][0].update(
                    path=None, directory=str(path), saved_contents="original\n" if dirty else "my draft\n",
                    contents="my draft\n", disk_contents=None, dirty=dirty, undo_history=None,
                )
                source = self.home / "supplied.json"
                source.write_text(json.dumps(snapshot))
                e = self.start("--import-red", source)
                e.sees("my draft")
                e.sees("recovered without a disk path")
                self.assertNotIn("keep-private.txt", e.screen)
                self.assertNotIn("DIRECTORY", e.screen)
                e.quit()

    def test_opt_in_tree_still_uses_the_folder_as_root(self):
        e = self.start("-c", "k1_file_tree=true", "folder")
        e.sees("↵ open")
        self.assertNotIn("DIRECTORY", e.screen)
        e.send("\x1b", frame=False)
        e.wait(lambda: e.cursor is not None)
        e.quit()
