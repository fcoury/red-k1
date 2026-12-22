"""Drive installed RPC packages through ordinary editable documents."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle
from rpc_status import ALPHA, ZULU, install
from welcome import first_launch

SOURCE = "one 👋 é end\nline two\nlast\n"
GENERATED = "first\nsecond\n"
ESC = "\x1b"


def call(method, params, command=ALPHA):
    return command, "red/Document" + method, params


def result(index, name="document_id"):
    return {"$response": [index, name]}


def snapshot(**fields):
    return call("Snapshot", {"include_document_id": True, **fields})


def create(text=GENERATED, **fields):
    return call("Create", {"text": text, **fields})


def show(step, **fields):
    return call("Show", {"document_id": result(step), **fields})


def watch(step, command=ALPHA):
    return call("Watch", {"document_id": result(step)}, command)


def unwatch(step, command=ALPHA):
    return call("Unwatch", {"document_id": result(step)}, command)


CASES = {
    "bindings": [":vs other.txt\r", "\x17h", snapshot(), "\x17l", snapshot(),
                 "\x17w", "G", "gg", snapshot(), "\x17o", snapshot()],
    "watch-active": [snapshot(), watch(0), watch(0), "iabc" + ESC, "u", "\x12", snapshot(),
                     unwatch(0), unwatch(0), "x", snapshot()],
    "watch-independent": [snapshot(), watch(0), watch(0, ZULU), "x", unwatch(0), "x", snapshot()],
    "watch-limit": [snapshot(), create("a"), create("b"), watch(0), watch(1), watch(0), watch(2),
                    watch(2, ZULU), unwatch(1), watch(2), show(2), "A!" + ESC, snapshot()],
    "watch-closed": [snapshot(), create(), watch(1), show(1), "x", ":bd!\r", snapshot(),
                     watch(1), unwatch(1), unwatch(1), watch(0), "x"],
    "watch-close-burst": [snapshot(), create(), watch(1), show(1), "x:bd!\r", snapshot(), unwatch(1)],
    "watch-rename": [snapshot(), watch(0), ":file moved.txt\r", snapshot(), "x", ":w\r", snapshot()],
    "bad-watch": [call(method, p) for method in ("Watch", "Unwatch") for p in [
        None, {}, {"document_id": None}, {"document_id": "99999"}, {"document_id": "invalid"},
        {"document_id": "1", "other": 1}, {"path": "demo.txt"},
    ]],
    "ordinary": [snapshot(), call("Snapshot", {}), snapshot(path="demo.txt"),
                 snapshot(path="./demo.txt"), snapshot(document_id=result(0)),
                 snapshot(path="sub/../demo.txt", document_id=result(0))],
    "selection": [snapshot(include_selection=True), "wvl" + ESC, snapshot(include_selection=True),
                  "0v2l" + ESC, snapshot(include_selection=True)],
    "selection-lines": ["Vj" + ESC, snapshot(include_selection=True), "G0vk" + ESC,
                        snapshot(include_selection=True)],
    "selection-block": ["\x16j" + ESC, snapshot(include_selection=True)],
    "other": [snapshot(), ":e other.txt\r", "A!" + ESC, snapshot(),
              snapshot(document_id=result(0), include_selection=True), snapshot(path="demo.txt"),
              snapshot(path="other.txt", document_id=result(0)), show(0), snapshot()],
    "identity": [snapshot(), create(), snapshot(), snapshot(document_id=result(1)),
                 show(1), snapshot(), "u", snapshot(), "\x12", snapshot(), show(0), snapshot()],
    "empty": [create(""), snapshot(document_id=result(0)), show(0), snapshot()],
    "newline": [create("\n"), show(0), snapshot(), "u", snapshot()],
    "unicode": [create("λ é 👋\r\n第二行"), show(0), snapshot(), ":w! generated.txt\r", snapshot()],
    "vertical": [create(), show(0, target="vertical"), snapshot(), "\x17h", snapshot(), "\x17l", snapshot()],
    "horizontal": [create(), show(0, target="horizontal"), snapshot(), "\x17k", snapshot(), "\x17j", snapshot()],
    "closed": [create(), show(0), ":bd!\r", snapshot(document_id=result(0)), show(0), snapshot()],
    "renamed": [snapshot(), ":file renamed.txt\r", snapshot(document_id=result(0)),
                snapshot(path="demo.txt"), snapshot(path="renamed.txt")],
    "syntax": [create("fn main() {}\n", syntax="rust"), show(0), snapshot(),
               create('{"red":true}\n', syntax="json"), show(3), snapshot(), show(0)],
    "syntax-aliases": [create("a", syntax=s) for s in (
        "shell", "zsh", "ksh", "pwsh", "python3", "py3", "pyw", "pyi", "commit", "git-commit",
        "ini", "dosini", "cfg", "conf", "confini", "gitconfig", "patch", "diff", "javascriptreact",
        "jsx", "tsx", ".rust", ".ps1", "lua initializer", " rs ", "\tPython\tcode", "markdown_inline", "　json　test",
    )],
    "syntax-setup": [create("a", syntax=s) for s in ("local", "local-alias", "example", ".example")],
    "explicit-ids": [snapshot(document_id=value) for value in ("0001", "+1", " 1", "\n1", "1 ", "0x1", "1.0", "１２")],
    "path-open-only": [snapshot(path="other.txt"), snapshot(path="./folder/../demo.txt"),
                       snapshot(path="file:///no"), snapshot(path="demo.txt"), snapshot()],
    "saved-selection": ["0wvl" + ESC, ":e other.txt\r", snapshot(include_selection=True),
                        ":b#\r", snapshot(include_selection=True), "0i?" + ESC, snapshot(include_selection=True)],
    "created-selection": [create("é👋 text\r\nmore\r\n"), show(0), "vl" + ESC,
                          call("Snapshot", {"include_selection": True}), "V" + ESC,
                          call("Snapshot", {"include_selection": True})],
    "syntax-values": [create("a", syntax=s) for s in
                      ("Rust", "rs", ".rs", "jsonc", "text", "plain", "toml", "md", "C++", "c++", "html", "py",
                       "typescriptreact", "latex", "rust ", "not-a-syntax", None)],
    "bad-create": [call("Create", p) for p in [
        None, {}, {"text": 0}, {"text": None}, {"content": "a"}, {"text": "a", "name": "file.txt"},
        {"text": "a", "syntax": False}, {"text": "a", "syntax": ""}, {"text": "a", "syntax": "雪" * 43},
    ]],
    "bad-show": [call("Show", p) for p in [
        None, {}, {"document_id": 1}, {"document_id": ""}, {"document_id": "0"}, {"document_id": "-1"},
        {"document_id": "18446744073709551615"}, {"document_id": "18446744073709551616"},
        {"document_id": "1", "target": "split"}, {"document_id": "1", "target": 5},
        {"document_id": "1", "target": None}, {"id": 1}, {"document_id": "1", "extra": True},
    ]],
    "bad-snapshot": [call("Snapshot", p) for p in [
        None, {"path": 5}, {"document_id": False}, {"document_id": ""}, {"document_id": "+"},
        {"document_id": "-1"}, {"document_id": "999999999999999999999"}, {"document_id": "0"},
        {"document_id": "18446744073709551615"}, {"include_selection": None}, {"include_document_id": 1},
        {"path": "missing"}, {"path": ""}, {"document_id": None, "path": None}, {"unknown": False},
    ]],
    "size": [create("a" * 1048576), create("a" * 1048577), create("雪" * 349526), snapshot()],
}


def run(exe, reference, home, case, cases=CASES, *, source=SOURCE, helix=False):
    steps = cases[case]

    def prepare(root, env):
        (root / "other.txt").write_text("other\n")
        install(exe, root, env, steps)
        if case == "syntax-setup":
            cfg = root / ("config/red" if reference else "config/red-k1")
            (cfg / "config.toml").write_text('[languages.local]\naliases=["local-alias"]\nextensions=["example"]\n')

    screens, replies, writes = [], [], []
    transactions = {}
    welcome = case != "syntax-setup"
    options = ["editing_model=helix"] if helix else []
    with first_launch(exe, reference, home=home, content=source, options=options,
                      prepare=prepare, expect_welcome=welcome) as (ed, cfg):
        if welcome:
            ed.send("q", frame=False)
        ed.sees("NOR 1/1" if helix else "NORMAL")
        for i, step in enumerate(steps):
            if isinstance(step, tuple):
                command, method, params = step
                ed.send(f":{command} {i}\r", frame=False)
                if isinstance(params, dict) and params.get("$during"):
                    ed.wait((home / f"waiting-{i}").exists)
                    for keys in params["$during"]:
                        ed.send(keys, frame=False)
                        settle(ed, 0.11)
                    (home / f"send-{i}").touch()
                answer = home / f"status-{i}.json"
                ed.wait(answer.exists, timeout=10)
                # DocumentApply can paint before command/execute returns.
                # The host can display this marker only after both replies.
                if isinstance(params, dict) and params.get("$settled"):
                    ed.sees(f"reply {i} ready")
                reply = json.loads(answer.read_bytes())
                payload = reply.get("result")
                if isinstance(payload, dict) and "transaction_id" in payload:
                    # The plugin passes back the original opaque ID. Normalize
                    # only after the reply reaches this independent observer.
                    token = payload["transaction_id"]
                    assert isinstance(token, str) and token and token not in transactions
                    transactions[token] = i
                    payload["transaction_id"] = i
                replies.append((i, reply))
            else:
                ed.send(step, frame=False)
            settle(ed, 0.13)
            screens.append(frame(ed))
            if isinstance(step, str) and step.startswith(":w"):
                target = home / ("moved.txt" if step == ":w\r" else step.strip().split(" ", 1)[1])
                writes.append(target.read_bytes() if target.exists() else None)
        advertised = {
            method for path in home.glob("*-methods.json") for method in json.loads(path.read_bytes())
            if method.startswith("red/Document")
        }
        events = {}
        for path in sorted(home.glob("*-document-events.jsonl")):
            events[path.name.split("-")[0]] = [json.loads(line) for line in path.read_bytes().splitlines()]
    if case == "unicode":
        assert writes == ["λ é 👋\r\n第二行".encode()]
    if case == "watch-active":
        assert [e["params"]["revision"] for e in events[ALPHA]] == ["3", "4", "5"]
    if case == "watch-close-burst":
        assert len(events[ALPHA]) == 1
        assert events[ALPHA][0]["params"] == {"event": "closed", "document_id": replies[1][1]["result"]["document_id"]}
    return replies, screens, writes, advertised, events


def compare(red, names, show=False, cases=CASES):
    failures = count = grids = files = events = 0
    for name in names:
        steps = cases[name]
        with tempfile.TemporaryDirectory(prefix="rk-docs-", dir="/tmp") as folder:
            home = Path(folder).resolve() / "project"
            before, expected, saved, offered, old_events = run(red, True, home, name, cases)
            home.rename(home.with_name("original"))
            after, actual, written, methods, new_events = run(BINARY, False, home, name, cases)
            used = {s[1] for s in steps if isinstance(s, tuple)}
            assert used <= offered
            if used - methods:
                print(name, "missing methods", sorted(used - methods))
                failures += 1
            for left, right in zip(before, after, strict=True):
                count += 1
                failures += left != right
                if show or left != right:
                    print(name, left[0], "Rust", repr(left[1])[:512], "K1", repr(right[1])[:512])
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                grids += 1
                if diff := difference(a, b):
                    failures += 1
                    print(name, i, diff[:300])
            events += sum(map(len, old_events.values()))
            if old_events != new_events or show and old_events:
                print(name, "events", old_events, new_events)
            failures += old_events != new_events
            files += len(saved)
            if saved != written:
                failures += 1
                print(name, "files", saved, written)
    print(f"{count} document replies, {grids} styled screens, {files} saves, {events} events, {failures} differences.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
