"""Exercise Agent transactions in disposable files through the local app server."""

import json
import os
import time
import unittest

from agent_tools_test import AgentFixture, replies, request


NOTES = "dir/notes.txt"
ORIGINAL = "hello\r\nsecond 東京\r\ntail".encode()
WITH_USER = "user hello\r\nsecond 東京\r\nlast"


def write(path, content, revision=0):
    return request("write_file", path=path, expected_revision=revision, content=content)


def edit(start, end, text):
    def point(p):
        return dict(line=p[0], character=p[1])
    return dict(start=point(start), end=point(end), new_text=text)


def apply(path, changes, revision=0):
    return request("apply_edits", path=path, expected_revision=revision, edits=changes)


def new_file():
    path = "a/b/new.txt"
    return [
        request("get_editor_state"), write(path, "hello\n"), request("read_file", path=path),
        request("get_editor_state"), write(path, "hello\n", 1), write(path, "bad"),
        write(path, "first\n雪\n", 1), request("read_file", path=path),
        request("open_file", path=path), request("get_editor_state"),
    ]


def existing():
    return [
        request("read_file", path=NOTES),
        {**write(NOTES, "hello\r\nmodified\r\ntail"), "from_read": 0},
        request("read_file", path=NOTES), write(NOTES, "hello\nb\nlast", 1),
        request("get_editor_state"), request("open_file", path=NOTES), request("get_editor_state"),
    ]


def invalid():
    return [
        request("write_file"), request("write_file", path="n.txt"),
        request("write_file", path="n.txt", expected_revision=0),
        *(write(path, "no") for path in (
            "red.toml", "hidden.txt", "link/leaf", "alias", ".git/config",
            "control/red.toml/child", "notes.pem", "../escape", "dir",
        )),
        write("new.txt", "ab\0c"), write("new.txt", "n", 3), request("read_file", path="new.txt"),
        {**write("retired/file.txt", "no"), "turnId": "retired"},
        {**write("other/file.txt", "no"), "threadId": "foreign"},
        request("get_editor_state"),
    ]


def ranges():
    first = edit((0, 1), (0, 5), "ola")
    second = edit((1, 7), (1, 9), "雪")
    insert = edit((0, 1), (0, 1), "X")
    return [
        apply(NOTES, []), apply(NOTES, [first, first]), apply(NOTES, [insert, insert]),
        apply(NOTES, [edit((3, 0), (3, 1), "no")]), apply(NOTES, [edit((1, 5), (1, 4), "no")]),
        apply(NOTES, [edit((0, 0), (0, 2), "\0")]), apply(NOTES, [second, first]),
        request("read_file", path=NOTES), request("open_file", path=NOTES),
        request("get_editor_state"),
    ]


def empty_and_unicode():
    return [
        request("read_file", path="empty.txt"), write("empty.txt", ""),
        write("blank.txt", ""), write("placeholder.txt", "\n"), write("emoji.txt", "X😀Z\n"),
        apply("emoji.txt", [edit((0, 2), (0, 3), "split")], 1),
        apply("emoji.txt", [edit((1, 0), (1, 0), "end")], 1),
        request("read_file", path="emoji.txt"),
        apply("made.txt", [edit((0, 0), (0, 0), "hello")]), request("read_file", path="made.txt"),
        request("get_editor_state"),
    ]


def separate_hunks():
    first = edit((0, 1), (0, 2), "A")
    last = edit((2, 0), (2, 1), "B")
    insert = edit((0, 1), (0, 1), "pre")
    return [
        apply(NOTES, [first, last, insert]), request("read_file", path=NOTES),
        request("get_editor_state"), write("file-2", "abc"), request("read_file", path="file-2"),
    ]


def malformed():
    row = edit((0, 0), (0, 1), "n")
    missing = {key: value for key, value in row.items() if key != "new_text"}
    return [
        write(NOTES, "invalid", -1), request("apply_edits", path=NOTES),
        apply(NOTES, [{}]), apply(NOTES, [missing]), apply(NOTES, [dict(missing, newText="n")]),
        apply(NOTES, [row] * 129), request("get_editor_state"),
    ]


def overwrite():
    return [
        request("read_file", path="demo.txt"),
        {**write("demo.txt", "entirely different"), "from_read": 0},
        request("get_editor_state"),
    ]


def unsaved(repeat=False):
    calls = [
        request("read_file", path=NOTES),
        {**write(NOTES, WITH_USER), "from_read": 0},
        request("read_file", path=NOTES),
    ]
    if repeat:
        calls.extend([
            {**write(NOTES, "user hello\r\ntwo\r\nlast"), "from_read": 2},
            request("read_file", path=NOTES),
        ])
    return [*calls, request("get_editor_state")]


class AgentWritesTest(AgentFixture):
    def test_nested_file_creation_keeps_focus_and_rejects_a_stale_second_write(self):
        result = self.ask(new_file())
        self.assertTrue(result[1]["created"])
        self.assertEqual(result[0], result[3])
        self.assertFalse(result[4]["changed"])
        self.assertEqual(result[5]["error"]["code"], "stale_revision")
        self.assertEqual(result[7]["revision"], 2)
        created = self.root / "a/b/new.txt"
        self.assertEqual(created.read_bytes(), "first\n雪\n".encode())
        self.assertEqual(created.stat().st_mode & 0o777, 0o600)
        self.assertIn("Created a/b/new.txt +3 −1", self.editor.screen)

    def test_failed_writes_leave_the_workspace_and_external_links_alone(self):
        result = self.ask(invalid())
        for index in (*range(14), 15, 16):
            self.assertFalse(result[index]["ok"])
        self.assertFalse(result[14]["exists"])
        for name in ("red.toml", "n.txt", "dir/leaf", ".git/config", "control", "new.txt", "retired", "other"):
            self.assertFalse((self.root / name).exists(), name)
        self.assertEqual((self.root / NOTES).read_bytes(), ORIGINAL)
        self.assertEqual((self.root / "hidden.txt").read_text(), "second is hidden")
        self.assertEqual((self.root / "notes.pem").read_text(), "second is private")

    def test_unicode_edits_are_one_transaction_and_only_replace_the_named_file(self):
        file = self.root / NOTES
        file.chmod(0o640)
        original = self.root / "other-link"
        os.link(file, original)
        result = self.ask(ranges())
        self.assertTrue(all(not r["ok"] for r in result[:6]))
        self.assertEqual(result[6]["revision"], 1)
        saved = "hola\r\nsecond 雪\r\ntail".encode()
        self.assertEqual(file.read_bytes(), saved)
        self.assertEqual(file.stat().st_mode & 0o777, 0o640)
        self.assertEqual(original.read_bytes(), ORIGINAL)
        ed = self.editor
        ed.send("\tq", frame=False)
        ed.wait(lambda: "Agent ·" not in ed.screen and "hola" in ed.screen)
        ed.send("u")
        ed.sees("second 東京")
        ed.sees("hello")
        ed.sees("[+]")
        self.assertEqual(file.read_bytes(), saved)
        ed.send("\x12")
        ed.sees("second 雪")
        ed.sees("hola")
        self.assertNotIn("[+]", ed.screen)

    def test_overwriting_user_text_is_rejected_without_an_approval_prompt(self):
        self.editor.send("iuser ")
        self.editor.send("\x1b")
        self.editor.sees("NORMAL")
        result = self.ask(overwrite())
        self.assertFalse(result[1]["applied"])
        self.assertIn("Refusing to overwrite unsaved", result[1]["error"])
        self.assertTrue(result[2]["dirty"])
        self.assertIn("user first", self.editor.screen)
        self.assertEqual(self.file.read_bytes(), self.original)

    def question(self, repeat=True):
        ed = self.editor
        ed.send(f":edit {NOTES}\r")
        ed.sees("second 東京")
        ed.send("iuser ")
        ed.send("\x1b")
        ed.sees("user hello")
        (self.root / "tool-calls.json").write_text(json.dumps(unsaved(repeat)))
        ed.send(" A", frame=False)
        ed.sees("Agent prompt")
        ed.send("local tools\r", frame=False)
        ed.sees("Unsaved changes in dir/notes.txt")
        self.assertEqual(len(replies(self.root)), 1)
        self.assertEqual((self.root / NOTES).read_bytes(), ORIGINAL)

    def test_approval_ignores_early_keys_and_paste_then_remembers_keep(self):
        self.question()
        ed = self.editor
        ed.send("\t\r", frame=False)
        time.sleep(0.40)
        ed.send("\x1b[200~n\x1b[201~", frame=False)
        ed.pump(0.12)
        ed.sees("Unsaved changes in dir/notes.txt")
        ed.send("u", frame=False)
        ed.sees("Fixture answer")
        result = [p["result"]["contentItems"][0]["text"] for p in replies(self.root)]
        self.assertEqual(len(result), 6)
        for index in (1, 3):
            self.assertTrue(result[index]["applied"])
            self.assertFalse(result[index]["saved"])
        self.assertEqual(result[4]["content"], "user hello\r\ntwo\r\nlast")
        self.assertEqual((self.root / NOTES).read_bytes(), ORIGINAL)

    def test_late_save_answer_does_not_clobber_another_writer(self):
        self.question(repeat=False)
        ed = self.editor
        time.sleep(0.40)
        changed = b"another writer\n"
        (self.root / NOTES).write_bytes(changed)
        ed.send("\t\r", frame=False)
        ed.sees("Fixture answer")
        result = replies(self.root)[1]["result"]["contentItems"][0]["text"]
        self.assertIn("changed on disk", result["error"])
        self.assertFalse(result["applied"])
        ed.sees("[CONFLICT] [+]")
        self.assertEqual((self.root / NOTES).read_bytes(), changed)
        self.assertIn("user hello", ed.screen)
