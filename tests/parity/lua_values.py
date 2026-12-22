"""Compare the same Red Lua helpers in offline commands and real terminal workers."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

PRELUDE = r'''
local red=require("red")
local u=red.util
local null=red.json.null
local function row(...)
    local out=red.array()
    for i=1,select("#",...) do
        local v=select(i,...)
        if v==nil then v=null end
        table.insert(out,v)
    end
    return out
end
local function rgb(r,g,b) return {Rgb={r=r,g=g,b=b}} end
local function sample(ctx)
'''
CASES = {
    "Arity": r'''
        local function arity(...) return select("#",...) end
        return row(arity(ctx.editor.refresh()),arity(ctx.ui.message("live")),arity(ctx.ui.warn("test")),
            arity(ctx.time.now()),arity(ctx.storage.get("missing")),arity(ctx.color.is_light("#123456")),
            arity(ctx.diff.preview("plain")),arity(ctx.on("cursor:moved",function() end)))
    ''',
    "Present": r'''
        return row(u.present(),u.present(nil),u.present(null),u.present(false),u.present(0),u.present(""),
            u.present({}),u.present(red.array()))
    ''',
    "Get": r'''
        local record={settings={dark=false,id=23},items={1,2},empty=null}
        return row(u.get(record,"settings","id"),u.get(record,"settings","dark"),u.get(record,"items",2),
                   u.get(record,"missing","x"),u.get(record,"empty"),u.get(7,"value"),u.get(record))
    ''',
    "Kinds": r'''
        return row(u.kind({type="t",session_update="u",kind="k"}),u.kind({session_update="u",kind="k"}),
                   u.kind({kind="k",["$case"]="c"}),u.kind({["$case"]="c"}),u.kind(false),u.kind({}))
    ''',
    "Coerce": r'''
        local result=red.array()
        for _,v in ipairs({false,true,0,12,-2.5,"","9.8","bad","0x1f",{},"雪",null}) do
            table.insert(result,row(u.boolean(v,true),u.text(v,"none"),u.integer(v,-11)))
        end
        return result
    ''',
    "Copy": r'''
        local a={one={k=1},enabled=false,items={"a","b"}}
        local b=u.copy(a)
        local equal=u.equal(a,b)
        b.one.k=2
        b.enabled=true
        return row(equal,u.equal(a,b),a.one.k,a.enabled,b.enabled,u.equal({a={b=1}},{a={b=1}}),
                   u.equal({1,2},{2,1}),u.equal({},red.array()),u.equal(null,nil))
    ''',
    "Size": r'''
        return row(u.length("雪é🌊"),u.length(""),u.length(null),u.length({x=true,a=2,b=3}),
                   u.length({1,2,x="y"}),u.length(red.array()),u.length(false))
    ''',
    "Slices": r'''
        local result=red.array()
        local text="a🌊é雪"
        for i=-7,8 do
            table.insert(result,row(i,u.char_at(text,i),u.slice(text,i),u.slice(text,i,-1),u.slice(text,0,i)))
        end
        return result
    ''',
    "Prefix": r'''
        local result=red.array()
        for _,part in ipairs({"","á","áé","é","-","雪",".+","missing"}) do
            local text="áé-雪"
            table.insert(result,row(u.starts_with(text,part),u.ends_with(text,part),
                                    u.strip_prefix(text,part),u.strip_suffix(text,part)))
        end
        return result
    ''',
    "Split": r'''
        local result=red.array()
        for _,text in ipairs({"","::","a::b","::a::","::🌊::::é","abc","a.+b"}) do
            table.insert(result,row(u.split_once(text,"::"),u.rsplit_once(text,"::"),u.split(text,"::"),
                                    u.replace(text,"::","/"),u.replace(text,".+","!")))
        end
        return result
    ''',
    "Words": r'''
        return row(u.words(""),u.words("  a\tb\nc\r\nd "),u.words("雪　🌊 a b"),u.words("don't stop"))
    ''',
    "List": r'''
        local a={1,2,1,3}
        local b=u.append(a,4)
        local c=u.extend(b,{5,6})
        return row(a,b,c,b==c,u.reversed(a),u.slice(a,1,3),u.without(a,1),u.without({1,1},1),
                   u.contains(a,3),u.contains(a,"3"),u.contains("abc",""),u.contains("x.+y",".+"))
    ''',
    "Color": r'''
        local out=red.array()
        for _,arg in ipairs({"#000000","#FFFFFF","#d1c0c0","#bcbbbb","#abcdef80",rgb(12,45,200),
            {Rgba={r=1,g=150,b=245,a=50}}}) do
            table.insert(out,row(red.color.is_light(arg),red.color.blend(arg,rgb(18,55,73),0.5)))
        end
        return out
    ''',
    "ColorForms": r'''
        local out=red.array()
        for _,arg in ipairs({"bad","white","blue","#fff","#0a0","#ffffffextra","#12345678","##112233",{},
            {Rgb={r=-1,g=0,b=0}},{Rgb={r=2,g=3,b=256}},false}) do
            table.insert(out,row(red.color.is_light(arg),red.color.blend(arg,"#000000",0.5)))
        end
        return out
    ''',
    "DirectColor": r'''
        return row(red.color.blend({Rgb={r=41,g=55,b=221}}, "#112233", 0.7))
    ''',
    "Blend": r'''
        local out=red.array()
        for _,amount in ipairs({-1,0,0.01,0.25,0.5,0.9,1,2}) do
            table.insert(out,red.color.blend(rgb(255,1,4),rgb(0,9,252),amount))
        end
        return row(out,red.color.blend("#123456","#abcdef"),red.color.blend("#123456","invalid",0.7))
    ''',
    "Diff": r'''
        local out=red.array()
        for _,patch in ipairs({"","a\r\nb\r\n","\n","-outside\n+header\r",
            "diff --git a b\n--- a\n+++ b\n@@ -1 +1 @@\n-old\n+new\n+\n line\n",
            "@@ a\n--x\n+x\n...🔥\ndiff --git c d\n--- c\n+++ d\n@@ b\n+a\n-a\n"}) do
            table.insert(out,red.diff.preview(patch))
        end
        return out
    ''',
    "Truncated": r'''
        return row(red.diff.preview(string.rep("a\n",1000)),red.diff.preview("@@ x\n" ..
            string.rep("+line\n",1001) .. "-removed\n"))
    ''',
    "Log": r'''
        red.log("local value", {result="sample"})
        return row("logged",true)
    ''',
}
END = r'''
end
red.command {name="Values",run=function(ctx)
    local result=sample(ctx)
    ctx.storage.set("record",result)
    local stored=ctx.storage.get("record")
    assert(u.equal(stored,result))
    ctx.ui.message("Values stored")
    return result
end}
'''


def offline(exe, root, source):
    path = root / "values.lua"
    path.write_text(source)
    result = subprocess.run([exe, "plugin", "try", path, "Values", "--json"], cwd=root,
                            env={"HOME": str(root), "PATH": "/usr/bin:/bin", "XDG_CONFIG_HOME": str(root)},
                            text=True, capture_output=True, timeout=15)
    assert not result.returncode, (result.stderr, result.stdout[:220])
    data = json.loads(result.stdout)["data"]
    assert data["result"] is not None and data["finished"] and not data["pending"], data
    return data, result.stderr


def run(exe, reference, root, name):
    source = PRELUDE + CASES[name] + END
    result, stderr = offline(exe, root.parent, source)
    with with_plugin(exe, reference, root, source) as (ed, stored):
        ed.send(":Values\r", frame=False)
        ed.sees("Values stored")
        settle(ed, 0.18)
        value = stored("record")
        assert value == result["result"], (name, value, result["result"])
        return result, stderr, frame(ed)


def compare(red, names):
    matched = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-values-") as tmp:
            home = Path(tmp).resolve() / "home"
            result, err, screen = run(red, True, home, name)
            home.rename(home.with_name("rust"))
            other, stderr, port = run(BINARY, False, home, name)
            diff = difference(screen, port)
            wrong = [k for k in result.keys() | other.keys() if result.get(k) != other.get(k)]
            if not diff and not wrong and err == stderr:
                matched += 1
            else:
                print(name, diff, wrong, err, stderr)
                for key in wrong:
                    print(key, repr(result.get(key))[:1800], repr(other.get(key))[:1800])
    print(f"{matched}/{len(names)} offline replies, stored values and live Lua grids matched.")
    if matched != len(names):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
