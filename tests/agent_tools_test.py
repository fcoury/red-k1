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


def filtered(root):
    with (root / ".gitignore").open("a") as ignore:
        ignore.write("build/\n*.log\n*.d\n!rescue.log\n")
    (root / ".git/info").mkdir(parents=True)
    (root / ".git/info/exclude").write_text("exclude.txt\n!top.log\n")
    (root / ".ignore").write_text("!keep.log\n*blocked.txt\n")
    for folder in ("src", "lib", "build"):
        directory = root / folder
        directory.mkdir()
        (directory / ".ignore").write_text("*.tmp\n!keep.tmp\n!inside.log\n")
        (directory / ".gitignore").write_text("!subblocked.txt\n!local.d\n")
        for name in ("local.d", "keep.tmp", "ordinary.tmp", "subblocked.txt", "inside.log", "hide.log", "yes.txt"):
            (directory / name).write_text(f"fixture probe {folder} {name}")
    for name in ("keep.log", "rescue.log", "top.log", "exclude.txt"):
        (root / name).write_text(f"fixture probe {name}")
    return [
        request("list_files"), request("search_files", query="fixture probe"),
        request("read_file", path="build/inside.log"), request("read_file", path="top.log"),
        request("read_file", path="src/subblocked.txt"), request("read_file", path="src/keep.tmp"),
    ]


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


def directories(root):
    with (root / ".gitignore").open("a") as ignore:
        ignore.write("excluded/\n")
    paths = (
        "one/two/three", "one/two/three", "one/four", "dir", ".", "",
        "red.toml", "notes.pem", "hidden.txt", "link/blocked", "demo.txt/sub",
        "demo.txt", "excluded", "../escape", ".git/objects", "one/./two/../five",
        "synthetic/" + "s/" * 64 + "z",
    )
    return [
        request("get_editor_state"),
        *(request("create_directory", path=path) for path in paths),
        request("create_directory"),
        {**request("create_directory", path="old-call"), "turnId": "retired"},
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


def action(name):
    return request("run_editor_action", action=name)


def selection(start, end, kind="character", path="dir/notes.txt"):
    def point(pair):
        return dict(line=pair[0], character=pair[1])
    return request("select_text", path=path, start=point(start), end=point(end), kind=kind)


def navigation():
    return [
        request("open_file", path="dir/notes.txt", line=1, character=8),
        request("get_editor_state"),
        selection((1, 7), (1, 9)),
        selection((0, 0), (1, 0)),
        selection((0, 2), (1, 3), "line"),
        selection((0, 1), (1, 4), "block"),
        selection((1, 2), (0, 1)),
        selection((1, 2), (1, 2)),
        action("next_buffer"), action("previous_buffer"),
        action("jump_back"), action("jump_forward"),
        request("open_file", path="demo.txt", target="vertical", line=1, character=3),
        request("open_file", path="dir/notes.txt", target="horizontal", line=2, character=1),
        action("next_buffer"),
        selection((1, 7), (1, 80)), selection((1, 0), (4, 1)),
        action("bad-action"),
        request("open_file", path="notes.pem"),
        request("open_file", path="./new.txt"),
        {**request("open_file", path="retired.txt"), "turnId": "retired"},
        {**action("previous_buffer"), "threadId": "wrong"},
        request("get_editor_state"),
    ]


def boundaries():
    return [
        request("open_file"),
        request("open_file", path="demo.txt", target="bad"),
        request("open_file", path="demo.txt", line=-1),
        request("open_file", path="demo.txt", line=100, character=41),
        request("open_file", path="demo.txt", line=1, character=70),
        request("open_file", path="demo.txt", column=2),
        request("select_text", path="dir/notes.txt"), request("run_editor_action"),
        selection((0, 0), (2, 0), "line"), selection((1, 3), (0, 1), "block"),
        selection((0, 0), (1, 1), "bad"), selection((0, 0), (1, 2)),
        selection((0, 0), (3, 0)),
        action("previous_annotation"), action("hover"), action("refresh_diagnostics"),
        action("signature_help"), request("get_editor_state"),
    ]


def annotation(first, message, last=None):
    row = dict(start_line=first, message=message)
    if last is not None:
        row["end_line"] = last
    return row


def annotate(*rows, revision=0, path="demo.txt"):
    return request("add_annotations", path=path, expected_revision=revision, annotations=rows)


def dismiss(*entries):
    return {**request("dismiss_annotations"), "from_annotations": entries}


def notes():
    return [
        annotate(),
        annotate(annotation(5, "Out of range")),
        annotate(annotation(0, "  ")),
        annotate(annotation(1, "Too late"), revision=9),
        annotate(annotation(0, " Review\tline\r\nnext ", 1), annotation(2, "Tail note")),
        request("get_editor_state"),
        action("next_annotation"), action("previous_annotation"),
        action("next_overlapping_annotation"), request("get_editor_state"),
        request("dismiss_annotations", annotation_ids=["unknown"]),
    ]


def overlapping():
    return [
        annotate(annotation(0, "One"), annotation(0, "One through two", 1),
                 annotation(1, "Two"), annotation(2, "Three")),
        request("get_editor_state"),
        action("next_overlapping_annotation"), action("next_overlapping_annotation"),
        action("previous_overlapping_annotation"),
        action("next_annotation"), action("next_annotation"), action("next_annotation"),
        dismiss((0, 0), (0, 0)), request("get_editor_state"),
        dismiss((0, 0)), request("get_editor_state"), dismiss((0, 0), (0, 2)),
        action("previous_annotation"), action("next_overlapping_annotation"),
    ]


def guards():
    valid = annotation(1, "Keep me")
    return [
        annotate(valid, annotation(1, "bad\u2066direction")),
        annotate(valid, annotation(0, "bad\x01control")),
        annotate(valid, annotation(1, "雪" * 1366)),
        annotate(valid, annotation(2, "reversed", 1)),
        annotate(*[valid] * 17),
        annotate(valid, path="missing.txt"),
        annotate(valid, path="alias"),
        annotate(valid, path="notes.pem"),
        request("dismiss_annotations", annotation_ids=[]),
        request("dismiss_annotations", annotation_ids=["11111111-1111-1111-1111-111111111111"]),
        request("add_annotations", path="demo.txt", annotations=[valid]),
        request("get_editor_state"),
        request("read_file", path="dir/notes.txt"),
        {**annotate(valid, path="dir/notes.txt"), "from_read": 12},
        request("get_editor_state"),
        dismiss((13, 0)),
        request("get_editor_state"),
    ]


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


class AgentFixture(unittest.TestCase):
    lsp = False
    native = False

    def configure(self):
        pass

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-agent-tools-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / "demo.txt"
        self.original = b"first\nsecond\nthird\n"
        self.file.write_bytes(self.original)
        workspace(self.root)
        self.configure()
        helper = self.root / "codex"
        shutil.copyfile(Path(__file__).with_name("conversation_fixture.py"), helper)
        helper.chmod(0o700)
        self.editor = Editor(self.root, [
            "-c", f'agent.command="{helper}"', "-c", f"agent.native_codex={str(self.native).lower()}",
            "-c", f"lsp.enabled={str(self.lsp).lower()}", "-c", "updates.mode=off",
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
            payload = result["contentItems"][0]["text"]
            self.assertEqual(result["success"], payload.get("ok", True) if isinstance(payload, dict) else True)
        return [m["result"]["contentItems"][0]["text"] for m in data]


class AgentToolsTest(AgentFixture):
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

    def test_navigation_obeys_window_and_document_identity(self):
        results = self.ask(navigation())
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[2]["selection"]["text"], "東京")
        self.assertEqual(results[3]["selection"]["text"], "hello")
        self.assertEqual(results[4]["selection"]["text"], "hello\r\nsecond 東京\r\n")
        self.assertEqual(results[5]["selection"]["text"], "ell\neco\n")
        self.assertEqual(results[6]["error"]["code"], "invalid_argument")
        self.assertIsNone(results[7]["selection"])
        self.assertEqual(results[8], results[10])
        self.assertEqual(results[9], results[11])
        self.assertEqual([w["document_id"] for w in results[13]["windows"]], [4, 1, 4])
        self.assertEqual(results[18]["error"]["code"], "sensitive_path")
        self.assertEqual(results[19]["file"], "new.txt")
        self.assertEqual(results[20]["error"]["code"], "cancelled")
        self.assertEqual(results[19], results[-1])
        self.assertFalse((self.root / "new.txt").exists())
        self.assertFalse((self.root / "retired.txt").exists())
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_create_directories_without_switching_buffers_or_following_links(self):
        results = self.ask(directories(self.root))
        self.assertEqual(results[0], results[-1])
        self.assertEqual(results[1]["created"], ["one", "one/two", "one/two/three"])
        self.assertTrue(results[2]["already_exists"])
        self.assertEqual(results[2]["created"], [])
        self.assertEqual(results[3]["created"], ["one/four"])
        self.assertEqual(results[16]["created"], ["one/five"])
        self.assertEqual(results[17]["error"]["code"], "limit_exceeded")
        self.assertEqual(results[19]["error"]["code"], "cancelled")
        for path in ("one/two/three", "one/four", "one/five"):
            self.assertTrue((self.root / path).is_dir(), path)
        for path in ("synthetic", "dir/blocked", "red.toml", ".git/objects", "excluded", "old-call"):
            self.assertFalse((self.root / path).exists(), path)
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_scans_prune_ignored_directories_before_child_whitelists(self):
        listing, search, *named = self.ask(filtered(self.root))
        expected = ["keep.log", "rescue.log"] + [
            f"{directory}/{name}" for directory in ("src", "lib")
            for name in ("inside.log", "keep.tmp", "local.d", "yes.txt")
        ]
        self.assertFalse(listing["truncated"] or search["truncated"])
        self.assertEqual(listing["files"], sorted(expected + ["demo.txt", "empty.txt", "dir/notes.txt"]))
        self.assertEqual([m["path"] for m in search["matches"]], sorted(expected))
        self.assertTrue(all("fixture probe" in r["content"] for r in named))

    def test_annotation_requests_are_atomic_and_keep_focus(self):
        results = self.ask(guards())
        for rejected in results[:11]:
            self.assertFalse(rejected["ok"])
        self.assertEqual(results[11]["annotations"], {"visible_count": 0, "current": None})
        self.assertEqual(results[13]["annotations"][0]["message"], "Keep me")
        self.assertEqual(results[14]["file"], "demo.txt")
        self.assertEqual(results[15]["dismissed"], [results[13]["annotations"][0]["id"]])
        self.assertEqual(results[11], results[-1])
        self.assertEqual((self.root / "dir/notes.txt").read_bytes(), "hello\r\nsecond 東京\r\ntail".encode())
        self.assertFalse((self.root / "missing.txt").exists())
        self.assertEqual(self.file.read_bytes(), self.original)

    def test_dismissing_overlap_selects_the_next_note_and_preserves_undo(self):
        results = self.ask(overlapping())
        added = results[0]["annotations"]
        self.assertEqual(len({item["id"] for item in added}), 4)
        for index, item in enumerate(added):
            self.assertEqual(item["href"], f'red://annotation/{item["id"]}')
            self.assertEqual(results[index + 1 if index < 3 else 6]["annotations"]["current"]["id"], item["id"])
        self.assertIn("duplicate annotation ID", results[8]["error"]["message"])
        self.assertEqual(results[7], results[9])
        self.assertEqual(results[10]["annotations"]["current"]["id"], added[1]["id"])
        self.assertEqual(results[11]["annotations"]["visible_count"], 3)
        self.assertIn("not visible", results[12]["error"]["message"])
        self.assertEqual(results[-1]["annotations"]["visible_count"], 3)
        self.assertEqual(results[-1]["revision"], 0)
        self.assertFalse(results[-1]["dirty"])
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
