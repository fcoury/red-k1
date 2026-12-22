"""Check exactly which Lua writes survive an error in a handler or its callback."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, settle, with_plugin

SOURCE = r'''
local red=require("red")
red.command{name="Baseline",run=function(ctx)
    ctx.storage.set("value","original")
    ctx.ui.message("ReadyForOrder")
end}
red.command{name="OrderTrial",run=function(ctx)
    local function fail() error("failed operation") end
    ctx.storage.set("value","before")
    BODY
    ctx.storage.set("after", "done")
end}
'''
CASES = {
    "commit": "",
    "repeated": 'ctx.storage.set("value", "again")',
    "direct": "fail()",
    "clock": "ctx.time.now(); fail()",
    "helper": 'ctx.text.lower("ABC"); fail()',
    "print": 'ctx.ui.message("Started"); fail()',
    "bad-write": 'ctx.storage.set(false, "invalid")',
    "bad-read": 'ctx.storage.get(false)',
    "two-writes": 'ctx.storage.set("more", "text"); fail()',
    "request": 'ctx.editor.info(); fail()',
    "read": 'assert(ctx.storage.get("value") == "before"); fail()',
    "late-write": 'ctx.editor.info(); ctx.storage.set("middle", 1); fail()',
    "start": 'ctx.editor.info(function() end); fail()',
    "start-read": 'ctx.storage.read("value",function() end); fail()',
    "callback": 'ctx.editor.info(function() fail() end)',
    "callback-write": 'ctx.editor.info(function() ctx.storage.set("late",1); fail() end)',
    "callback-read": 'ctx.storage.read("value",function(v) assert(v.value=="before"); fail() end)',
    "callback-value": 'ctx.storage.read("value",function(v) ctx.storage.set("seen",v.value) end)',
    "callback-order": '''
        ctx.storage.read("value",function(v) ctx.storage.set("seen",v.value) end)
        ctx.storage.set("value","later")
    ''',
    "two-callbacks": '''
        ctx.editor.info(function() ctx.storage.set("first",1) end)
        ctx.storage.set("middle",1)
        ctx.editor.info(function() fail() end)
    ''',
    "first-error": '''
        ctx.editor.info(function() fail() end)
        ctx.storage.set("middle",1)
        ctx.editor.info(function() ctx.storage.set("second",1) end)
    ''',
    "nested": '''
        ctx.editor.info(function()
            ctx.storage.set("one",1)
            ctx.editor.info()
            ctx.storage.set("two",2)
            fail()
        end)
    ''',
    "multiple-reads": '''
        ctx.storage.set("latest",ctx.storage.get("value"))
        ctx.storage.set("value", "new")
        ctx.storage.set("late",ctx.storage.get("value"))
        fail()
    ''',
    "prior-callback": '''
        ctx.editor.info(function() fail() end)
        ctx.storage.set("middle",1)
        ctx.editor.info()
    ''',
    "prior-callback-read": '''
        ctx.editor.info(function() ctx.storage.set("late","callback") end)
        ctx.storage.set("middle",1)
        ctx.storage.set("observed",ctx.storage.get("late"))
    ''',
    "await-after-start": '''
        ctx.editor.info(function() ctx.storage.set("first",1) end)
        ctx.storage.set("second",2)
        ctx.editor.info()
        ctx.storage.set("third",3)
        fail()
    ''',
    "callback-state": '''
        local value="initial"
        ctx.editor.info(function() value="ran" end)
        ctx.editor.info()
        ctx.storage.set("order",value)
    ''',
    "read-from-callback": '''
        ctx.editor.info(function()
            ctx.storage.set("order",ctx.storage.get("after"))
        end)
    ''',
    "nested-callback": '''
        ctx.editor.info(function()
            ctx.storage.set("nested",true)
            ctx.editor.info(function() fail() end)
            ctx.storage.set("late",true)
        end)
    ''',
    "callback-then-error": '''
        ctx.editor.info(function() ctx.storage.set("seen",true) end)
        ctx.storage.set("between",true)
        ctx.editor.info()
        fail()
    ''',
    "callback-read-old": '''
        ctx.editor.info(function()
            ctx.storage.set("seen",ctx.storage.get("value"))
            fail()
        end)
        ctx.storage.set("value","later")
    ''',
    "callback-read-after": '''
        ctx.editor.info(function()
            ctx.storage.set("seen",ctx.storage.get("value"))
        end)
        ctx.storage.set("value","later")
    ''',
    "deferred": '''
        ctx.workspace.list_directory(".",function() fail() end)
        ctx.storage.set("since",true)
    ''',
    "deferred-error": '''
        ctx.workspace.list_directory(".",function() ctx.storage.set("called",true) end)
        ctx.storage.set("since",true)
        fail()
    ''',
    "deferred-wait": '''
        ctx.workspace.list_directory(".")
        ctx.storage.set("late",true)
        fail()
    ''',
    "search-cancel": '''
        local id=ctx.workspace.search_content({pattern="needle",regex=false},function()
            ctx.storage.set("cancelled",true)
        end)
        ctx.workspace.cancel_search(id)
    ''',
    "cancel-failure": '''
        local id=ctx.workspace.search_content({pattern="needle",regex=false},function()
            ctx.storage.set("cancelled",true)
        end)
        ctx.storage.set("started",true)
        ctx.workspace.cancel_search(id)
        fail()
    ''',
    "many": 'for i=1,160 do ctx.storage.set("value",i) end',
}
SUCCESS = {
    "commit", "repeated", "callback-value", "callback-order", "many",
    "prior-callback-read", "callback-state", "read-from-callback",
    "callback-read-after", "search-cancel",
}


# A matching failure in both editors must not silently erase the baseline.
EXPECTED = {
    "direct": {"value": "original"},
    "prior-callback": {"value": "before"},
    "callback-order": {"value": "later", "after": "done", "seen": "before"},
    "callback-state": {"value": "before", "after": "done", "order": "ran"},
    "search-cancel": {"value": "before", "after": "done"},
}


def run(exe, reference, root, case):
    plugin = SOURCE.replace("BODY", CASES[case])
    with with_plugin(exe, reference, root, plugin) as (ed, stored):
        ed.send(":Baseline\r", frame=False)
        ed.sees("ReadyForOrder")
        assert stored("value") == "original"
        ed.send(":OrderTrial\r", frame=False)
        if case in SUCCESS:
            assert stored("after") == "done"
        else:
            ed.sees("stopped for this session")
        settle(ed, 0.15)
    if reference:
        records = json.loads((root / "config/red/preferences.json").read_bytes())["plugin_storage"]
        return {k.split(":", 1)[1]: v for k,v in records.items() if k.startswith("observe:")}
    return {
        f.stem.split(".", 1)[1]: json.loads(f.read_bytes())
        for f in (root / "state/red-k1").glob("plugin-observe.*.json")
    }


def compare(red, names, show):
    failed = 0
    for name in names:
        with tempfile.TemporaryDirectory(prefix="rk-order-", dir="/tmp") as folder:
            root = Path(folder)
            before = run(red, True, root / "rust", name)
            after = run(BINARY, False, root / "port", name)
            if name in EXPECTED:
                assert before == EXPECTED[name], (name, before)
            if before != after:
                failed += 1
            if before != after or show:
                print(name, "Rust", before, "K1", after)
    print(f"{len(names)-failed}/{len(names)} storage histories matched.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
