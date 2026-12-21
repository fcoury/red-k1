"""Compare the disk search worker with Red's shipped engine, including its FFF corpus."""

import argparse
import codecs
from importlib.util import module_from_spec, spec_from_file_location
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from terminal_test import BINARY


def fixtures(driver):
    path = driver.parents[2] / "tools/fff-parity/compare.py"
    spec = spec_from_file_location("pinned_search_corpus", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def workspace(home, kind, env):
    root = home / "repo"

    def git(*args):
        subprocess.run(["git", "-c", "user.name=Local fixture", "-c", "user.email=local@example.invalid",
                        "-c", f"core.hooksPath={home}", *args], check=True, env=env, cwd=home)

    if kind == "linked":
        git("init", "-q", "base")
        git("-C", "base", "commit", "-qm", "base", "--allow-empty", "--no-gpg-sign")
        git("-C", "base", "worktree", "add", "-q", "--detach", root)
    elif kind == "git":
        git("init", "-q", root)
    else:
        root.mkdir()
    return root


def reference(driver, root, env, queries, *, warm=True):
    # The driver publishes a greeting before it consumes input. Regular
    # files avoid blocking a writer when a dense result fills a pipe.
    with tempfile.TemporaryFile() as source, tempfile.TemporaryFile() as results:
        for query in queries:
            source.write(json.dumps(query).encode() + b"\n")
        source.seek(0)
        flags = ["--wait-for-index"] if warm else []
        subprocess.run([driver, root, "--red", *flags], env=env, stdin=source,
                       stdout=results, check=True, timeout=150)
        results.seek(0)
        assert "ready_us" in json.loads(results.readline())
        return [json.loads(line) for line in results]


def k1(root, env, query):
    command = [BINARY, "--grep-plugin", json.dumps(query, ensure_ascii=False)]
    with tempfile.TemporaryFile() as output:
        result = subprocess.run(command, stdout=output, stderr=subprocess.PIPE, cwd=root,
                                env=env, check=False, timeout=30)
        output.seek(0)
        rows = [json.loads(line) for line in output]
    if result.returncode:
        assert result.returncode == 2 and result.stderr, result
        return {"matches": [], "regex_error": result.stderr.decode().rstrip("\n"), "truncated": False, "total": 0}
    first, result = rows
    assert (result["items"] or [None])[0] == first, query
    assert result["root"] == str(root) and result["generation"] == query.get("generation", 0)
    assert result["preview_enabled"] == query.get("preview", True)
    assert result["total"] == len(result["items"]) or result["truncated"]
    matches = []
    for item in result["items"]:
        location = item["data"]["location"]
        preview = item["data"]["preview"]
        path = Path(location["path"])
        relative = path.relative_to(root)
        line, column = location["line"], location["column"]
        parent = "" if relative.parent == Path(".") else str(relative.parent).replace("\\", "/") + "/"
        assert location["column_encoding"] == "utf8-byte" and item["kind"] == "FileMatch"
        assert item["annotation"] == f"{parent}:{line + 1}:{column + 1}"
        assert item["label"] == path.name and item["id"] == f"{path}:{line}:{column}"
        assert item["preview"] == (preview if result["preview_enabled"] else None)
        assert all(preview[key] == location[key] for key in ["path", "line", "column"])
        assert preview["matches"][0][0] == column
        matches.append(dict(path=str(relative), line=line, detail=item["detail"],
                            spans=preview["matches"], detail_matches=item["detail_matches"]))
    return {"matches": matches, "regex_error": result["error"], "truncated": result["truncated"],
            "total": result["total"]}


def comparable(outcome):
    # Rust walks in parallel. Compare the contents independently of
    # publication order, retaining every range in a line in source order.
    rows = sorted(outcome["matches"], key=lambda item: (item["path"], item["line"]))
    return outcome["regex_error"] or "", outcome["truncated"], rows


def extended(root):
    (root / "unicode").write_bytes("🧮 Needle needle\r\nABC café été ÉCOLE école\n{{{{{{ hi abc  \t\n".encode()
                                   + b"\x80invalid\n")
    (root / "bad").write_bytes(b"abc\xffabc\n")
    (root / "incomplete").write_bytes(b"\xf0\x9f\x98found\n\xe2\x82see\n")
    (root / "binary").write_bytes(b"abc\nbin\0abc\nabc\n")
    (root / "bom").write_bytes(codecs.BOM_UTF8 + b"abc\n")
    for order in ("le", "be"):
        bom = codecs.BOM_UTF16_LE if order == "le" else codecs.BOM_UTF16_BE
        (root / order).write_bytes(bom + "鸡 123 abc\nhello\n".encode("utf-16-" + order))
    regexes = [
        "needle", "Needle", "ÉCOLE", "école", r"\b\w+cole", "[", r"(?<=ab)c", r"(abc)\1", r"\n",
        "^", "$", "abc", "invalid", "a.+", "a.*?", "(?i)A", "(", r"\X", "a{", r"\x00", r"\p{L}+",
        "\0", "\n", "123", "found", "see", "(?-u)abc", "[a-z&&[^x]]+", "a*", "^.*$", "\r", "^abc$",
        r"\b", r"\w*", "*", "[z-a]", "[c", ")", "abc)", "\\", r"\Q", "(?i", "(?", "(?:abc", "a{3,2}",
        "a{3", "a{,3}", "(?P<hi>a)", "(?U)a.*", "(?s)abc", r"(?P<foo>abc)\k<foo>", r"\x0A", r"\u0000",
        "[a-e]", "^.{2}$", "[[:alpha:]]+", "(?i:abc)", "(?i)ABC", "", "élan", r"\pL", r"\P{Uppercase}",
        r"\x61bc", "(?i)école", r"ABC\b", r"é\b",
    ]
    literals = ["", "\n", "\0", r"\n", "Abc", "a.*", "école", "ABC", "\\", "{{"]
    return [dict(pattern=p, regex=True) for p in regexes] + [dict(pattern=p, regex=False) for p in literals]


def limits(root):
    (root / "highlights").write_text("rose" * 256 + "\n" + "poppy" * 257 + "\n")
    (root / "bounded").write_text(("field " * 256 + "\n") * 500)
    (root / "rows").write_text("lily\n" * 500 + "extra\n")
    (root / "blocks").write_bytes(
        ("花" * 21844 + "pansy" + "🌸" * 16500 + "pansy\r\n" + "🎵" * 16385 + "iris").encode()
    )
    (root / "utf16").write_bytes(codecs.BOM_UTF16_LE + ("a" * 32766 + "💐 azalea\n").encode("utf-16-le"))
    (root / "links").mkdir()
    (root / "links/item").write_text("saffron\n")
    (root / "alias").symlink_to("links", target_is_directory=True)
    (root / "file").symlink_to("links/item")
    queries = [dict(pattern=p, regex=True) for p in ("rose", "poppy", "lily", "lily|extra", "iris", "pansy", "azalea")]
    queries.extend(dict(pattern="saffron", regex=False, follow=f) for f in [False, True])
    queries.extend(dict(pattern="field", regex=True, preview=p) for p in [True, False])
    return queries


def budget(root, matches, preview):
    # The pinned Rust driver returns raw matches. The editor's 2 MiB
    # limit applies after converting each one to a compact picker item.
    size = 0
    for i, row in enumerate(matches):
        path = str(root / row["path"])
        line, col = row["line"], row["spans"][0][0]
        loc = dict(path=path, line=line, column=col)
        stored = dict(loc, matches=row["spans"])
        item = dict(id=f"{path}:{line}:{col}", kind="FileMatch", label=row["path"],
                    detail=row["detail"], detail_matches=row["detail_matches"],
                    annotation=f":{line + 1}:{col + 1}", preview=stored if preview else None,
                    data=dict(location=dict(loc, column_encoding="utf8-byte"), preview=stored))
        size += len(json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode())
        if size > 2 * 1024 * 1024:
            return matches[:i]
    raise AssertionError("fixture must exceed 2 MiB for both preview settings")


def trial(driver, kind, strict):
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-content-") as tmp:
        home = Path(tmp).resolve()
        env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / "config"),
                   XDG_STATE_HOME=str(home / "state"), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        env.pop("RIPGREP_CONFIG_PATH", None)
        root = workspace(home, kind, env)
        if kind == "extended":
            queries = extended(root)
        elif kind == "limits":
            queries = limits(root)
        else:
            oracle = fixtures(driver)
            oracle.corpus(root)
            outside = home / "outside"
            outside.write_text("visibility\n")
            (root / "link").symlink_to(outside)
            queries = [dict(pattern=p, regex=r) for p, r, _ in oracle.text_cases()]
            queries += [dict(pattern="visibility", regex=False, hidden=h, ignored=i, follow=f)
                        for h, i, f in itertools.product((False, True), repeat=3)]
        # Empty queries return before warming Red's index.
        results = reference(driver, root, env, queries, warm=kind != "extended")
        failed = restricted = 0
        for query, expected in zip(queries, results, strict=True):
            actual = k1(root, env, query)
            total = len(expected["matches"])
            if kind == "limits" and query["pattern"] == "field":
                expected["matches"] = budget(root, expected["matches"], query["preview"])
                expected["truncated"] = True
                print(f"preview={query['preview']}, {len(actual['matches'])}/{total} rows within the item budget.")
            if not strict and query.get("follow") and query["pattern"] == "visibility":
                # Keep the external-link discrepancy visible until access
                # outside the workspace has an explicit policy decision.
                safe = [row for row in expected["matches"] if row["path"] != "link"]
                assert len(safe) == total - 1 and not expected["truncated"]
                assert comparable(actual) == comparable(dict(expected, matches=safe))
                assert actual["total"] == total - 1
                restricted += 1
                continue
            if comparable(actual) != comparable(expected) or total != actual["total"]:
                failed += 1
                print(kind, query)
                for name, result in [("Red", expected), ("K1", actual)]:
                    error, truncated, rows = comparable(result)
                    print(f"  {name} {len(rows)} matches, {truncated=}, {error=!r} {str(rows[:2])[:350]}")
        print(f"{kind} {len(queries)-failed-restricted}/{len(queries)} content searches matched, "
              f"{restricted} external links restricted, {failed} unexpected differences.")
        return failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver", type=Path, help="Pinned Red target/release/red-fff-parity")
    parser.add_argument("kinds", nargs="*")
    parser.add_argument("--strict", action="store_true", help="Also require matches through external links")
    args = parser.parse_args()
    kinds = args.kinds or ["ordinary", "git", "linked", "extended", "limits"]
    if sum(trial(args.driver.resolve(), kind, args.strict) for kind in kinds):
        raise SystemExit(1)
