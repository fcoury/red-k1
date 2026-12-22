"""Compare Lua menu rendering, filtering and callbacks in isolated terminal editors."""

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, check_live_only, difference, frame, settle, with_plugin

OPEN, ENTER, ESC, DOWN, UP, ACTION = ":Choices\r", "\r", "\x1b", "\x0e", "\x10", "\x12"


def click(x, y):
    return f"{ESC}[<0;{x};{y}M{ESC}[<0;{x};{y}m"


def wheel(x, y, down=True):
    return f"{ESC}[<{65 if down else 64};{x};{y}M"


CASES = {
    "click-row": [OPEN, click(18, 6), ENTER],
    "click-accept": [OPEN, click(18, 6) * 2],
    "click-other": [OPEN, click(18, 6) + click(19, 7), ENTER],
    "click-empty": [OPEN, click(18, 12) * 2, click(5, 6), ENTER],
    "action-click-new": [OPEN, click(18, 5), ACTION, click(18, 5), ESC],
    "wheel-results": [OPEN, wheel(22, 6), wheel(22, 6), wheel(22, 6, False), ENTER],
    "wheel-cancels": [OPEN, click(18, 5) + wheel(18, 5, False) + click(18, 5), ESC],
    "wheel-outside": [OPEN, wheel(4, 6), wheel(31, 21), wheel(17, 22), ENTER],
    "wheel-preview": [OPEN, (132, 26), wheel(100, 8), wheel(100, 8), wheel(100, 8, False), ENTER],
    "wheel-bounds": [OPEN, (132, 26), wheel(100, 8) * 9, wheel(100, 8, False), ENTER],
    "wheel-above": [OPEN, wheel(24, 6, False), wheel(24, 6), wheel(24, 14), ENTER],
    "paths": [OPEN, "two", ENTER],
    "pick": [OPEN, DOWN, ENTER],
    "pick-cancel": [OPEN, ESC],
    "select": [OPEN, ENTER],
    "cancel": [OPEN, ESC],
    "move": [OPEN, DOWN, DOWN, UP, ENTER],
    "cycle": [OPEN, UP, DOWN, DOWN, DOWN, DOWN, ESC],
    "filter": [OPEN, "g", "a", "\x7f", ENTER],
    "burst": [OPEN, "gam", ENTER],
    "empty": [OPEN, "x", "\x7f", ENTER],
    "query": [OPEN, ENTER],
    "initial": [OPEN, UP, ENTER],
    "external": [OPEN, "x", DOWN, ENTER],
    "action": [OPEN, "g", ACTION, ESC],
    "no-item": [OPEN, "x", ACTION, ESC],
    "live": [OPEN, DOWN, ACTION, ENTER],
    "badges": [OPEN, ACTION, ESC],
    "text": [OPEN, DOWN, UP, ENTER],
    "default-preview": [OPEN, DOWN, ENTER],
    "narrow": [(55, 16), OPEN, DOWN, ENTER],
    "right": [OPEN, (55, 16), DOWN, ENTER],
    "label-first": [OPEN, DOWN, ENTER],
    "compact": [OPEN, DOWN, ENTER],
    "git-icons": [OPEN, DOWN, DOWN, DOWN, DOWN, DOWN, DOWN, ESC],
    "git-icons-light": [OPEN, DOWN, DOWN, DOWN, DOWN, DOWN, DOWN, ESC],
    "status-icons": [OPEN, DOWN, DOWN, DOWN, DOWN, DOWN, ESC],
    "icons": [OPEN, DOWN, ENTER],
    "ascii": [OPEN, DOWN, ENTER],
    "unicode": [OPEN, DOWN, ENTER],
    "none": [OPEN, DOWN, ENTER],
    "light": [OPEN, DOWN, ENTER],
    "paste": [OPEN, "\x1b[200~ga\nnot a command\x1b[201~", ENTER],
    "paste-unicode": [OPEN, "\x1b[200~🌊\x1b[201~", ENTER],
    "empty-backspace": [OPEN, "\x7f", ENTER],
    "no-result": [OPEN, "x", ENTER, ESC],
    "page": [OPEN, "\x04", "\x04", "\x15", "\x06", "\x02", DOWN, ENTER],
    "compact-page": [OPEN, "\x04", "\x04", "\x15", DOWN, ENTER],
    "preview-page": [OPEN, "\x06", "\x06", "\x02", DOWN, ENTER],
    "preview-language": [(131, 32), OPEN, DOWN, ENTER],
    "preview-wrap": [OPEN, (134, 30), "\x06", "\x02", ENTER],
    "preview-file": [(131, 32), OPEN, DOWN, ENTER],
    "preview-empty": [OPEN, "x", "\x7f", DOWN, ESC],
    "matched": [OPEN, DOWN, ENTER],
    "path-match": [OPEN, "src", ENTER],
    "file-match": [OPEN, DOWN, ENTER],
    "initial-query": [OPEN, UP, ENTER],
    "beyond-500": [OPEN, ENTER],
    "last-row": [OPEN, ENTER],
    "large-filter": [OPEN, "20555", ENTER],
    "rows-replaced": [OPEN, ACTION, ENTER],
    "shortcut": [OPEN, "\x16", ENTER],
    "control-s": [OPEN, "\x13", ENTER],
    "action-query": [OPEN, ACTION, ENTER],
    "action-delete": [OPEN, DOWN, ACTION, ENTER],
    "action-badges": [OPEN, ACTION, ENTER],
    "action-keep": [OPEN, DOWN, ACTION, ENTER],
    "action-order": [OPEN, DOWN, ACTION, ENTER],
    "same-id": [OPEN, DOWN, ENTER],
    "sdk": [OPEN, DOWN, ACTION, ENTER],
    "legacy": [OPEN, DOWN, ENTER],
    "legacy-cancel": [OPEN, ESC],
    "legacy-action": [OPEN, "g", ACTION, ENTER],
    "rapid": [OPEN, "x" * 192 + ENTER],
    "full-filter": [OPEN, "x" * 4096 + ENTER],
    "change-prefix": [OPEN, "é\x7fê\x7f雪\x7f雪\x7f", ENTER],
    "queued-update": [OPEN, "gam", ENTER],
}
PLUGIN = r'''
local red = require("red")
local name = CASE_NAME
local function item(id, label, kind)
    return { id=id, label=label, kind=kind, data={ key=id .. "!" } }
end

local function legacy(ctx, rows, options)
    ctx.ui.open_dynamic_picker("Choose", 744, rows, options)
end
local legacy_events = red.array()
for _,event in ipairs({"query","changed","action","selected","cancelled"}) do
    red.on("picker:" .. event .. ":744", function(ctx,value)
        table.insert(legacy_events, {kind=event,value=value})
        if event=="selected" or event=="cancelled" then
            ctx.storage.set("calls",legacy_events)
        end
    end)
end

red.command { name="Choices", run=function(ctx)
    local rows = {
        item("a", "Alpha", "Action"), item("b", "Beta", "Warning"), item("g", "Gamma", "Proceed")
    }
    local events = red.array()
    local function save(event, value)
        table.insert(events, { kind=event, value=value })
    end
    local function finish(event, value)
        save(event, value)
        ctx.storage.set("calls", events)
    end
    if name=="rapid" or name=="full-filter" then
        -- Leave the first row selected. Check every value without retaining
        -- quadratic amounts of text in the plugin or its preferences.
        local count,ordered=0,true
        ctx.ui.open_picker("Choose",rows,{external_filter=true},{
            query=function(text)
                count=count+1
                ordered=ordered and text==string.rep("x",count)
            end,
            selected=function(row)
                finish("selected",{id=row.id,queries=count,ordered=ordered})
            end
        })
        return
    end
    if name=="pick" or name=="pick-cancel" then
        local selected = ctx.ui.pick(rows, { title="Choose", label="label" })
        finish("picked", selected or "cancelled")
        return
    end
    local options = { placeholder="Filter choices" }
    if name=="last-row" or name=="large-filter" or name=="rows-replaced" then
        local count=name=="last-row" and 52000 or 21000
        local function choices()
            local list=red.array()
            for i=1,count do list[i]={id=tostring(i),label="Choice "..i} end
            return list
        end
        local replace=name=="rows-replaced"
        local start=replace and rows or choices()
        local opts={initial_selection=tostring(count)}
        if replace then opts.actions={{key="Ctrl-r",action="refresh",label="Refresh"}} end
        local picker
        picker=ctx.ui.open_picker("Choose",start,opts,{
            selected=function(row) finish("selected",row) end,
            action=function()
                ctx.ui.update_picker_items(picker,choices())
                ctx.ui.update_picker_selection(picker,tostring(count))
            end
        })
        return
    end
    if name=="page" or name=="compact-page" or name=="beyond-500" or name=="wheel-results" then
        for i=4,(name=="beyond-500" and 610 or 55) do
            rows[i]=item("id:"..i,"Choice "..i,"Action")
        end
        if name=="compact-page" then options.presentation="compact" end
        if name=="beyond-500" then options.initial_selection="id:601" end
    elseif name=="preview-page" or name=="preview-wrap" or name=="wheel-preview" or name=="wheel-bounds" or name=="wheel-above" then
        local lines = {}
        for i=1,35 do lines[i]="line "..i end
        if name=="preview-wrap" then
            lines[1]=string.rep("more 雪 ",19)
            lines[2]="a\tb"
        end
        rows[1].preview={text=table.concat(lines,"\n")}
    elseif name=="preview-language" then
        options.preview={text="fn f() {}\n",language="rust"}
        rows[1].preview={text="# heading\n> quote",language="markdown"}
    elseif name=="preview-file" then
        rows[1].preview={path="sample.txt",line=0,column=0}
        rows[2].preview={path="sample.txt"}
    elseif name=="preview-empty" then
        options.preview={text="fallback"}
        rows[1].preview={text="preferred"}
    elseif name=="initial-query" then
        options.initial_query="a"
        options.initial_selection="g"
    elseif name=="paste-unicode" then
        rows[2].label="São Paulo 🌊"
    elseif name=="empty-backspace" then
        options.initial_selection="g"
    elseif name=="same-id" then rows[2].id=rows[1].id
    elseif name=="matched" or name=="file-match" then
        rows[1].label="雪🌊 café"
        rows[1].detail="aé 🌊β"
        rows[1].matches={{1,2},{3,5}}
        rows[1].detail_matches={{1,2},{3,4}}
        if name=="file-match" then
            rows[1].kind="FileMatch"
            rows[1].annotation="work/:2:1"
            rows[1].data.location={path="work/foo.rs"}
        end
    elseif name=="path-match" then
        rows[1].id="src/app.rs"
        rows[1].kind="FilePath"
        rows[1].label="app.rs"
        rows[1].annotation="src/"
    elseif name=="paths" then
        rows = {
            {id="different",label="src/tower/one.txt"},
            {id="target",label="src/tower/" .. string.rep("long-directory-",2) .. "/two.txt"},
            {id="long",label="/" .. string.rep("folder/",22) .. "last.txt"},
        }
    elseif name=="initial" then options.initial_selection="g"
    elseif name=="query" then options.initial_query="be"
    elseif name=="external" then options.external_filter=true
    elseif name=="text" then
        rows[1].preview={text="one\ntwo\nthree",language="text"}
        rows[3].preview={text="third"}
    elseif name=="default-preview" then options.preview={text="fallback\nhere"}
    elseif name=="right" or name=="narrow" or name=="label-first" or name=="compact" or name=="light" then
        rows[1].annotation="first"
        rows[1].detail="one 🌊"
        rows[2].annotation="a much longer note for beta"
        rows[2].detail="option two"
        rows[3].detail="third"
        if name=="right" or name=="narrow" then
            rows[2].data.annotation_align="right"
            rows[2].data.annotation_right_margin=3
            rows[2].data.compact_annotation="short"
        elseif name=="label-first" then options.item_layout="label_first"
        elseif name=="compact" then options.presentation="compact" end
    elseif name=="git-icons" or name=="git-icons-light" or name=="status-icons" then
        local kinds = {"GitCommit", "GitBranch", "GitRemote", "GitTag", "GitStash", "GitWorktree", "Destructive"}
        if name=="status-icons" then
            kinds = {"Hint", "Error", "Success", "Warning", "Info", "Diagnostic"}
        end
        rows = red.array()
        for i,kind in ipairs(kinds) do rows[i] = item(tostring(i), kind, kind) end
    elseif name=="icons" or name=="ascii" or name=="unicode" or name=="none" then
        rows[1].icon={text="*",role="Error"}
        rows[2].icon={kind="Function",role="Warning"}
        rows[3].icon="?"
    end
    if string.match(name,"^action") or name=="no-item" or name=="live" or name=="badges" or name=="sdk" or name=="legacy-action" then
        options.actions={{key="Ctrl-r",action="refresh",label="Refresh"}}
    end
    if name=="badges" then
        options.status="Ready"
        options.badges={"Files","Private"}
    end
    if string.match(name,"^legacy") then
        legacy(ctx,rows,options)
        return
    end
    if name=="sdk" then
        local menu
        menu=ctx.ui.picker {
            title="Choose",items=rows,options=options,
            selected=function(row) finish("selected",row) end,
            changed=function(row) save("changed",row) end,
            action=function(evt)
                save("action",evt)
                menu:busy(true)
                menu:items({rows[2],rows[3]})
                menu:select("g")
                menu:status("Ready")
                menu:busy(false)
            end
        }
        return
    end
    local id
    id = ctx.ui.open_picker("Choose", rows, options, {
        selected=function(row) finish("selected",row) end,
        cancelled=function() finish("cancelled",true) end,
        changed=function(row) save("changed",row) end,
        query=function(text)
            save("query",text)
            if name=="queued-update" then ctx.ui.update_picker_status(id,text) end
        end,
        action=function(evt)
            save("action",evt)
            if name=="action-click-new" then
                ctx.ui.update_picker_items(id,{item("fresh", "Replacement", "Action")})
            elseif name=="action-query" then
                ctx.ui.update_picker_query(id,"be")
            elseif name=="action-delete" then
                ctx.ui.update_picker_items(id,{rows[1],rows[3]})
            elseif name=="action-order" then
                ctx.ui.update_picker_items(id,{rows[2],rows[1],rows[3]})
            elseif name=="action-keep" then
                ctx.ui.update_picker_items(id,{rows[1],rows[3],rows[2]})
            elseif name=="action-badges" then
                ctx.ui.update_picker_badges(id,{"Current","Local"})
                ctx.ui.update_picker_items(id,{rows[1],rows[2]})
            elseif name=="live" then
                ctx.ui.update_picker_items(id,{rows[2],rows[3]})
                ctx.ui.update_picker_selection(id,"g")
                ctx.ui.update_picker_status(id,"Updated")
            elseif name=="badges" then
                ctx.ui.update_picker_badges(id,{"Changed","Local"})
            end
        end
    })
end }
'''


def send_burst(ed, text):
    # One blocking PTY write can fill both directions while the editor
    # redraws. Drain real output as the terminal accepts more key bytes.
    pending = memoryview(text.encode())
    deadline = time.monotonic() + 10
    os.set_blocking(ed.master, False)
    try:
        while pending:
            if time.monotonic() >= deadline:
                raise AssertionError(f"Terminal stalled with {len(pending)} unsent bytes")
            try:
                pending = pending[os.write(ed.master, pending):]
            except BlockingIOError:
                ed.pump()
    finally:
        os.set_blocking(ed.master, True)


def run(exe, reference, root, name):
    settings = f'[picker.icons]\nstyle="{name}"\ncolor=true' if name in ("ascii", "unicode", "none") else ""
    options = ["theme=red-light.json"] if name in ("light", "git-icons-light") else []
    views = []
    plugin = PLUGIN.replace("CASE_NAME", json.dumps(name))
    with with_plugin(exe, reference, root, plugin, settings=settings, options=options) as (ed, recorded):
        ed.resize(96, 26)
        for step in CASES[name]:
            if isinstance(step, tuple):
                ed.resize(*step)
            elif name in ("rapid", "full-filter") and step != OPEN:
                send_burst(ed, step)
                expected = {"id": "a", "queries": len(step) - 1, "ordered": True}
                assert recorded("calls") == [{"kind": "selected", "value": expected}]
            else:
                ed.send(step, frame=False)
                if step == OPEN:
                    ed.sees("Choose")
                if step == ACTION and name == "rows-replaced":
                    ed.sees("Choice 21000")
            settle(ed, 0.15)
            views.append(frame(ed))
        events = recorded("calls")
        if name in ("click-row", "click-accept"):
            assert [(item["kind"], item["value"]["id"]) for item in events] == [
                ("changed", "b"), ("selected", "b")
            ], events
        if name in ("action-click-new", "wheel-cancels"):
            assert events[-1]["kind"] == "cancelled" and all(item["kind"] != "selected" for item in events)
        if name in ("last-row", "large-filter", "rows-replaced"):
            selected = {"last-row": "52000", "large-filter": "20555", "rows-replaced": "21000"}[name]
            assert events[-1]["value"]["id"] == selected, (name, events)
        assert (root / "work/sample.txt").read_bytes() == b"untouched\n"
        return views, events


def compare(red, cases):
    count = failures = calls = mismatches = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-menu-") as tmp:
            if name == "legacy":
                check_live_only(red, Path(tmp), PLUGIN.replace("CASE_NAME", json.dumps(name)), "Choices")
            root = Path(tmp).resolve() / "home"
            original, expected = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            port, actual = run(BINARY, False, root, name)
            calls += len(expected)
            if name in ("rapid", "full-filter"):
                calls += expected[0]["value"]["queries"]
            if expected != actual:
                print(name, "expected", expected, "got", actual)
                mismatches += 1
            for i, (a, b) in enumerate(zip(original, port, strict=True)):
                count += 1
                if reason := difference(a, b):
                    print(name, "frame", i, repr(CASES[name][i]), reason)
                    failures += 1
    print(f"{count-failures}/{count} Lua picker grids, {calls} callbacks, {mismatches}/{len(cases)} histories differ.")
    if failures or mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
