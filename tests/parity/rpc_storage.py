"""Compare local RPC configuration, storage boundaries, two owners and process restarts."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from rpc_status import ALPHA, ZULU, install
from welcome import BINARY, Editor, OFFLINE

CONFIG = "red/ConfigGet"
GET, SET, DELETE = "red/StorageGet", "red/StorageSet", "red/StorageDelete"
LIMIT = 1024 * 1024
SIMPLE = {"key": "shared"}
KEYS = ["word", "Word", "WORD", "id.segment", "user/a", "../outside", "\\root\\file", ".",
        " ", "🌊" * 32, "x" * 128, "caf\u00e9", "cafe\u0301", "on save", "@encoded", "x" * 65]


def put(key, value, owner=ALPHA):
    return owner, SET, {"key": key, "value": value}


def get(key, owner=ALPHA):
    return owner, GET, {"key": key}


def remove(key, owner=ALPHA):
    return owner, DELETE, {"key": key}


CASES = {
    "owners": [get("shared"), put("shared", {"owner": 1}), put("shared", {"owner": 2}, ZULU),
               get("shared"), get("shared", ZULU), "restart", get("shared"), get("shared", ZULU),
               remove("shared"), remove("shared"), get("shared"), get("shared", ZULU)],
    "paths": [*[put(k, i) for i, k in enumerate(KEYS)], "restart", *map(get, KEYS),
              remove("Word"), get("word"), get("Word"), get("WORD")],
    "rejected": [put("keep", "original"),
                 (ALPHA, SET, {"key": "keep", "value": "ignored", "owner": "zulu-status"}),
                 (ALPHA, SET, {"key": "keep"}), (ALPHA, DELETE, {"key": "keep", "value": True}),
                 "restart", get("keep")],
    "types": [put("test", True), get("test"), put("test", False), get("test"),
              put("test", {"a": [1, None, True, "雪\t", 0.5]}), get("test"),
              put("test", None), get("test"), remove("test")],
    "bounds": [put("key", "x" * (LIMIT-2)), get("key"), put("key", "x" * (LIMIT-1)),
               get("key"), put("key", "\n" * (LIMIT//2)), get("key"), remove("key")],
    "utf8": [put("k", "界" * ((LIMIT-2)//3)), get("k"), put("k", "界" * ((LIMIT-2)//3 + 1)),
             get("k"), remove("k")],
    "config": [(ALPHA, CONFIG, {}), (ZULU, CONFIG, {}), (ALPHA, CONFIG, {"key": "other"}),
               (ALPHA, CONFIG, {"owner": "zulu-status"}), (ZULU, CONFIG, None)],
    "missing": [(ALPHA, CONFIG, {}), (ZULU, CONFIG, {})],
    "invalid-key": [(ALPHA, method, {"key": key, **({"value": 1} if method == SET else {})})
                    for key in ("", "x" * 129, "🌊" * 33, "owner:key", "a\x00b", "\t", "a\u0085b")
                    for method in (GET, SET, DELETE)],
    "invalid-params": [(ZULU, method, params)
                       for method in (GET, SET, DELETE)
                       for params in (None, {}, {"key": 8}, {"key": []}, {"key": None},
                                      {"key": "demo", "owner": "alpha-status"})]
                       + [(ALPHA, SET, SIMPLE), (ALPHA, GET, SIMPLE | {"value": 1})],
    "purge": [put("foo/bar", "first"), put("foo/bar", "second", ZULU),
              "reinstall", get("foo/bar"), get("foo/bar", ZULU),
              "purge", get("foo/bar"), get("foo/bar", ZULU)],
}


def run(exe, reference, root, name):
    cfg = root / ("config/red" if reference else "config/red-k1")
    cfg.mkdir(parents=True)
    env = dict(HOME=str(root), XDG_CONFIG_HOME=str(root / "config"), XDG_STATE_HOME=str(root / "state"),
               XDG_DATA_HOME=str(root / "data"), XDG_CACHE_HOME=str(root / "cache"), PATH="/usr/bin:/bin")
    doc = root / "sample.txt"
    doc.write_text("untouched\n")
    settings = ""
    if name == "config":
        settings = '''[plugin_config]
alpha-status={label="local", history=[1, 2, 3]}
zulu-status=17
lsp_symbols={}
'''
    (cfg / "config.toml").write_text(settings)
    steps = CASES[name]
    install(exe, root, env, steps)
    replies = []
    editor = None
    args = [arg for flag in OFFLINE for arg in ("-c", flag)]

    def cli(*arguments):
        subprocess.run([exe, "plugin", *arguments], cwd=root, env=env, capture_output=True, timeout=10, check=True)

    try:
        for index, task in enumerate(steps):
            if isinstance(task, str):
                editor.quit()
                editor.close()
                editor = None
                if task in ("reinstall", "purge"):
                    cli("remove", *(["--purge"] if task == "purge" else []), "alpha-status")
                    cli("install", "--path", root / "alpha-status")
                continue
            if not editor:
                editor = Editor(root, [*args, doc], env, binary=exe, fresh=True)
                editor.sees("NORMAL")
                settle(editor, 0.15)
            owner, method, _ = task
            editor.send(f":{owner} {index}\r", frame=False)
            path = root / f"status-{index}.json"
            editor.wait(path.is_file, timeout=16)
            settle(editor, 0.08)
            assert method in json.loads((root / f"{owner}-methods.json").read_bytes())
            replies.append(json.loads(path.read_bytes()))
        editor.quit()
    finally:
        if editor:
            editor.close()
    assert doc.read_bytes() == b"untouched\n"
    if name == "paths":
        assert not (root / "state/outside.json").exists()
        observed = [r["result"] for r in replies[len(KEYS):2*len(KEYS)]]
        assert observed == list(range(len(KEYS)))
        assert [r["result"] for r in replies[-3:]] == [0, None, 2]
        if not reference:
            files = list((root / "state/red-k1").glob("plugin-alpha-status.*.json"))
            assert len(files) == len(KEYS) - 1 and all(f.is_file() for f in files)
    if name == "rejected":
        assert all(item["error"]["code"] == -32602 for item in replies[1:-1])
        assert replies[-1]["result"] == "original"
    if name in ("bounds", "utf8"):
        # The failed write must leave the last accepted bytes intact.
        assert replies[1]["result"] == steps[0][2]["value"]
        assert replies[2]["error"]["code"] == -32602
        assert replies[3]["result"] == replies[1]["result"]
        if name == "bounds":
            assert replies[4]["error"]["code"] == -32602
            assert replies[5]["result"] == replies[1]["result"]
    if name == "owners":
        assert replies[-2]["result"] is None and replies[-1]["result"] == {"owner": 2}
    if name == "config":
        assert replies[0]["result"] == {"label": "local", "history": [1, 2, 3]}
        assert replies[1]["result"] == 17
    return replies


def compare(red, names):
    failures = count = 0
    for name in names:
        with tempfile.TemporaryDirectory(prefix="rk-store-", dir="/tmp") as tmp:
            root = Path(tmp).resolve()
            expected = run(red, True, root / "original", name)
            actual = run(BINARY, False, root / "port", name)
            for a, b in zip(expected, actual, strict=True):
                count += 1
                if json.dumps(a, sort_keys=True) != json.dumps(b, sort_keys=True):
                    failures += 1
                    print(name, repr(a)[:215], repr(b)[:180])
    print(f"{count-failures}/{count} RPC configuration and storage replies matched.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
