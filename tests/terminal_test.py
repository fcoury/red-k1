"""Integration tests for the editor process. Uses only temporary files and PTYs."""

import fcntl
import json
import os
import pty
import re
import select
import signal
import struct
import subprocess
import tempfile
import termios
import time
import unittest
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.getenv("RED_K1_BINARY", ROOT / "bin/red-k1")).resolve()
FRAME = b"\x1b[?2026l"
SGR = re.compile(rb"\x1b\[[\d;]*m")
POSITION = re.compile(rb"\x1b\[(\d+);(\d+)H")


# The default editor palette draws its Normal-mode caret in the text grid.
# The second pair includes contrast-adjusted carets over the active match.
CURSOR_PAPER = re.compile(
    rb"\x1b\[[\d;]*48;2;(?:229;72;77|217;58;64|230;83;87|215;58;64)m"
)


def visible_columns(text):
    width = 0
    joining = False
    for ch in text:
        if ch == "\u200d":
            joining = True
            continue
        if unicodedata.combining(ch) or ch == "\ufe0f" or "🏻" <= ch <= "🏿":
            continue
        if not joining:
            width += 2 if unicodedata.east_asian_width(ch) in "FW" else 1
        joining = False
    return width


def existing_user(root):
    # Most fixtures start at the editing surface. First-run tests exercise
    # both panels and the actual persistence of a fresh user's decisions.
    cfg = root / "config/red-k1"
    cfg.mkdir(parents=True, exist_ok=True)
    prefs = cfg / "preferences.json"
    if not prefs.exists():
        prefs.write_text('{"welcome_completed":true,"last_seen_version":"0.1.0"}\n')


class Editor:
    """Read successive frames and retain rows that did not change."""

    def __init__(self, root, args, env=None, *, fresh=False, binary=BINARY, pass_fds=()):
        if not fresh and "--attach" not in args:
            existing_user(root)
        self.master, self.slave = pty.openpty()
        self.before = termios.tcgetattr(self.slave)
        self.resize(96, 26)
        self.env = {
            "HOME": str(root),
            "XDG_CONFIG_HOME": str(root / "config"),
            "XDG_STATE_HOME": str(root / "state"),
            "TERM": "xterm-256color",
            "COLORTERM": "truecolor",
            "PATH": "/usr/bin:/bin",
            **(env or {}),
        }
        self.proc = subprocess.Popen(
            [str(binary), *args],
            stdin=self.slave,
            stdout=self.slave,
            stderr=self.slave,
            cwd=root,
            env=self.env,
            pass_fds=pass_fds,
            start_new_session=True,
        )
        self.pending = b""
        self.raw = b""
        self.lines = {}
        self.ansi_rows = {}
        self.cursor = None
        self.native_cursor = None
        self.blocks = {}
        self.frames = 0

    def resize(self, cols, rows):
        fcntl.ioctl(
            self.slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0)
        )
        self.cols, self.rows = cols, rows
        if hasattr(self, "proc"):
            self.proc.send_signal(signal.SIGWINCH)

    def pump(self, duration=0.015):
        if not select.select([self.master], [], [], duration)[0]:
            return
        data = os.read(self.master, 65536)
        self.raw = (self.raw + data)[-131072:]
        self.pending += data
        while FRAME in self.pending:
            frame, self.pending = self.pending.split(FRAME, 1)
            self.frames += 1
            self.native_cursor = None
            positions = list(POSITION.finditer(frame))
            for i, m in enumerate(positions):
                y, x = map(int, m.groups())
                stop = positions[i + 1].start() if i + 1 < len(positions) else len(frame)
                rest = frame[m.end() : stop]
                if rest.startswith(b"\x1b[?25h"):
                    self.native_cursor = (x, y)
                elif x == 1:
                    self.ansi_rows[y] = rest
                    self.blocks.pop(y, None)
                    for block in CURSOR_PAPER.finditer(rest):
                        # Markdown keyboard labels can share the caret paper.
                        # A cursor covers exactly one grapheme, never a word.
                        glyph = rest[block.end():].split(b"\x1b", 1)[0].decode()
                        if len(glyph) > 1 and glyph.isascii():
                            continue
                        prefix = SGR.sub(b"", rest[:block.start()]).removeprefix(b"\x1b[2K")
                        self.blocks[y] = 1 + visible_columns(prefix.decode())
                    line = (
                        SGR.sub(b"", rest).removeprefix(b"\x1b[2K").split(b"\x1b", 1)[0]
                    )
                    self.lines[y] = line.decode("utf-8", errors="strict").rstrip()
            cells = [(x, y) for y, x in self.blocks.items() if y <= self.rows]
            self.cursor = self.native_cursor or (cells[-1] if cells else None)

    @property
    def screen(self):
        return "\n".join(self.lines.get(i, "") for i in range(1, self.rows + 1))

    def pump_for(self, duration):
        """Keep reading complete frames while a real-time UI delay elapses."""
        end = time.monotonic() + duration
        while (remaining := end - time.monotonic()) > 0:
            self.pump(remaining)

    def wait(self, condition, timeout=4):
        stop = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > stop:
                raise AssertionError(
                    f"Timed out (exit {self.proc.poll()})\n{self.screen}\n{self.raw[-200:]!r}"
                )
            self.pump()

    def send(self, data, *, frame=True):
        count = self.frames
        os.write(self.master, data.encode() if isinstance(data, str) else data)
        if frame:
            self.wait(lambda: self.frames > count or self.proc.poll() is not None)

    def sees(self, s):
        self.wait(lambda: s in self.screen)

    def saved(self, path):
        """Check the whole file notice, including its clipped form on a narrow screen."""
        self.wait(lambda: self.lines.get(self.rows, "").startswith('✓ "'))
        data = path.read_bytes()
        count = data.count(b"\n") + int(bool(data) and not data.endswith(b"\n"))
        name = json.dumps(str(path.resolve()), ensure_ascii=False)
        expected = f"✓ {name} {count}L, {len(data)}B written"
        if visible_columns(expected) > self.cols:
            while visible_columns(expected) >= self.cols:
                expected = expected[:-1]
            expected += "…"
        assert self.lines[self.rows] == expected, (self.lines[self.rows], expected)

    def focused_panel_text(self, text):
        # The first selectable character follows the Markdown marker.
        # Content and focus can arrive in different frames.
        def on_text():
            if self.native_cursor is None:
                return False
            x, y = self.native_cursor
            row = self.lines.get(y, "")
            return text in row and x == visible_columns(row[:row.index(text)]) + 1

        self.wait(on_text)

    def dismiss_panel(self, title):
        self.focused_panel_text(title)
        self.send("q", frame=False)
        self.wait(lambda: title not in self.screen and self.cursor is not None)

    def quit(self, command=":qa!\r"):
        self.send(command, frame=False)
        self.wait(lambda: self.proc.poll() is not None)
        self.pump(0)
        assert self.proc.returncode == 0, self.proc.returncode
        assert b"\x1b[?1049l" in self.raw
        self.check_modes()

    def check_modes(self):
        select.select([self.slave], [], [], 0)
        assert termios.tcgetattr(self.slave) == self.before

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(timeout=3)
        os.close(self.master)
        os.close(self.slave)


class EditorTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-k1-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / "sample.txt"
        self.file.write_bytes(b"initial\n")

    def start(self, *args, env=None):
        e = Editor(self.root, args or ["sample.txt"], env)
        self.addCleanup(e.close)
        e.wait(lambda: e.frames > 0)
        return e

    def test_locked_and_existing_files(self):
        e = self.start()
        e.send("iK1 ")
        e.send("\x1b")
        with self.file.open("r+") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            e.send(":wq\r")
            e.sees("locked")
            self.assertEqual(self.file.read_bytes(), b"initial\n")
        other = self.root / "other"
        other.write_bytes(b"untouched")
        e.send(":w other\r")
        e.sees("already exists")
        self.assertEqual(other.read_bytes(), b"untouched")
        e.quit(":wq\r")
        self.assertEqual(self.file.read_bytes(), b"K1 initial\n")

    def test_links_and_permissions(self):
        self.file.chmod(0o640)
        os.link(self.file, self.root / "hard")
        (self.root / "sym").symlink_to(self.file)
        e = self.start("sym")
        e.send("iK1 ")
        e.send("\x1b")
        e.quit(":wq\r")
        self.assertTrue((self.root / "sym").is_symlink())
        self.assertEqual((self.root / "hard").read_bytes(), b"K1 initial\n")
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o640)

    def test_reload_undo_and_deletion(self):
        e = self.start()
        self.file.write_bytes(b"external\n")
        e.sees("external")
        self.assertNotIn("Reloaded", e.screen)
        e.send("u")
        e.sees("initial")
        e.sees("[+]")
        e.send("\x12")
        self.file.unlink()
        e.sees("[DELETED]")
        e.sees("external")
        e.send(":w\r")
        e.sees("changed on disk")
        self.assertFalse(self.file.exists())
        e.quit()

    def test_read_only_state_dir_blocks_destructive_write(self):
        (self.root / "state").write_text("directory unavailable")
        e = self.start()
        e.send("iK1 ")
        e.send("\x1b")
        e.send(":wq\r")
        e.sees("Recovery")
        self.assertEqual(self.file.read_bytes(), b"initial\n")
        self.assertIsNone(e.proc.poll())
        e.quit()

    def test_crash_recovery_and_diverged_disk(self):
        e = self.start()
        e.send("i🟢 ")
        e.send("\x1b")

        def records():
            return list((self.root / "state/red-k1").glob("*.rk"))

        e.wait(records)
        checkpoint = records()[0]
        self.assertEqual(checkpoint.stat().st_mode & 0o777, 0o600)
        e.proc.kill()
        e.proc.wait(timeout=2)
        self.file.write_bytes(b"external\n")
        second = self.start("--recover", checkpoint.name)
        second.sees("🟢 initial")
        second.sees("[No Name]")
        second.send(":w\r")
        second.sees("No file name")
        second.quit(":wq restored.txt\r")
        self.assertEqual(self.file.read_bytes(), b"external\n")
        self.assertEqual((self.root / "restored.txt").read_text(), "🟢 initial\n")
        self.assertFalse(checkpoint.exists())

    def test_termination_recovers_last_keystroke(self):
        e = self.start()
        e.send("iwork ")
        e.proc.terminate()
        e.wait(lambda: e.proc.poll() is not None)
        e.check_modes()
        records = (
            subprocess.check_output([BINARY, "--list-recovery"], env=e.env)
            .decode()
            .splitlines()
        )
        self.assertEqual(len(records), 1)
        e = self.start("--recover", records[0])
        e.sees("work initial")
        e.quit(":wq\r")
        self.assertEqual(self.file.read_text(), "work initial\n")

    def test_suspend_and_resume(self):
        e = self.start()
        e.send("\x1a", frame=False)
        e.wait(lambda: b"\x1b[?1049l" in e.raw)
        time.sleep(0.05)
        e.check_modes()
        e.proc.send_signal(signal.SIGCONT)
        e.wait(lambda: e.raw.count(b"\x1b[?1049h") == 2)
        e.quit()

    def test_block_cursor_and_hardware_cursor_switch_with_focus_and_mode(self):
        self.file.write_text("alpha\n")
        e = self.start()
        self.assertIsNone(e.native_cursor)
        self.assertEqual(e.cursor, (5, 2))
        e.send("\x17")
        self.assertEqual(e.native_cursor, (5, 2))
        self.assertIn(b"\x1b[4 q", e.raw)
        e.send("v")
        self.assertIsNone(e.native_cursor)
        self.assertEqual(e.cursor, (53, 2))
        e.send("i")
        self.assertEqual(e.native_cursor, (53, 2))
        self.assertIn(b"\x1b]12;#e5484d\x1b\\", e.raw)
        self.assertIn(b"\x1b[6 q", e.raw)
        e.send("\x1b[O")
        self.assertIsNone(e.native_cursor)
        e.send("\x1b[I")
        self.assertEqual(e.native_cursor, (53, 2))
        e.send("\x1b")
        e.quit()
        self.assertIn(b"\x1b]112\x1b\\", e.raw)

    def test_escape_sequences_and_resize(self):
        self.file.write_text("界xx\né🧑🏽‍💻y\n")
        e = self.start()
        self.assertIn(b"38;2;", e.raw)
        e.send(b"\x1b[", frame=False)
        e.send(b"B")
        e.send("l")
        e.sees("2:2")
        for cols, rows in ((21, 4), (130, 35)):
            prev = e.frames
            e.resize(cols, rows)
            e.wait(lambda: e.frames > prev)
            self.assertTrue(1 <= e.cursor[0] <= cols and 1 <= e.cursor[1] <= rows)
        e.send("x")
        e.quit(":wq\r")
        self.assertEqual(self.file.read_text(), "界xx\néy\n")

    def test_quit_bang_keeps_hidden_unsaved_buffers(self):
        e = self.start()
        e.send("iother ")
        e.send("\x1b")
        e.send(":enew\r:q!\r")
        e.sees("Other buffers have unsaved")
        e.send(":bp\r")
        e.sees("other initial")
        e.quit(":wq\r")
        self.assertEqual(self.file.read_bytes(), b"other initial\n")

    def test_malformed_utf8_is_not_opened(self):
        self.file.write_bytes(b"\xff\xff")
        result = subprocess.run([BINARY, self.file], capture_output=True, timeout=3)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"UTF-8", result.stderr)
        self.assertEqual(self.file.read_bytes(), b"\xff\xff")


if __name__ == "__main__":
    unittest.main(verbosity=2)
