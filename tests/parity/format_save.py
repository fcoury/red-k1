"""Compare Save As destinations, undo, and language-server traffic through real editors."""

import argparse
import json
from pathlib import Path
import sys
import tempfile
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from welcome import BINARY, Editor, OFFLINE

FIXTURE = Path(__file__).resolve().parents[1] / "lsp_save_fixture.py"
ORIGINAL = "👋xyz\r\n".encode()
TYPED = "👋xyz!\r\n".encode()
EXTERNAL = b"written by another process\n"
CASES = {
    "named": "out.rs", "new-language": "out.py", "same": "source.rs",
    "normal": "", "plain": "out.txt", "first": "out.py", "first-rust": "out.rs",
    "forced": "out.py", "disabled": "out.py", "unsupported": "out.py",
    "write-quit": "out.py", "hold": "out.rs", "initialize": "out.py",
    "stale": "out.py", "cursor": "out.py", "race": "out.py", "repeat": "out.rs",
    "malformed": "out.py", "invalid": "out.py", "overlap": "out.py",
    "error": "out.py", "empty": "out.py", "null": "out.py",
    "saveas": "out.py", "enew": "out.py", "slow-shutdown": "out.py",
    "force-later": "out.py", "switch": "out.py", "settings": "out.py",
}
SERVERS = ("rust", "python")
REJECT = {"malformed", "invalid", "overlap", "stale", "race"}
HELD = {"initialize", "hold", "stale", "cursor", "race", "repeat", "switch", "force-later"}


def messages(root, lang):
    path = root / lang
    if not path.exists():
        return []
    lines = path.read_bytes().split(b"\n")[:-1]
    return [json.loads(line) for line in lines]


def events(root):
    for lang in SERVERS:
        for m in messages(root, lang):
            method = m.get("method", "")
            if not method.startswith("textDocument/"):
                continue
            params = m["params"]
            doc = params["textDocument"]
            target = Path(unquote(urlparse(doc["uri"]).path))
            assert target.parent == root, target
            kind = method.split("/")[-1]
            body = None
            if kind == "didOpen":
                body = (doc["languageId"], doc["text"])
            elif kind == "didChange":
                body = params["contentChanges"]
            elif kind == "formatting":
                body = params["options"]
            elif kind == "didSave":
                body = params.get("text")
            yield lang, kind, target.name, doc.get("version"), body


def options(root, case):
    flags = [*OFFLINE, "lsp.enabled=true", "formatting.provider=lsp",
             "formatting.on_save=" + ("false" if case == "disabled" else "true")]
    if case == "settings":
        flags += ["languages.python.shiftwidth=7", "languages.python.expandtab=false"]
    for lang in SERVERS:
        args = ["-B", str(FIXTURE), str(root), case, lang]
        flags += [f"lsp.servers.{lang}.command={json.dumps(sys.executable)}",
                  f"lsp.servers.{lang}.args={json.dumps(args)}"]
    return [arg for flag in flags for arg in ("-c", flag)]


def read(path):
    return path.read_bytes() if path.exists() else None


def run(exe, reference, root, case):
    root.mkdir()
    cfg = root / ("config/red" if reference else "config/red-k1")
    cfg.mkdir(parents=True)
    (cfg / "config.toml").touch()
    first = case.startswith("first") or case == "enew"
    old = root / ("source.txt" if first else "source.rs")
    new = root / CASES[case] if CASES[case] else old
    old.write_bytes(ORIGINAL)
    ed = Editor(root, [*options(root, case), old], fresh=True, binary=exe)
    try:
        ed.sees("xyz")
        if not first:
            ed.wait(lambda: any(e[1] == "didOpen" for e in events(root)))
        if case == "enew":
            ed.send(":enew\r", frame=False)
            settle(ed, 0.14)
        ed.send("i👋xyz!" if case == "enew" else "A!", frame=False)
        if not first:
            ed.wait(lambda: any(e[1] == "didChange" for e in events(root)))
        else:
            settle(ed, 0.12)
        ed.send("\x1b", frame=False)
        settle(ed, 0.10)
        command = {"write-quit": "wq", "forced": "w!", "saveas": "saveas"}.get(case, "w")
        ed.send(":" + (command + " " + CASES[case]).rstrip() + "\r", frame=False)
        waited = None
        if case in HELD:
            ed.wait(lambda: any(root.glob("waiting-*")) or new.exists())
            waited = not new.exists()
            if waited:
                if case == "race":
                    new.write_bytes(EXTERNAL)
                elif case == "stale":
                    ed.send("0iQ", frame=False)
                    settle(ed, 0.15)
                    ed.send("\x1b", frame=False)
                elif case == "cursor":
                    ed.send("0", frame=False)
                elif case == "switch":
                    (root / "other.txt").write_text("not a target\n")
                    ed.send(":e other.txt\r", frame=False)
                elif case == "force-later":
                    ed.send(":w! different.txt\r", frame=False)
                elif case == "repeat":
                    ed.send(":w out.rs\r", frame=False)
                settle(ed, 0.12)
            (root / "release").touch()
        if case == "write-quit":
            ed.wait(lambda: ed.proc.poll() is not None)
            assert ed.proc.returncode == 0
        else:
            settle(ed, 0.45)
        saved = (read(old), read(new))
        if case == "switch":
            assert (root / "other.txt").read_text() == "not a target\n"
            ed.send("0i?", frame=False)
            settle(ed, 0.10)
            ed.send("\x1b", frame=False)
            settle(ed, 0.09)
            ed.send(":w!\r", frame=False)
            ed.wait(lambda: (root / "other.txt").read_text() == "?not a target\n")
        elif case == "force-later":
            assert read(root / "different.txt") == TYPED
        elif case in REJECT:
            # Prove which identity survived cancellation without changing
            # any file outside the private workspace.
            ed.send(":w!\r", frame=False)
            settle(ed, 0.23)
        elif case not in ("write-quit", "forced", "disabled", "unsupported", "plain", "error", "empty", "null"):
            ed.send("u", frame=False)
            settle(ed, 0.08)
            ed.send(":w!\r", frame=False)
            settle(ed, 0.23)
        final = (read(old), read(new))
        if case != "write-quit":
            ed.quit()
    finally:
        ed.close()
    if case == "slow-shutdown":
        assert all((root / ("replied-" + lang)).exists() for lang in SERVERS), "shutdown timed out"
        assert not (root / "early-exit").exists(), "exit arrived before the shutdown response"
    if case in HELD:
        assert waited, ("destination written before reply", case)
    if old != new:
        assert saved[0] == ORIGINAL, (case, saved)
    if case in REJECT:
        other = EXTERNAL if case == "race" else None
        retained = {"stale": b"Q" + TYPED, "race": TYPED.replace(b"xyz", b"python")}.get(case, TYPED)
        assert saved[1] == other and final == (retained, other), (case, saved, final)
    elif case == "force-later":
        assert saved[1] is None and final == saved
    else:
        draft = TYPED.replace(b"\r\n", b"\n") if case == "enew" else TYPED
        replacement = b"python" if new.suffix == ".py" else b"rust"
        if case in ("forced", "disabled", "unsupported", "plain", "error", "empty", "null"):
            replacement = b"xyz"
        assert saved[1] == draft.replace(b"xyz", replacement), (case, saved)
        if case not in ("write-quit", "switch"):
            assert final[1] == draft, (case, final)
    return waited, saved, final, list(events(root))


def compare(red, cases, show):
    failures = count = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-format-", dir="/tmp") as folder:
            root = Path(folder).resolve()
            before = run(red, True, root / "rust", case)
            after = run(BINARY, False, root / "port", case)
            if show or before != after:
                print(case, "Rust", before)
                print(case, "K1", after)
            failures += before != after
            count += len(before[3])
    print(f"{len(cases)-failures}/{len(cases)} formatting runs matched across {count} reference messages.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
