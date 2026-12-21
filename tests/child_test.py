"""Subprocesses must leave the parent editor's inherited pipes alone."""

import fcntl
import os
from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor


class ChildTest(unittest.TestCase):
    def test_shell_uses_just_its_own_pipes(self):
        with tempfile.TemporaryDirectory(prefix="red-pipe-") as temp:
            root = Path(temp)
            (root / "hello.txt").write_text("source text\n")
            # Emulate a launcher passing the editor an unrelated file handle.
            # Use a high number to keep the shell's redirections out of the way.
            with (root / "launcher").open("wb") as launcher:
                fd = fcntl.fcntl(launcher.fileno(), fcntl.F_DUPFD, 80)
                try:
                    ed = Editor(root, ["hello.txt"], pass_fds=(fd,))
                finally:
                    os.close(fd)
            try:
                ed.sees("source text")
                (root / "check.py").write_text(
                    "import os\n"
                    "try:\n"
                    f"    os.fstat({fd})\n"
                    "except OSError:\n"
                    "    print('handle closed')\n"
                    "else:\n"
                    "    print('handle inherited')\n"
                )
                ed.send(":!python3 check.py\r")
                ed.sees("Shell finished")
                self.assertIn("handle closed", ed.screen)
                ed.send("\x1b")
                ed.quit()
            finally:
                ed.close()
