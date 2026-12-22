"""Protocol 5, live reconnect, dirty owner shutdown and a real attached TUI."""

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path

from terminal_test import BINARY, Editor, existing_user


class DetachTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="rk", dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = {
            "HOME": str(self.root),
            "XDG_STATE_HOME": str(self.root / "state"),
            "XDG_CONFIG_HOME": str(self.root / "config"),
            "PATH": "/usr/bin:/bin",
        }
        self.run = self.root / "state/red-k1/run"
        self.file = self.root / "main.txt"
        self.file.write_bytes(b"abc\n")

    def owner(self):
        existing_user(self.root)
        proc = subprocess.Popen(
            [BINARY, "--serve", "test", self.file], cwd=self.root, env=self.env
        )

        def cleanup():
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=4)

        self.addCleanup(cleanup)
        for _ in range(300):
            if (self.run / "test.pid").is_file():
                break
            time.sleep(0.01)
        self.token = (self.run / "test.token").read_text()
        self.assertEqual(len(self.token), 64)
        return proc

    def connect(self, sock=None, **options):
        if sock is None:
            sock = socket.socket(socket.AF_UNIX)
        self.addCleanup(sock.close)
        sock.settimeout(3)
        sock.connect(str(self.run / "test.sock"))
        stream = sock.makefile("rwb")
        self.addCleanup(stream.close)
        msg = {
            "type": "connect",
            "columns": 80,
            "rows": 24,
            "protocol_version": 5,
            "reconnect_token": self.token,
            **options,
        }
        return stream, self.exchange(stream, msg)

    def exchange(self, stream, msg):
        stream.write(json.dumps(msg).encode() + b"\n")
        stream.flush()
        return json.loads(stream.readline())

    def key(self, stream, key, n, **options):
        code = {"character": key} if len(key) == 1 else key
        return self.exchange(
            stream,
            {
                "type": "input",
                "sequence": n,
                "event": {"kind": "key", "code": code, "modifiers": []},
                **options,
            },
        )

    def pending_cut(self):
        cfg = self.root / "config/red-k1/config.toml"
        cfg.parent.mkdir(parents=True)
        cfg.write_text('editing_model="helix"\nclipboard.backend="osc52"\n')
        self.owner()
        client = socket.socket(socket.AF_UNIX)
        stream, hello = self.connect(client)
        self.assertEqual(hello["type"], "connected")
        self.key(stream, '"', 1)
        self.key(stream, "+", 2)
        caps = {"primary": "unavailable", "system_write_only": True}
        request = self.key(stream, "d", 3, clipboard=caps)
        self.assertEqual(request, {"type": "register_write", "target": "system", "base64": "YQ=="})
        return stream, client

    def verify_unapplied_cut(self):
        deadline = time.monotonic() + 4
        while True:
            stream, msg = self.connect()
            if msg["type"] == "connected":
                break
            self.assertIn("attached", msg["message"])
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.01)
        rows = [row["text"] for row in msg["render"]["lines"]]
        self.assertTrue(any("1 abc" in row for row in rows))
        self.assertFalse(any("[+]" in row for row in rows))
        answer = self.key(stream, "u", 4)
        self.assertTrue(any("already at oldest change" in row["text"] for row in answer["delta"]["lines"]))
        self.assertEqual(self.file.read_bytes(), b"abc\n")
        self.assertEqual(self.exchange(stream, {"type": "stop"})["type"], "stopped")

    def test_lost_client_cannot_finish_a_cut_after_reattach(self):
        _, client = self.pending_cut()
        client.shutdown(socket.SHUT_RDWR)
        self.verify_unapplied_cut()

    def test_unexpected_write_payload_does_not_confirm_a_cut(self):
        stream, _ = self.pending_cut()
        result = self.exchange(stream, {"type": "clipboard_read_result", "result": {"Ok": "unexpected"}})
        self.assertEqual(result["type"], "error")
        self.verify_unapplied_cut()

    def test_timed_out_clipboard_write_does_not_edit(self):
        stream, client = self.pending_cut()
        # The owner permits up to three seconds for a provider response.
        client.settimeout(6)
        self.assertEqual(json.loads(stream.readline())["type"], "error")
        self.verify_unapplied_cut()

    @contextmanager
    def reference_listener(self, owner_pid):
        directory = self.root / "config/red/run"
        directory.mkdir(parents=True, mode=0o700)
        token = directory / "ref.2.token"
        token.write_text("a" * 36)
        token.chmod(0o600)
        pid = directory / "ref.2.pid"
        pid.write_text(str(owner_pid))
        pid.chmod(0o600)
        endpoint = directory / "ref.2.sock"
        with socket.socket(socket.AF_UNIX) as sock:
            sock.bind(str(endpoint))
            endpoint.chmod(0o600)
            sock.listen()
            sock.settimeout(2)
            yield sock, token

    def test_idle_client_rejects_clipboard_requests_outside_input(self):
        with self.reference_listener(os.getpid()) as (listener, _):
            editor = Editor(self.root, ["--attach", "ref.2"])
            self.addCleanup(editor.close)
            with listener.accept()[0] as peer, peer.makefile("rwb") as stream:
                peer.settimeout(2)
                self.assertEqual(json.loads(stream.readline())["type"], "connect")
                # A private PTY using OSC 52 never touches a system clipboard.
                stream.write(b'{"type":"connected","protocol_version":5,"clipboard":{"enabled":true,'
                             b'"backend":"osc52"},"render":{"lines":[]}}\n')
                stream.flush()
                self.assertEqual(json.loads(stream.readline()), {"type": "heartbeat"})
                stream.write(b'{"type":"clipboard_read"}\n')
                stream.flush()
                editor.wait(lambda: editor.proc.poll() is not None)
                self.assertNotEqual(editor.proc.returncode, 0)
                self.assertEqual(stream.readline(), b"")
                self.assertNotIn(b"\x1b]52;", editor.raw)

    def test_idle_client_polls_rust_owner_for_background_changes(self):
        with self.reference_listener(os.getpid()) as (listener, _):
            editor = Editor(self.root, ["--attach", "ref.2"])
            self.addCleanup(editor.close)
            with listener.accept()[0] as peer, peer.makefile("rwb") as stream:
                peer.settimeout(1.5)
                hello = json.loads(stream.readline())
                self.assertEqual(hello["type"], "connect")
                stream.write(b'{"type":"connected","protocol_version":5,"render":{"lines":[]}}\n')
                stream.flush()
                # No input or resize should be necessary to reveal the reply.
                self.assertEqual(json.loads(stream.readline()), {"type": "heartbeat"})
                stream.write(b'{"type":"render","sequence":0,"delta":{"lines":[{"row":0,"text":"completion ready"}]}}\n')
                stream.flush()
                editor.sees("completion ready")
                stream.write(b'{"type":"stopped"}\n')
                stream.flush()
                editor.wait(lambda: editor.proc.poll() is not None)
                self.assertEqual(editor.proc.returncode, 0)

    def test_eof_without_shutdown_confirmation_fails_even_after_a_save_notice(self):
        with self.reference_listener(os.getpid()) as (listener, _):
            editor = Editor(self.root, ["--attach", "ref.2"])
            self.addCleanup(editor.close)
            with listener.accept()[0] as peer, peer.makefile("rwb") as stream:
                peer.settimeout(3)
                self.assertEqual(json.loads(stream.readline())["type"], "connect")
                stream.write(b'{"type":"connected","protocol_version":5,'
                             b'"render":{"lines":[{"row":0,"text":"17B written"}]}}\n')
                stream.flush()
                editor.sees("17B written")
            editor.wait(lambda: editor.proc.poll() is not None)
            editor.pump(0)
            self.assertEqual(editor.proc.returncode, 1)
            self.assertIn(b"Session connection closed", editor.raw)
            editor.check_modes()

    def test_foreign_owner_pid_is_checked_before_authentication(self):
        with self.reference_listener(999999999) as (sock, token):
            result = subprocess.run(
                [BINARY, "--stop", "ref.2"],
                cwd=self.root,
                env=self.env,
                timeout=3,
                capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"PID mismatch", result.stderr)
            with sock.accept()[0] as peer:
                peer.settimeout(2)
                self.assertEqual(peer.recv(1), b"")
        self.assertTrue(token.exists())

    def test_wire_reports_logical_cursor_even_when_the_native_caret_is_hidden(self):
        self.owner()
        stream, state = self.connect(focused=True)
        render = state["render"]
        self.assertEqual(render["cursor"], [4, 1])
        self.assertIsNone(render["cursor_state"]["position"])
        self.assertEqual(render["cursor_state"]["shape"], "default")
        color = {"Rgb": {"r": 229, "g": 72, "b": 77}}
        self.assertEqual(render["cursor_state"]["color"], color)
        self.assertTrue(any(
            item["style"]["bg"] == color and item["text"] == "a"
            for row in render["lines"] for item in row["spans"]
        ))
        active = self.key(stream, "i", 1)["delta"]
        self.assertEqual(active["cursor_state"]["position"], [4, 1])
        self.assertEqual(active["cursor_state"]["shape"], "steady_bar")
        self.assertEqual(active["cursor_state"]["color"], color)
        self.exchange(stream, {"type": "detach"})

    def test_authentication_size_and_lease(self):
        p = self.owner()
        for kwargs in (
            {"reconnect_token": "bad"},
            {"protocol_version": 4},
            {"columns": 4096, "rows": 5},
        ):
            self.assertEqual(self.connect(**kwargs)[1]["type"], "error")
        s, first = self.connect()
        self.assertEqual(first["type"], "connected")
        self.assertEqual(len(first["render"]["lines"]), 24)
        self.assertIn("Rgb", first["render"]["lines"][0]["spans"][0]["style"]["fg"])
        self.assertEqual(self.connect()[1]["type"], "error")
        self.assertEqual(self.exchange(s, {"type": "heartbeat"})["delta"]["lines"], [])
        self.assertEqual(self.key(s, "i", 7)["sequence"], 7)
        self.assertEqual(self.key(s, "X", 8)["type"], "render")
        self.assertEqual(self.exchange(s, {"type": "detach"})["type"], "detached")
        s, again = self.connect()
        self.assertIn("Xabc", again["render"]["lines"][1]["text"])
        self.assertEqual(self.exchange(s, {"type": "stop"})["type"], "stopped")
        self.assertEqual(p.wait(timeout=4), 0)
        self.assertEqual(self.file.read_bytes(), b"abc\n")
        self.assertEqual(len(list((self.root / "state/red-k1").glob("*.rk"))), 1)
        self.assertFalse((self.run / "test.token").exists())

    def test_named_workspace_restores_layout_and_draft(self):
        other = self.root / "other"
        other.write_text("another\n")
        e = Editor(self.root, ["main.txt"])
        self.addCleanup(e.close)
        e.sees("NORMAL")
        e.send("iK1 ")
        e.send("\x1b")
        e.send(":vsplit other\r:SessionSave work\r")
        e.sees("Saved workspace")
        e.quit()
        saved = self.root / "state/red-k1/workspace-work.json"
        self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
        e = Editor(self.root, ["--session", "work"])
        self.addCleanup(e.close)
        e.sees("Restored 2 buffers and 2 windows")
        e.sees("K1 abc")
        e.sees("another")
        # Only the active buffer has a status line. Switch to the draft
        # and verify its dirty flag before writing either buffer.
        e.wait(lambda: "other" in e.lines.get(e.rows - 1, ""))
        self.assertNotIn("[+]", e.lines[e.rows - 1])
        self.assertEqual(self.file.read_bytes(), b"abc\n")
        e.send("\x17w")
        e.wait(lambda: "main.txt" in e.lines.get(e.rows - 1, "") and "[+]" in e.lines[e.rows - 1])
        e.quit(":wqa\r")
        self.assertEqual(self.file.read_bytes(), b"K1 abc\n")

    def test_large_workspace_keeps_the_last_split_and_restores_its_draft(self):
        files = [self.root / f"sheet-{i:03}.txt" for i in range(260)]
        for path in files:
            path.write_text(path.name + "\n")
        e = Editor(self.root, [p.name for p in files])
        self.addCleanup(e.close)
        e.sees(files[0].name)
        e.send(f":vsplit {files[-1].name}\r")
        e.sees(files[-1].name)
        e.send("iDraft ")
        e.send("\x1b")
        e.send(":SessionSave many\r")
        e.sees("Saved workspace")
        e.quit()
        path = self.root / "state/red-k1/workspace-many.json"
        before = path.read_bytes()
        data = json.loads(before)
        self.assertEqual([b["path"] for b in data["buffers"]], [str(p) for p in files])
        self.assertTrue(data["buffers"][-1]["dirty"])
        self.assertEqual(data["window_layout"]["root"]["right"]["buffer_index"], len(files) - 1)
        for options in (["--session", "many"], ["--resume"]):
            ed = Editor(self.root, options)
            self.addCleanup(ed.close)
            ed.sees("Draft sheet-259.txt")
            ed.sees("sheet-000.txt")
            ed.send("u")
            ed.wait(lambda: "Draft " not in ed.screen and "sheet-259.txt" in ed.screen)
            ed.send("\x12")
            ed.sees("Draft sheet-259.txt")
            ed.quit()
            self.assertEqual(path.read_bytes(), before)

        # An ordinary project launch uses disk contents. Drop a file in
        # the middle so both the table size and the last pane index change.
        key = hashlib.sha256(bytes(self.root)).hexdigest()
        project = self.root / "state/red-k1/workspace-sessions" / key
        project.mkdir(parents=True, mode=0o700, exist_ok=True)
        (project / "latest.json").write_bytes(before)
        (project / "latest.json").chmod(0o600)
        files[125].unlink()
        ed = Editor(self.root, [])
        self.addCleanup(ed.close)
        ed.sees("Restored 259 buffers and 2 windows")
        ed.sees("sheet-259.txt")
        self.assertNotIn("Draft ", ed.screen)
        ed.quit(":qa\r")
        latest = json.loads((project / "latest.json").read_bytes())
        self.assertEqual(len(latest["buffers"]), 259)
        self.assertEqual(latest["window_layout"]["root"]["right"]["buffer_index"], 258)
        self.assertEqual(files[-1].read_bytes(), b"sheet-259.txt\n")
        self.assertEqual(path.read_bytes(), before)

    def test_explicit_schema2_import_never_changes_the_snapshot(self):
        path = self.root / "legacy.json"
        doc = json.loads(Path(__file__).with_name("schema2.json").read_text())
        doc.update(cwd=str(self.root))
        doc["buffers"][0].update(path=str(self.file), contents="restored\n", dirty=True)
        self.file.write_bytes(b"red\n")
        original = json.dumps(doc)
        path.write_text(original)
        e = Editor(self.root, ["--import-red", path.name])
        self.addCleanup(e.close)
        e.sees("2 windows")
        e.sees("restored")
        e.quit(":wqa\r")
        self.assertEqual(self.file.read_bytes(), b"restored\n")
        self.assertEqual(path.read_text(), original)
        e = Editor(self.root, ["--import-red", path.name])
        self.addCleanup(e.close)
        e.sees("[No Name]")
        e.sees("without a disk path")
        e.quit()

    def test_automatic_snapshot_recovers_a_dirty_owner_and_rotates_generations(self):
        proc = self.owner()
        stream, _ = self.connect()
        self.key(stream, "i", 1)
        self.key(stream, "雪", 2)
        self.exchange(stream, {"type": "stop"})
        self.assertEqual(proc.wait(timeout=5), 0)
        sessions = self.root / "state/red-k1/sessions"
        (latest,) = list(sessions.glob("editor-*/latest.json"))
        self.assertEqual(latest.stat().st_mode & 0o777, 0o600)
        original = latest.read_bytes()
        self.assertEqual(json.loads(original)["buffers"][0]["contents"], "雪abc\n")
        e = Editor(self.root, ["--resume"])
        self.addCleanup(e.close)
        e.sees("雪abc")
        e.send("u")
        e.wait(lambda: "雪abc" not in e.screen)
        e.send("\x12")
        e.sees("雪abc")
        e.quit(":wq\r")
        self.assertEqual(self.file.read_text(), "雪abc\n")
        self.assertEqual(latest.with_name("previous.json").read_bytes(), original)
        self.assertFalse(json.loads(latest.read_bytes())["buffers"][0]["dirty"])

    def test_resume_prefers_a_dirty_previous_generation_and_preserves_other_stores(
        self,
    ):
        project = self.root / "project"
        project.mkdir()
        target = project / "demo.txt"
        target.write_text("red\n")
        root = self.root / "config/red/sessions"
        old = root / "editor-1"
        latest = root / "editor-2"
        old.mkdir(parents=True)
        latest.mkdir()
        doc = json.loads(Path(__file__).with_name("schema2.json").read_text())
        doc.update(cwd=str(project), saved_at_ms=20)
        doc["buffers"][0]["path"] = str(target)
        (latest / "latest.json").write_text(json.dumps(doc))
        doc.update(saved_at_ms=10)
        doc["buffers"][0].update(dirty=True, contents="draft\n")
        (old / "previous.json").write_text(json.dumps(doc))
        (old / "latest.json").write_text('{"version":3,"unknown":true}')
        expected = {p: p.read_bytes() for p in root.rglob("*.json")}
        e = Editor(self.root, ["--resume"])
        self.addCleanup(e.close)
        e.wait(lambda: any(line.count("draft") == 2 and "│" in line for line in e.lines.values()))
        e.sees("[1/2]")
        e.quit(":wqa\r")
        self.assertEqual(target.read_text(), "draft\n")
        self.assertEqual(expected, {p: p.read_bytes() for p in root.rglob("*.json")})

    def test_resume_requires_a_valid_snapshot_and_no_other_target(self):
        for args, status in [
            ([], 1),
            (["main.txt"], 2),
            (["--root", "."], 2),
            (["--detach"], 2),
        ]:
            result = subprocess.run(
                [BINARY, "--resume", *args],
                env=self.env,
                cwd=self.root,
                timeout=3,
                capture_output=True,
            )
            self.assertEqual(result.returncode, status)

    def test_project_skips_plugin_scratch_but_keeps_surrounding_user_buffers(self):
        (self.root / "draft.lua").write_text("""
local red = require("red")
red.command {name="Draft", run=function(ctx)
    ctx.buffers.scratch("temporary.txt", "plugin draft", {})
end}
""")
        e = Editor(self.root, ["-c", "k1_plugin_commands=true"])
        self.addCleanup(e.close)
        e.sees("NORMAL")
        e.send("iuser draft")
        e.send("\x1b")
        e.send(":vs\r")
        e.send(":PluginLoad draft.lua\r")
        e.sees("Loaded draft")
        e.send(":Draft\r")
        e.sees("plugin draft")
        e.send(":sp main.txt\r")
        e.sees("abc")
        e.send("lmz")
        e.quit(":qa\r")
        restored = Editor(self.root, [])
        self.addCleanup(restored.close)
        restored.sees("Restored 2 buffers and 2 windows")
        restored.sees("user draft")
        restored.sees("abc")
        self.assertNotIn("plugin draft", restored.screen)
        restored.send("0`z")
        restored.sees("1:2")
        restored.quit()
        self.assertFalse((self.root / "temporary.txt").exists())
        self.assertEqual(self.file.read_bytes(), b"abc\n")

    def test_project_reopens_disk_and_scratch_and_skips_deleted_files(self):
        file2 = self.root / "later.txt"
        file2.write_text("later\n")
        e = Editor(self.root, [])
        self.addCleanup(e.close)
        e.sees("NORMAL")
        e.send("iunsaved note")
        e.send("\x1b")
        e.send(":vsplit main.txt\r")
        e.sees("abc")
        e.send(":split later.txt\r")
        e.sees("later")
        e.quit(":qa\r")
        self.file.write_text("changed on disk\n")
        file2.unlink()
        restored = Editor(self.root, [])
        self.addCleanup(restored.close)
        restored.sees("Restored 2 buffers and 2 windows")
        restored.sees("unsaved note")
        restored.sees("changed on disk")
        self.assertNotIn("later.txt", restored.screen)
        restored.quit()
        self.assertFalse(file2.exists())

    def test_busy_workspace_opens_independently_and_cannot_replace_layout(self):
        main = Editor(self.root, [])
        self.addCleanup(main.close)
        main.sees("NORMAL")
        main.send(":e main.txt\r")
        main.sees("abc")
        secondary = Editor(self.root, [])
        self.addCleanup(secondary.close)
        secondary.sees("[No Name]")
        secondary.send("iother draft")
        secondary.send("\x1b")
        secondary.send(":q\r")
        secondary.sees("Workspace is open in another editor")
        secondary.sees("other draft")
        secondary.quit()
        main.quit(":q\r")
        restored = Editor(self.root, [])
        self.addCleanup(restored.close)
        restored.sees("abc")
        self.assertNotIn("other draft", restored.screen)
        restored.quit()

    def test_workspace_uses_red_path_key_without_writing_to_its_store(self):
        key = hashlib.sha256(bytes(self.root)).hexdigest()
        directory = self.root / "config/red/workspace-sessions" / key
        directory.mkdir(parents=True)
        source = directory / "latest.json"
        data = json.loads(Path(__file__).with_name("schema2.json").read_text())
        data.update(cwd=str(self.root))
        data["buffers"][0].update(path=str(self.file))
        original = json.dumps(data)
        source.write_text(original)
        e = Editor(self.root, [])
        self.addCleanup(e.close)
        e.sees("2 windows")
        e.sees("abc")
        e.quit(":qa\r")
        self.assertEqual(source.read_text(), original)
        local = self.root / "state/red-k1/workspace-sessions" / key
        self.assertTrue((local / "latest.json").exists())

    def test_legacy_session_restore_preferences_read_clean_files_only(self):
        directory = self.root / "config/red"
        directory.mkdir(parents=True)
        clean = {
            "index": 0,
            "path": str(self.file),
            "dirty": False,
            "cursor": {"x": 1, "y": 0},
        }
        dirty = dict(clean, index=1, dirty=True, path=str(self.root / "dirty.txt"))
        (self.root / "dirty.txt").write_text("hidden\n")
        saved = {"version": 1, "cwd": str(self.root), "buffers": [clean, dirty]}
        storage = {"session_restore:latest:" + str(self.root): saved}
        (directory / "preferences.json").write_text(
            json.dumps({"plugin_storage": storage})
        )
        e = Editor(self.root, [])
        self.addCleanup(e.close)
        e.sees("Restored 1 buffers and 1 windows")
        e.sees("1:2")
        e.sees("abc")
        self.assertNotIn("dirty.txt", e.screen)
        e.quit()

    def test_rust_navigation_and_nested_neotree_expansions(self):
        # Captured with Red 705bf1bd, with absolute names relocated to this
        # workspace and one unknown plugin field to check lossless storage.
        fixture = Path(__file__).with_name("schema2-navigation.json")
        data = json.loads(fixture.read_text().replace("/example", str(self.root)))
        source = self.root / "input.json"
        source.write_text(json.dumps(data))
        (self.root / "demo.rs").write_text(data["buffers"][0]["contents"])
        folder = self.root / "aaa/nested"
        folder.mkdir(parents=True)
        (folder / "visible.txt").write_text("shown only if both ancestors expand")
        e = Editor(self.root, ["-c", "vim_register_prefix=true", "--import-red", source])
        self.addCleanup(e.close)
        e.sees("visible.txt")
        e.sees(" nested")
        e.send("\t")
        e.wait(lambda: any("✓" in line and "nested" in line for line in e.lines.values()))
        e.send("\x1b")
        e.send(":SessionSave restored\r")
        e.sees("Saved workspace")
        result = json.loads(
            (self.root / "state/red-k1/workspace-restored.json").read_bytes()
        )
        for name in (
            "registers",
            "local_marks",
            "global_marks",
            "last_visual_selections",
            "window_jumps",
        ):
            self.assertEqual(result[name], data[name], name)
        extensions = result["plugin_extensions"]
        self.assertEqual(extensions["custom:data"], {"persist": [3, "雪"]})
        tree = extensions["neotree:pane_session"]
        self.assertEqual(tree["expanded"], [".", "./aaa", "./aaa/nested"])
        self.assertEqual(tree["selected"], ["./aaa/nested"])
        e.send("\x0f")
        e.sees("3:4")
        e.send("\t")
        e.sees("1:4")
        e.send("~")
        e.send("u")
        e.send("\x60a")
        e.sees("1:2")
        e.send("\x60A")
        e.sees("2:2")
        e.send("gv")
        e.sees("VISUAL")
        e.send("\x1b")
        e.send('"0p')
        e.wait(lambda: e.screen.count("fn demo() {}") == 2)
        e.quit()
        reopened = Editor(self.root, ["--session", "restored"])
        self.addCleanup(reopened.close)
        reopened.wait(lambda: any("✓" in line and "nested" in line for line in reopened.lines.values()))
        reopened.sees("visible.txt")
        reopened.quit()

    def test_saved_plugin_tree_uses_the_workspace_instead_of_the_search_projection(self):
        folder = self.root / "src"
        folder.mkdir()
        file = folder / "source.txt"
        file.write_text("protected\n")
        e = Editor(self.root, ["src/source.txt"])
        self.addCleanup(e.close)
        e.sees("protected")
        e.send("\x05", frame=False)
        # The directory listing is published before the selected row.
        e.wait(lambda: any("󰈙 source.txt" in line and b"48;2;97;97;102m" in e.ansi_rows[y]
                           for y, line in e.lines.items()))
        e.send("\t", frame=False)
        e.wait(lambda: any("✓" in line and "source.txt" in line for line in e.lines.values()))
        e.send("fmain", frame=False)
        e.wait(lambda: "fmain" in e.screen and "󰈙 main.txt" in e.screen and " src" not in e.screen)
        e.send("\r", frame=False)
        e.wait(lambda: "fmain" in e.screen and e.cursor is None)
        e.send(":SessionSave filtered\r", frame=False)
        e.sees("Saved workspace")
        out = self.root / "state/red-k1/workspace-filtered.json"
        saved = json.loads(out.read_bytes())
        self.assertEqual(saved["plugin_extensions"]["neotree:pane_session"],
                         {"expanded": [".", "./src"], "selected": ["./src/source.txt"]})
        pane, = saved["panels"]["panels"]
        self.assertEqual(pane["selected_row_id"], "./main.txt")
        self.assertEqual(saved["panels"]["focused"], "neotree")
        e.quit()
        again = Editor(self.root, ["--session", "filtered"])
        self.addCleanup(again.close)
        again.wait(lambda: any("✓" in line and "source.txt" in line for line in again.lines.values()))
        self.assertNotIn("fmain", again.screen)
        self.assertIn(" src", again.screen)
        again.send("q", frame=False)
        again.wait(lambda: " src" not in again.screen and again.cursor is not None)
        again.send(":SessionSave closed\r", frame=False)
        again.sees("Saved workspace")
        closed = json.loads((out.parent / "workspace-closed.json").read_bytes())
        self.assertEqual(closed["panels"], {"focused": None, "panels": []})
        self.assertEqual(closed["plugin_extensions"], saved["plugin_extensions"])
        again.quit()
        self.assertEqual(file.read_bytes(), b"protected\n")

    def test_legacy_tree_remains_an_explicit_option_for_imported_workspaces(self):
        fixture = Path(__file__).with_name("schema2-navigation.json")
        data = json.loads(fixture.read_text().replace("/example", str(self.root)))
        source = self.root / "input.json"
        source.write_text(json.dumps(data))
        (self.root / "demo.rs").write_text(data["buffers"][0]["contents"])
        (self.root / "aaa/nested").mkdir(parents=True)
        e = Editor(self.root, ["-c", "k1_file_tree=true", "--import-red", source])
        self.addCleanup(e.close)
        e.sees("▾ nested")
        self.assertNotIn(" nested", e.screen)
        e.send("\x1b", frame=False)
        e.wait(lambda: e.cursor is not None)
        e.quit()

    def test_imported_undo_tree_preserves_redo_and_rejects_bad_offsets(self):
        path = self.root / "history.json"
        doc = json.loads(Path(__file__).with_name("schema2.json").read_text())
        doc["cwd"] = str(self.root)
        doc["buffers"][0]["path"] = str(self.file)
        self.file.write_text("red\n")
        path.write_text(json.dumps(doc))
        e = Editor(self.root, ["--import-red", path.name])
        self.addCleanup(e.close)
        e.sees("2 windows")
        e.send("\x12")
        e.sees("K1 red")
        e.send("u")
        e.wait(lambda: "K1 red" not in e.screen)
        e.quit()
        tree = doc["buffers"][0]["undo_history"]
        tree["nodes"][0]["transaction"]["edits"][0]["start_char"] = 500
        path.write_text(json.dumps(doc))
        failed = subprocess.run(
            [BINARY, "--import-red", path.name],
            cwd=self.root,
            capture_output=True,
            env=self.env,
            timeout=4,
        )
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn(b"undo offset", failed.stderr)
        self.assertEqual(self.file.read_text(), "red\n")

    def test_chunked_paste_and_control_stop(self):
        p = self.owner()
        s, _ = self.connect()
        for i, text in enumerate(["one 🟢", "\nsecond"]):
            self.exchange(
                s,
                {
                    "type": "input",
                    "sequence": 1 + i,
                    "event": {
                        "kind": "paste_chunk",
                        "text": text,
                        "final_chunk": i == 1,
                    },
                },
            )
        self.key(s, "u", 3)
        result = subprocess.run(
            [BINARY, "--stop", "test"], env=self.env, capture_output=True, timeout=5
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(s.readline())["type"], "stopped")
        self.assertEqual(p.wait(timeout=5), 0)

    def test_format_on_save_sends_a_clean_terminal_stop(self):
        self.file = self.root / "f.rs"
        self.file.write_bytes("👋xyz\r\n".encode())
        cfg = self.root / "config/red-k1/config.toml"
        cfg.parent.mkdir(parents=True)
        events = self.root / "events"
        args = [
            str(Path(__file__).with_name("service_fixture.py").resolve()),
            str(events),
        ]
        cfg.write_text(
            f"[formatting]\non_save=true\n[lsp.servers.rust]\ncommand={json.dumps(sys.executable)}\nargs={json.dumps(args)}\n"
        )
        p = self.owner()
        e = Editor(self.root, ["--attach", "test"])
        self.addCleanup(e.close)
        e.wait(lambda: events.exists() and "didOpen" in events.read_text())
        e.quit(":wq\r")
        self.assertEqual(p.wait(timeout=4), 0)
        self.assertEqual(self.file.read_bytes(), "👋abc\r\n".encode())

    def test_reattaching_does_not_inherit_an_armed_approval(self):
        existing_user(self.root)
        program = self.root / "provider"
        shutil.copyfile(Path(__file__).with_name("conversation_fixture.py"), program)
        program.chmod(0o700)
        cfg = self.root / "config/red-k1"
        (cfg / "config.toml").write_text(
            f'updates.mode="off"\n[agent]\ncommand="{program}"\nnative_codex=true\n'
        )
        owner = self.owner()
        first = Editor(self.root, ["--attach", "test"])
        self.addCleanup(first.close)
        first.sees("NORMAL")
        first.send(" A", frame=False)
        first.sees("Agent prompt")
        first.send("unsent draft\r", frame=False)
        first.sees("Trust this workspace?")
        first.pump_for(0.45)
        first.send("\t")
        first.quit("\x1c")

        second = Editor(self.root, ["--attach", "test"])
        self.addCleanup(second.close)
        second.sees("Trust this workspace?")
        second.send("\t\r", frame=False)
        second.pump_for(0.45)
        second.sees("Trust this workspace?")
        # Enter by itself must still take the default Cancel choice.
        second.send("\r", frame=False)
        second.sees("Retry the saved prompt")
        second.sees("unsent draft")
        self.assertNotIn("native_codex_workspaces", json.loads((cfg / "preferences.json").read_text()))
        self.assertFalse((self.root / "conversation.events").exists())
        second.quit("\x1c")
        self.assertIsNone(owner.poll())

    def test_appearance_is_owned_by_the_current_attachment(self):
        existing_user(self.root)
        cfg = self.root / "config/red-k1/config.toml"
        cfg.write_text(
            '[appearance]\nmode = "terminal"\nlight_theme = "red-light.json"\n'
            'dark_theme = "red.json"\n'
        )
        proc = self.owner()
        e = Editor(self.root, ["--attach", "test"])
        self.addCleanup(e.close)
        e.sees("abc")
        e.send("\x1b[?997;2n")
        e.wait(lambda: b"250;248;247" in e.raw)
        e.quit("\x1c")
        second = Editor(self.root, ["--attach", "test"])
        self.addCleanup(second.close)
        second.sees("abc")
        self.assertIn(b"250;248;247", second.raw)
        second.send(" t\x14")
        second.sees("Terminal: Unknown")
        second.raw = b""
        second.send("\x1b[?997;1n")
        second.sees("Terminal: Dark")
        second.wait(lambda: b"16;16;20" in second.raw)
        second.send("\x1b")
        second.sees("Editing Dark")
        second.send("\x1b")
        # The Normal status remains visible behind the compact picker.
        # Wait for the document cursor before sending an Ex command.
        second.wait(lambda: "Editing Dark" not in second.screen and "NORMAL" in second.screen
                    and second.native_cursor is None and second.cursor is not None)
        second.quit()
        self.assertEqual(proc.wait(timeout=4), 0)

    def test_filter_runs_after_client_disconnects(self):
        proc = self.owner()
        e = Editor(self.root, ["--attach", "test"])
        self.addCleanup(e.close)
        e.sees("NORMAL")
        e.send(":%!sleep 0.3; tr a-z A-Z\r")
        e.sees("Shell running")
        e.quit("\x1c")
        time.sleep(0.4)
        e = Editor(self.root, ["--attach", "test"])
        self.addCleanup(e.close)
        e.sees("Jobs · all")
        e.sees("Filter applied")
        e.send("\x1b")
        e.wait(lambda: "Jobs · all" not in e.screen)
        e.sees("ABC")
        e.quit(":wq\r")
        self.assertEqual(proc.wait(timeout=4), 0)
        self.assertEqual(self.file.read_bytes(), b"ABC\n")

    def test_client_loss_during_inline_request_and_filter(self):
        from parity.ssh_loss import run

        home = self.root / "drop"
        home.mkdir()
        run(home)

    def test_actual_detach_and_reattach(self):
        def stop():
            subprocess.run(
                [BINARY, "--stop", "refactor"],
                env=self.env,
                capture_output=True,
                timeout=5,
            )

        self.addCleanup(stop)
        e = Editor(self.root, ["--detach=refactor", "main.txt"])
        self.addCleanup(e.close)
        e.sees("NORMAL")
        e.send("i👋")
        e.sees("👋abc")
        e.send("\x1b", frame=False)
        e.wait(lambda: "NORMAL" in e.lines.get(e.rows - 1, ""))
        e.quit("\x1c")
        second = Editor(self.root, ["--attach", "refactor"])
        self.addCleanup(second.close)
        second.sees("👋abc")
        second.sees("[+]")
        second.quit(":wq\r")
        self.assertEqual(self.file.read_text(), "👋abc\n")


if __name__ == "__main__":
    unittest.main(verbosity=2)
