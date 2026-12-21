"""Run Red's Agent through a local stdio fixture in a disposable workspace."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest

from terminal_test import Editor


def request(tool, **arguments):
    return dict(tool=tool, arguments=arguments)


def workspace(root):
    (root / ".git").mkdir(exist_ok=True)
    (root / ".gitignore").write_text(
        ".*\nLibrary/\nconfig/\ndata/\nstate/\ncache/\ncodex\n"
        "conversation.events\ntool-calls.json\nhidden.txt\n"
    )
    (root / "hidden.txt").write_text("second is hidden")
    (root / "notes.pem").write_text("second is private")
    (root / "empty.txt").write_text("")
    (root / "dir").mkdir()
    (root / "dir/notes.txt").write_bytes("hello\r\nsecond 東京\r\ntail".encode())
    (root / "alias").symlink_to("dir/notes.txt")
    (root / "link").symlink_to("dir", target_is_directory=True)


def reads():
    return [
        request("get_editor_state"),
        request("list_files", offset=1, limit=3),
        request("list_files", limit=1),
        request("list_files"),
        request("search_files", query="second"),
        request("read_file", path="demo.txt", line_count=2),
        request("read_file", path="demo.txt", start_line=2, line_count=2),
        request("read_file", path="demo.txt", start_line=99),
        request("read_file", path="demo.txt", line_count=0),
        request("read_file", path="demo.txt", start_line=0),
        request("read_file", path="demo.txt", start_line=1, expected_revision=124),
        request("read_file", path="dir/notes.txt"),
        request("read_file", path="empty.txt"),
        request("read_file", path="dir/nested/new.txt"),
        request("read_file", path="missing.txt"),
        request("read_file", path="notes.pem"),
        request("read_file", path="hidden.txt"),
        request("read_file", path="../outside"),
        request("read_file", path="alias"),
        request("read_file", path="link/notes.txt"),
        request("read_file", path="dir"),
        request("read_file"),
        request("search_files", query=""),
        request("list_files", limit=4097),
        request("get_editor_state", bad=1),
        request("unknown_tool"),
        {**request("read_file", path="demo.txt"), "turnId": "retired"},
        {**request("get_editor_state"), "threadId": "wrong"},
        request("get_editor_state"),
    ]


def pages(root):
    calls = []
    for count in range(24):
        name = f"length-{count}.txt"
        (root / name).write_bytes(b"x" * count)
        calls.append(request("read_file", path=name))
    (root / "pages.txt").write_bytes(b"a\r\n" * 1003)
    first = len(calls)
    calls.append(request("read_file", path="pages.txt", line_count=1000))
    calls.append({**request("read_file", path="pages.txt", start_line=1001), "from_read": first})
    for key in ("start_line", "line_count"):
        for invalid in (-1, "2", 0, True, None):
            calls.append(request("read_file", path="pages.txt", **{key: invalid}))
    calls.append(request("read_file", path="pages.txt", line_count=1001))
    (root / "huge.txt").write_bytes(b"first\n" + b"x" * (256 * 1024) + b"\n")
    calls.append(request("read_file", path="huge.txt"))
    calls.append(request("read_file", path="huge.txt", start_line=2))
    calls.append(request("get_editor_state"))
    return calls


def replies(root):
    results = []
    for line in (root / "conversation.events").read_bytes().split(b"\n")[:-1]:
        data = json.loads(line)
        if not str(data.get("id")).startswith("request-"):
            continue
        for item in data["result"]["contentItems"]:
            assert item["type"] == "inputText"
            item["text"] = json.loads(item["text"])
        results.append(data)
    return results


class AgentToolsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-agent-tools-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / "demo.txt"
        self.original = b"first\nsecond\nthird\n"
        self.file.write_bytes(self.original)
        workspace(self.root)
        helper = self.root / "codex"
        shutil.copyfile(Path(__file__).with_name("conversation_fixture.py"), helper)
        helper.chmod(0o700)
        self.editor = Editor(self.root, [
            "-c", f'agent.command="{helper}"', "-c", "agent.native_codex=false",
            "-c", "lsp.enabled=false", "-c", "updates.mode=off",
            "-c", "clipboard.enabled=false", "demo.txt",
        ])
        self.addCleanup(self.editor.close)
        self.editor.sees("NORMAL")

    def ask(self, requests, *, initialize=True):
        (self.root / "tool-calls.json").write_text(json.dumps(requests))
        ed = self.editor
        if initialize:
            ed.send(" A", frame=False)
            ed.sees("Agent prompt")
        ed.send("editor tools\r", frame=False)
        ed.wait(lambda: "Fixture answer" in ed.screen and "Worked for" in ed.screen, timeout=15)
        data = replies(self.root)
        self.assertEqual(len(data), len(requests))
        for i, msg in enumerate(data):
            self.assertEqual(msg["id"], f"request-1-{i}")
            result = msg["result"]
            self.assertEqual(result["success"], "error" not in result["contentItems"][0]["text"])
        return [m["result"]["contentItems"][0]["text"] for m in data]

    def test_reads_leave_the_active_view_and_unsaved_selection_alone(self):
        ed = self.editor
        ed.send("i雪")
        ed.send("\x1b")
        ed.sees("NORMAL")
        ed.send("vll")
        ed.sees("VISUAL")
        results = self.ask(reads())
        self.assertEqual(results[0], results[-1])
        self.assertEqual(results[0]["selection"]["text"], "雪fi")
        self.assertEqual(results[5]["content"], "雪first\nsecond\n")
        self.assertEqual(results[5]["revision"], 1)
        self.assertEqual(results[11]["revision"], 5419288880015942)
        self.assertEqual(results[11]["content"], "hello\r\nsecond 東京\r\ntail")
        self.assertEqual(results[3]["files"], ["demo.txt", "dir/notes.txt", "empty.txt"])
        self.assertEqual(results[2]["next_offset"], 1)
        self.assertEqual([m["path"] for m in results[4]["matches"]], ["demo.txt", "dir/notes.txt"])
        self.assertNotIn("second is hidden", str(results))
        self.assertNotIn("second is private", str(results))
        for n in (15, 16, 17, 18, 19, 26, 27):
            self.assertFalse(results[n]["ok"])
        self.assertEqual(results[26]["error"]["code"], "cancelled")
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_disk_tokens_and_complete_line_pages(self):
        results = self.ask(pages(self.root))
        tokens = [item["revision"] for item in results[:24]]
        self.assertTrue(all(1 << 52 <= token < 1 << 53 for token in tokens))
        self.assertEqual(len(set(tokens)), 24)
        self.assertEqual(results[24]["next_line"], 1001)
        self.assertEqual(results[25]["content"], "a\r\n" * 3)
        self.assertEqual(results[24]["revision"], results[25]["revision"])
        self.assertEqual(results[-3]["content"], "first\n")
        self.assertEqual(results[-2]["error"]["code"], "limit_exceeded")
        self.assertEqual(self.file.read_bytes(), self.original)


if __name__ == "__main__":
    unittest.main()
