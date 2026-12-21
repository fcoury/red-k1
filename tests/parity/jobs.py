"""Compare shell output, cancellation and filter commit behavior via v5."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, Editor, first_launch
from ssh_loss import interrupt_filter


def close(editor):
    editor.send("\x1b")
    editor.wait(lambda: "Jobs · " not in editor.screen and "Messages · " not in editor.screen)


def run(exe, reference):
    with first_launch(exe, reference) as (editor, cfg):
        root = cfg.parent.parent
        (root / "slow.sh").write_text(
            "printf 'first visible\\n'\n"
            "while [ ! -e resume ]; do sleep .05; done\n"
            "printf 'survived\\n'\n"
        )
        (root / "other.sh").write_text("echo ready-two\nsleep 30\ntouch unexpected\n")
        editor.send("q")
        editor.send(":!sh slow.sh\r")
        editor.sees("Jobs · all")
        editor.sees("first visible")
        close(editor)
        editor.send(":!sh other.sh\r")
        editor.sees("ready-two")
        editor.sees("2 retained")
        editor.send("\x03")
        editor.wait(lambda: "cancel" in editor.screen.lower().replace("cancel command", ""))
        (root / "resume").touch()
        editor.send("/survived\r")
        editor.sees("first visible")
        editor.sees("survived")
        assert not (root / "unexpected").exists()
        close(editor)
        editor.send(":messages\r")
        editor.sees("Messages · all")
        assert "first visible" not in editor.screen
        close(editor)
        editor.send(":%!tr a-z A-Z\r")
        editor.sees("Jobs · all")
        editor.sees("UNTOUCHED")
        close(editor)
        editor.sees("UNTOUCHED")
        editor.send("u")
        editor.sees("untouched")
        assert (root / "demo.txt").read_text() == "untouched\n"

        editor.send("idraft ")
        editor.sees("draft untouched")
        editor.send("\x1b")
        editor.sees("NORMAL")
        endpoint = cfg / "run" if reference else root / "state/red-k1/run"
        pid_file = endpoint / "tour.pid"
        pid = pid_file.read_bytes()
        interrupt_filter(root, editor)
        assert pid_file.read_bytes() == pid
        again = Editor(root, ["--attach", "tour"], editor.env)
        try:
            again.sees("Jobs · all")
            again.sees("DRAFT UNTOUCHED")
            close(again)
            again.sees("DRAFT UNTOUCHED")
            again.send("u")
            again.sees("draft untouched")
            again.send("\x12")
            again.sees("DRAFT UNTOUCHED")
            again.quit("\x1c")
        finally:
            again.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    for editor, reference in [(args.red.resolve(), True), (BINARY, False)]:
        run(editor, reference)
        print(f"{editor.name} passed concurrent jobs, cancellation, search, filter, client loss and undo.")
