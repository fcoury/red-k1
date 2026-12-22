"""Observe terminal clipboard output only in a private PTY."""

import base64
import json
import re
import tempfile
import unittest
from pathlib import Path

from parity.rpc_status import ALPHA, install
from parity.welcome import OFFLINE
from terminal_test import BINARY, Editor

COPY = "panel result 🌊\n"
OSC = re.compile(rb"\x1b\]52;c;([A-Za-z0-9+/=]*)\x1b\\")


class ClipboardTest(unittest.TestCase):
    def start(self, *, limit=65536, mappings=()):
        tmp = tempfile.TemporaryDirectory(prefix="rk-private-copy-")
        self.addCleanup(tmp.cleanup)
        root = self.root = Path(tmp.name).resolve()
        self.path = root / "demo.txt"
        self.path.write_bytes(b"untouched\n")
        env = dict(HOME=str(root), XDG_CONFIG_HOME=str(root / "config"), XDG_STATE_HOME=str(root / "state"),
                   XDG_CACHE_HOME=str(root / "cache"), XDG_DATA_HOME=str(root / "data"), PATH="/usr/bin:/bin")
        events = ["editor:ready"]
        install(BINARY, root, env, ["command", {"text": COPY}, events], fixture="rpc_copy_fixture.py", events=events)
        flags = [f for f in OFFLINE if not f.startswith("clipboard.")] + [
            "key_hints.enabled=false", "clipboard.backend=osc52", "clipboard.enabled=true",
            f"clipboard.max_bytes={limit}", *mappings,
        ]
        args = [arg for flag in flags for arg in ("-c", flag)]
        self.ed = Editor(root, [*args, self.path], env)
        self.addCleanup(self.ed.close)
        self.ed.sees("NORMAL")
        self.ed.wait((root / "ready.json").exists, timeout=10)
        self.assertNotIn(b"\x1b]52;", self.ed.raw)

    def invoke(self, command):
        result = self.root / "answer.json"
        result.unlink(missing_ok=True)
        self.ed.send(command, frame=False)
        self.ed.wait(result.exists, timeout=8)
        self.ed.pump_for(0.1)
        self.assertEqual(self.path.read_bytes(), b"untouched\n")
        return json.loads(result.read_bytes())

    def test_replay_cannot_copy_but_a_later_manual_command_can(self):
        self.start()
        self.ed.send(f":register a :{ALPHA}<CR>\r")
        denied = self.invoke("@a")
        self.assertEqual(denied["error"]["code"], -32004)
        self.assertNotIn(b"\x1b]52;", self.ed.raw)
        self.assertEqual(self.invoke(f":{ALPHA}\r"), {"jsonrpc": "2.0", "id": "copy", "result": None})
        self.ed.quit()
        self.assertEqual([base64.b64decode(v, validate=True) for v in OSC.findall(self.ed.raw)], [COPY.encode()])

    def test_direct_binding_and_replayed_sequence_have_different_permissions(self):
        self.start(mappings=[
            'keys.normal.x={PluginCommand="AlphaStatus"}',
            'keys.normal.z=[{PluginCommand="AlphaStatus"},"MoveDown"]',
        ])
        denied = self.invoke("z")
        self.assertEqual(denied["error"]["code"], -32004)
        self.assertNotIn(b"\x1b]52;", self.ed.raw)
        self.assertIsNone(self.invoke("x")["result"])
        self.ed.quit()
        self.assertEqual([base64.b64decode(v, validate=True) for v in OSC.findall(self.ed.raw)], [COPY.encode()])

    def test_terminal_limit_is_reported_without_emitting_any_bytes(self):
        self.start(limit=8)
        answer = self.invoke(f":{ALPHA}\r")
        self.assertEqual(answer["error"]["code"], -32003)
        self.assertIn("OSC 52", answer["error"]["message"])
        self.assertNotIn(b"\x1b]52;", self.ed.raw)
        self.ed.quit()
