"""Check Lua theme styles, saved choices, change notifications and asset precedence."""

import argparse
import json
from pathlib import Path
import sys
import tempfile
import tomllib

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import with_plugin, BINARY, frame, difference, settle

CUSTOM = {
    "name": "  Local Test  ",
    "colors": {
        "editor.foreground": "#FECAAA", "editor.background": "#112233",
        "example.custom": "#12345680", "test.short": "#cdb", "test.faint": "#abc4",
        "list.highlightForeground": "#102030", "editorCursor.foreground": "#d95477",
    },
    "tokenColors": [
        {"scope": "comment", "settings": {"foreground": "#6354C1AA", "background": "#22334455"}},
        {"scope": "variable", "settings": {"foreground": "#fafafa"}},
        {"scope": ["keyword", "storage.type"], "settings": {"foreground": "#ab5ec6"}},
        {"scope": "keyword", "settings": {"foreground": "#ffff00"}},
        {"scope": "markup.heading", "settings": {"foreground": "#624891", "fontStyle": "italic"}},
        {"scope": "string.other.link.title.markdown", "settings": {"foreground": "#3300ff"}},
        {"scope": "support.type.property-name.css", "settings": {"foreground": "#cb8131"}},
    ],
}
SCOPES = [
    "keyword", "keyword.function.rust", "keyword.control", "comment", "comment.line", "string", "string.quoted",
    "variable", "variable.parameter", "constant", "type", "property", "function", "function.method", "punctuation",
    "heading.2.markdown", "markup.heading.setext.1.markdown", "markup.underline.link.markdown",
    "punctuation.definition.heading.markdown", "missing",
]
STYLES = [
    {}, {"bold": True, "italic": True},
    {"foreground": ["editor.foreground"], "background": ["editor.background"]},
    {"foreground": ["missing", "editor.background"], "background": ["missing", "editor.foreground"]},
    {"foreground": ["example.custom", "list.highlightForeground", "editor.foreground"],
     "background": ["test.faint", "editor.selectionBackground", "editor.background"], "bold": True},
    {"foreground": ["test.short", "editorCursor.foreground"], "background": ["tab.activeBackground"]},
    {"foreground": ["scope:missing", "scope:string", "editor.foreground"], "italic": True},
    *[{"foreground": ["scope:" + scope], "background": ["scope:" + scope]} for scope in SCOPES],
]
ASSETS = ["theme", "themes", "plugin", "plugins"]
CASES = {
    "default": [], "light": [], "custom": [], "child": [], "plain": [], "opaque": [],
    "assets": [], "shadows": [], "metadata": [],
    "preview": [":PreviewLight\r"], "persist": [":SaveLight\r"], "reset": [":PreviewLight\r", ":PreviewDark\r"],
    "absent": [":PreviewMissing\r"], "absent-save": [":SaveMissing\r"],
    "browser": [":BrowseColors\r", "red light", "\x1b"],
}


def lua(value):
    if isinstance(value, list):
        return "red.array({" + ",".join(lua(s) for s in value) + "})"
    if isinstance(value, dict):
        return "{" + ",".join(k + "=" + lua(v) for k, v in value.items()) + "}"
    return json.dumps(value, ensure_ascii=False)


def script(name):
    assets = name in {"assets", "shadows", "metadata"}
    method = "editor.list_runtime_assets" if assets else "ui.resolve_theme_style"
    requests = ASSETS if assets else STYLES
    return f"""
local red = require("red")
red.command {{ name = "ReadColors", run = function(ctx)
    local out = red.array()
    for _, request in ipairs({lua(requests)}) do
        local row, err = ctx.{method}(request)
        out[#out + 1] = row or {{ error = err and err.message or "no value" }}
    end
    ctx.storage.set("result", out)
    ctx.ui.message("data captured")
end }}
""" + """
red.on("theme:changed", function(ctx, ev)
    ctx.storage.set("changed", { name=ev.name, persisted=ev.persisted })
end)
red.command { name="PreviewLight", run=function(ctx) ctx.ui.preview_theme("red-light.json") end }
red.command { name="PreviewDark", run=function(ctx) ctx.ui.preview_theme("red.json") end }
red.command { name="SaveLight", run=function(ctx) ctx.ui.set_theme("red-light.json") end }
red.command { name="PreviewMissing", run=function(ctx) ctx.ui.preview_theme("missing-color.json") end }
red.command { name="SaveMissing", run=function(ctx) ctx.ui.set_theme("missing-color.json") end }
red.command { name="BrowseColors", run=function(ctx) ctx.ui.theme_browser() end }
"""


def prepare(home, cfg, name):
    themes = cfg / "themes"
    if name in {"custom", "child", "plain", "metadata", "shadows"}:
        themes.mkdir()
        (themes / "local.json").write_text(json.dumps(CUSTOM))
    if name == "opaque":
        themes.mkdir()
        (themes / "opaque.json").write_text(json.dumps({
            "colors": {"editor.background": "#010203ff", "editor.foreground": "#fff", "test.short": "#abcd",
                       "example.custom": "transparent", "test.faint": "green"},
            "tokenColors": [{"scope": "keyword", "settings": {"foreground": "#ffff"}}],
        }))
    if name == "plain":
        (themes / "plain.json").write_text(json.dumps({"name": "Plain", "colors": {}}))
    if name in {"child", "metadata"}:
        (themes / "child.json").write_text(json.dumps({
            "extends": "local.json", "colors": {"editor.foreground": "#8c7366"},
            "tokenColors": [{"scope": "keyword", "settings": {"foreground": "#FEDCAB"}}],
        }))
    if name == "metadata":
        (themes / "broken.json").write_text("not JSON")
        (themes / "empty.json").write_text('{"name":"    "}')
        (themes / "comment.json").write_text('{\n// Comment\n"name":" Test "}')
    if name == "shadows":
        rt = home / "runtime"
        for folder in (cfg, rt):
            (folder / "themes").mkdir(parents=True, exist_ok=True)
            (folder / "plugins").mkdir(exist_ok=True)
            (folder / "themes/red-light.json").write_text(json.dumps({"name": folder.name[:1] + " light", "colors": {}}))
            (folder / "plugins/local.lua").write_text("-- private fixture\n")
        (rt / "themes/custom.json").write_text('{"name":"from runtime","colors":{}}')
        (rt / "plugins/agent.lua").write_text("-- not activated\n")


def run(exe, reference, home, name):
    cfg = home / ("config/red" if reference else "config/red-k1")
    env = {"RED_RUNTIME": str(home / "runtime")} if name == "shadows" else {}
    theme = {"light": "red-light", "custom": "local", "child": "child", "plain": "plain", "opaque": "opaque"}.get(name, "red")
    if name.startswith("catalog/"):
        theme = name.removeprefix("catalog/")
    settings = f'theme="{theme}.json"\n# Leave this user note alone.\n'
    views = []
    with with_plugin(exe, reference, home, script(name), settings=settings, extra_env=env,
                     setup=lambda _, folder: prepare(home, folder, name)) as (ed, read):
        steps = CASES.get(name, [])
        for step in steps:
            ed.send(step, frame=False)
            settle(ed, 0.4)
            views.append(frame(ed))
        data = []
        if not steps or name in ("preview", "persist", "reset"):
            ed.send(":ReadColors\r", frame=False)
            ed.wait(lambda: "data captured" in ed.screen or "Stopped observe" in ed.screen, timeout=8)
            if "data captured" in ed.screen:
                data = read("result")
            settle(ed, 0.1)
            views.append(frame(ed))
        contents = (cfg / "config.toml").read_text()
        assert "# Leave this user note alone." in contents
        persisted = tomllib.loads(contents)["theme"]
        change = None
        if name in ("preview", "persist", "reset") and len(data) == len(STYLES):
            change = read("changed")
    return views, data, persisted, change


def compare(red, names, verbose):
    calls = bad = failed = total = state = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-color-") as tmp:
            home = Path(tmp).resolve() / "owner"
            left, records, initial, event = run(red, True, home, name)
            home.rename(home.with_name("rust"))
            right, actual, saved, change = run(BINARY, False, home, name)
            if (initial, event) != (saved, change):
                state += 1
                print(name, "state", (initial, event), (saved, change))
            for i, (a, b) in enumerate(zip(left, right, strict=True)):
                total += 1
                if diff := difference(a, b):
                    print(name, i, diff)
                    failed += 1
            for i, row in enumerate(records):
                value = actual[i] if i < len(actual) else None
                calls += 1
                if row != value:
                    bad += 1
                if verbose or (row != value and bad <= 10):
                    if "entries" in row:
                        a = {x["file"]: x for x in row["entries"]}
                        b = {x["file"]: x for x in (value or {}).get("entries", [])}
                        changed = [x for x in sorted(set(a) | set(b)) if a.get(x) != b.get(x)]
                        print(name, i, row.get("kind"), len(a), len(b), [(a.get(x), b.get(x)) for x in changed[:3]])
                    else:
                        print(name, i, row, value)
            assert len(actual) <= len(records)
    print(f"{calls-bad}/{calls} theme replies, {total-failed}/{total} styled screens, {len(names)-state}/{len(names)} settings and events.")
    if failed or bad or state:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--themes", action="store_true", help="check every bundled theme")
    args = parser.parse_args()
    if args.themes:
        directory = Path(__file__).resolve().parents[2] / "runtime/themes"
        names = ["catalog/" + path.stem for path in sorted(directory.glob("*.json"))]
    else:
        names = args.cases or CASES
    compare(args.red.resolve(), names, args.show)
