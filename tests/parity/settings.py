"""Compare recovered settings, ordered CLI overrides and config diagnostics."""

import argparse
from difflib import unified_diff
import json
from pathlib import Path
import sys
import tomllib

sys.path.insert(0, str(Path(__file__).resolve().parent))
from launch import ROOT, invoke

OVERRIDES = [
    "theme=",
    "=42",
    "test xx=1",
    "a..x=3",
    "'thing.foo'=true",
    "lsp.enabed=true",
    "lsp.servers.foo.nope=2",
    "lsp.servers.foo.command=foo-lsp",
    "lsp.format_on_save=false",
    "formatting.on_save=true",
    "search.warp=true",
    "search.ignorecase=1",
    "scrolloff=-1",
    "scrolloff=513",
    "scrolloff=x",
    "wrap=1",
    "wrap=maybe",
    "theme=false",
    "theme=missing.json",
    "theme=onedark.json",
    "editing_model=emacs",
    "editing_model=helix",
    "agent.backend=claude",
    "agent.adapter=claude",
    "agent.weird=true",
    "languages.rust.indent_width=0",
    "languages.rust.bad=7",
    "languages.rust.formatter.command=abc",
    "plugins.bad=unknown.lua",
    "disabled_plugins=['git']",
    "keys.normal.q=quit",
    "keys.normal.q=Quit",
    "language.rust.indent_width=6",
    "key_hints.delay_ms=x",
    "updates.mode=invalid",
    "cursor.insert=bad",
    "diagnostics.gutter_signs=false",
    "tabstop=0",
    "tabstop=10000",
    "vartabstop=[2,0]",
    "shiftwidth=-1",
    "softtabstop=-25",
    "plugin_permissions.agent.x=1",
    "revide.font.size=10",
    "plugin_config.abc.x=true",
    "log_file=nonexistent/file.log",
    'plugin_config."a.b".value=red',
    'plugin_config."a=b".value=on',
    "statusline.left=['mode', 'filename']",
    "commenting.languages.rust=// %s",
    "clipboard.max_bytes=262145",
    "languages.rust.grammar.builtin=rust",
    "languages.rust.tabstop=3",
    "languages.rust.lsp.command=nonexistent",
    'keys.normal." ".x={PluginCommand="Mock"}',
    "keys.normal.x=['MoveDown','MoveUp']",
    "keys.normal.x={EnterMode='Insert'}",
]

DOCUMENTS = [
    "",
    "typo=42",
    "wrap='yes'",
    "wrap='yes'\nscrolloff=2\nrelative_line_numbers=true\nfoo=0",
    "bad = [",
    "[",
    "theme=bogus",
    'theme="absent.json"',
    'log_file="nowhere/unwritable.log"',
    "indent_width=5",
    "scrolloff=-2",
    "scrolloff=65536",
    "scrolloff=750",
    "tabstop=0",
    "tabstop=-1",
    "softtabstop=-50",
    "shiftwidth=0",
    "vartabstop=[2,3]",
    "[search]\nignorecase=true\nwrong=false",
    "[agent]\nenv={OK=42}",
    "[agent]\ncommand=123",
    "[agent]\nbackend='claude'",
    "[agent]\nadapter='claude'",
    "[plugins]\nfoo='missing.lua'",
    "[plugins]\nbarbecue=false",
    "disabled_plugins=['git','agent']",
    "[plugin_permissions.git]\nprocess=7",
    "[lsp]\nenabled='yes'",
    "[lsp.servers.test]\ncommand='missing-bin'",
    "[lsp.servers.rust]\ncommand=123",
    "[languages.rust]\nindent_width=2",
    "[languages.rust]\nextensions=['rs','rkx']",
    "[languages.rust]\nfile_extensions=['rs','rkx']",
    "[languages.foo]\ninterpreters=['sample']",
    "[languages.try]\ncomment='// invalid'",
    "[languages.rust.lsp]\nserver='bad'",
    "[languages.rust.lsp]\ncommand='   '",
    "[lsp.servers.new]\ncommand='echo'\nenv={PATH='/not/a/bin'}",
    "[lsp.servers.new]\ncommand='echo'\nenv={PATH='/bin'}",
    "[languages.rust]\nindent_width=0",
    "[languages.rust]\nfoo=4",
    "[languages.rust]\ntabstop='x'",
    "[languages.rust.lsp]\ncommand='example'",
    "[lsp]\nformat_on_save=false",
    "[keys.normal]\nx='unknown_action'",
    "[keys.normal]\nq='quit'",
    "[keys.wrong]\na='quit'",
    "[updates]\nmode='bad'",
    "[clipboard]\nbackend='bad'",
    "[picker.icons]\nstyle='ascii'",
    "[appearance]\nmode='bad'",
    "[statusline]\nleft=['mode']",
    "[formatting]\nprovider='abc'",
    "[revide]\nfont_size=14",
    "[plugin_config.weird]\nname=true",
    "show_diagnostics=false\nwrap=true\nediting_model='helix'",
    'theme="red-light.json"',
    '[languages.rust.formatter]\nname="Fmt"\ncommand="fmt"',
    '[keys.normal]\nx="MoveDown"\ny="unknown"\nq="Quit"',
    '[lsp.servers.rust]\ncommand="echo"',
    'tabstop=3\n[languages.rust]\ncomment="// %s"\nindent_width=2',
    'disabled_plugins=["git"]\n[lsp]\nenabled=false\n[lsp.servers.zz]\ncommand="bad"',
]


def scenarios():
    for raw in OVERRIDES:
        yield None, [raw]
    for doc in DOCUMENTS:
        yield doc, []
    yield "", ["wrap=2", "wrap=true"]
    yield "", ["tabstop=2", "tabstop=3", "shiftwidth=4", "lsp.enabld=true"]
    yield "", ["editing_model=helix", "editing_model=vim"]
    yield "editing_model='helix'\nscrolloff=9", ["wrap=true"]
    yield "tabstop=0\nwrap=false", ["tabstop=4", "wrap=true"]
    yield "wrap=[", ["wrap=false", "scrolloff=8"]
    yield "[lsp.servers.rust]\ncommand=7", ["lsp.enabled=true"]
    yield "[search]\nignorecase=true", ["search.smartcase=true"]
    yield "[formatting]\non_save=true", ["lsp.format_on_save=false"]
    yield "[keys.normal]\nx='MoveDown'", ["keys.normal.x=MoveUp"]


def shipped_settings():
    document = tomllib.loads((ROOT / "runtime/default_config.toml").read_text())
    del document["keys"]

    def walk(value, path=()):
        if isinstance(value, dict) and value:
            for key, child in value.items():
                yield from walk(child, (*path, key))
        else:
            # The pinned file has scalar, string-list and empty-table leaves.
            literal = json.dumps(value, ensure_ascii=False)
            key = ".".join(json.dumps(part) for part in path)
            yield f"{key}={literal}"

    fragments = list(walk(document))
    assert len(fragments) == 155
    for item in fragments:
        yield item, []
        yield None, [item]


def compare(red, k1, group="all"):
    total = 0
    failures = 0
    if group == "themes":
        inputs = [(None, [f"theme={file.name}"]) for file in sorted((ROOT / "runtime/themes").glob("*.json"))]
    elif group == "catalog":
        inputs = shipped_settings()
    else:
        inputs = scenarios()
    for doc, overrides in inputs:
        if group == "overrides" and doc is not None:
            continue
        if group == "files" and doc is None:
            continue
        flags = ("--print-config",) if group == "themes" else ("--print-config", "--check-config")
        for flag in flags:
            args = [flag]
            for raw in overrides:
                args.extend(["-c", raw])
            left = invoke(red, args, True, doc)
            right = invoke(k1, args, False, doc)
            total += 1
            if left == right:
                continue
            failures += 1
            print(f"FAIL {flag} {doc!r} {overrides!r} (Red {left[0]}, K1 {right[0]})")
            for stream, label in ((1, "stdout"), (2, "stderr")):
                a, b = left[stream], right[stream]
                if a != b:
                    diff = unified_diff(
                        a.splitlines(keepends=True),
                        b.splitlines(keepends=True),
                        fromfile=f"red/{label}",
                        tofile=f"k1/{label}",
                        n=0,
                    )
                    print("".join(diff)[:590])
    print(f"{total - failures}/{total} settings comparisons passed")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("red", type=Path)
    p.add_argument("--k1", type=Path, default=ROOT / "bin/red-k1")
    p.add_argument("--group", choices=["all", "files", "overrides", "themes", "catalog"], default="all")
    args = p.parse_args()
    compare(args.red.resolve(), args.k1.resolve(), args.group)
