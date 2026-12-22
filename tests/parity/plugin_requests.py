"""Compare request handles across Lua plugins, reloads and delayed replies."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin
from symbols import SOURCE, records, server_options

CASES = {
    "plain": ["observe", "observe"],
    "symbol-config": ["observe", "observe"],
    "symbol-launch": ["observe", "symbols", "observe", "symbols", "observe"],
    "ordered": ["observe", "zulu", "alpha", "observe"],
    "reversed": ["zulu", "observe", "alpha"],
    "aliases": ["observe", "zulu", "alpha"],
    "disabled": ["alpha", "observe", "zulu"],
    "delayed": ["observe", "alpha", "zulu", "observe"],
    "cancelled": ["alpha", "zulu", "observe"],
    "reload": ["observe", "zulu", "reload", "alpha", "observe", "zulu"],
    "loaded-later": ["observe", "zulu", "observe"],
    "activate": ["alpha", "observe", "zulu"],
    "ready": ["alpha", "observe", "zulu"],
    "pending": [], "pending-reload": [], "pending-reject": [],
}
PROGRAM = r'''
local red = require("red")
local readers = red.array()
local initial = {}
local function read(ctx, event, id)
    table.insert(readers, id)
    assert(event.value == "red.json")
end
READERS
INITIAL
red.command{name="RunTAG", args={key="string"}, run=function(ctx, args)
    local record = {readers=readers, initial=initial, generation=GEN}
    local left = 2
    local function done()
        left = left - 1
        if left > 0 then return end
        ctx.storage.set(args.key, record)
        ctx.ui.message("TAG "..args.key.." received "..record.info.." and "..record.later)
    end
    record.info = ctx.editor.info().request_id
    record.issued = ctx.editor.info(function(data, id)
        assert(record.issued == id and data.request_id == id)
        record.callback = id
        done()
    end)
    if CANCEL then
        record.cancelled = ctx.workspace.search_content({pattern="needle",regex=false}, function()
            error("cancelled request was delivered")
        end)
        ctx.workspace.cancel_search(record.cancelled)
    end
    local function loaded(data, id)
        assert(id == record.later)
        record.received = id
        done()
    end
    record.later = DEFER and ctx.workspace.list_directory(".", loaded) or ctx.config.read("cwd", loaded)
end}
'''
HOOK = '''function(ctx)
    initial.issued = ctx.editor.info(function(data,id)
        assert(data.request_id == id and initial.issued == id)
        initial.callback = id
    end)
end)'''


def source(case, tag, generation=1):
    readers = 0 if case == "plain" else (2 if tag == "observe" else 1)
    hook = ""
    if case == "activate":
        hook = 'red.lifecycle("activate", ' + HOOK
    if case == "ready":
        hook = 'red.on("editor:ready", ' + HOOK
    return (PROGRAM.replace("TAG", tag).replace("GEN", str(generation))
            .replace("READERS", 'red.configure("theme", read)\n' * readers)
            .replace("INITIAL", hook)
            .replace("DEFER", str(case == "delayed").lower())
            .replace("CANCEL", str(case == "cancelled").lower()))


HOLD = r'''
local red = require("red")
local generation = GEN
red.command{name="Hold", args={key="string"}, run=function(ctx, args)
    local sent, received
    sent = ctx.lsp.references(false, function(reply, id)
        assert(not received and sent == id)
        received = true
        ctx.storage.set(args.key, {generation=generation, id=id, payload=reply})
        ctx.ui.message("Received "..args.key.." "..id)
    end)
    ctx.storage.set("issue"..args.key, {generation=generation, id=sent})
    ctx.ui.message("Issued "..args.key.." "..sent)
end}
red.command{name="Active", run=function(ctx)
    ctx.ui.message("Current "..generation.." "..ctx.editor.info().request_id)
end}
'''


def pending(exe, reference, root, case):
    work = root / "work"
    cfg = root / ("config/red" if reference else "config/red-k1")
    generation = 2 if case == "pending-reload" else 1
    frames, replies = [], []
    with with_plugin(exe, reference, root, HOLD.replace("GEN", "1"), name="sample.rs",
                     content=SOURCE, options=server_options("ref-late")) as (ed, stored):
        ed.wait((work / "opened").exists)
        try:
            ed.send(":Hold key=first\r", frame=False)
            ed.sees("Issued first 2")
            ed.wait((work / "blocked").exists)
            frames.append(frame(ed))
            if case != "pending":
                update = HOLD.replace("GEN", "2") if generation == 2 else "local = broken"
                (cfg / "observe.lua").write_text(update)
                # A rejected replacement retains the original worker.
                ed.pump_for(0.8)
            ed.send(":Active\r", frame=False)
            ed.sees(f"Current {generation} 3")
            frames.append(frame(ed))
        finally:
            (work / "release").touch()
        if generation == 1:
            ed.sees("Received first 2")
            replies.append(stored("first"))
            frames.append(frame(ed))
        ed.send(":Hold key=second\r", frame=False)
        ed.sees("Received second 4")
        settle(ed, 0.15)
        frames.append(frame(ed))
        assert stored("issuefirst") == {"generation": 1, "id": 2}
        assert stored("issuesecond") == {"generation": generation, "id": 4}
        replies.append(stored("second"))
        assert replies[-1]["generation"] == generation and replies[-1]["id"] == 4
        assert all(item["payload"]["ok"] and item["payload"]["total"] == 1 for item in replies)
        if generation == 2:
            # The server processes both calls in order. By the second reply
            # a stale callback would already have published the first key.
            if reference:
                data = json.loads((cfg / "preferences.json").read_bytes())
                assert "observe:first" not in data["plugin_storage"]
            else:
                assert not (root / "state/red-k1/plugin-observe.first.json").exists()
        wire = [m["params"] for m in records(work) if m.get("method") == "textDocument/references"]
        assert len(wire) == 2
        return frames, (replies, wire)


def run(exe, reference, root, case):
    if case.startswith("pending"):
        return pending(exe, reference, root, case)
    cfg = root / ("config/red" if reference else "config/red-k1")

    def setup(work, config):
        if case in ("plain", "symbol-config", "symbol-launch"):
            return
        # Vary both declaration order and file names. Only the configured
        # plugin names should affect startup order.
        names = ["zulu", "alpha"]
        if case == "reversed":
            names.reverse()
        for tag in names:
            stem = ("aa" if tag == "zulu" else "zz") if case == "aliases" else tag
            path = config / (stem + ".lua")
            path.write_text(source(case, tag))
            with (config / "config.toml").open("a") as out:
                out.write(f"{tag}={json.dumps(str(path))}\n")
        if case == "loaded-later":
            # Put just this command in a package with lazy activation.
            folder = config / "late"
            folder.mkdir()
            old = config / "zulu.lua"
            new = folder / old.name
            old.rename(new)
            (folder / "package.json").write_text('{"name":"zulu","activation_events":["onCommand:Runzulu"]}')
            settings = config / "config.toml"
            settings.write_text(settings.read_text().replace(str(old), str(new)))

    frames, reports = [], []
    options = ['disabled_plugins=["lsp_symbols"]'] if case in ("plain", "disabled") else []
    with with_plugin(exe, reference, root, source(case, "observe"), options=options, setup=setup) as (ed, _):
        generation = 1
        for i, tag in enumerate(CASES[case]):
            if tag == "symbols":
                ed.send(":LspDocumentSymbols\r", frame=False)
                settle(ed, 0.35)
                frames.append(frame(ed))
                continue
            if tag == "reload":
                generation += 1
                (cfg / "observe.lua").write_text(source(case, "observe", generation))
                ed.pump_for(0.8)
                continue
            key = f"trace{i}"
            ed.send(f":Run{tag} key={key}\r", frame=False)
            ed.sees(f"{tag} {key} received")
            settle(ed, 0.12)
            if reference:
                data = json.loads((cfg / "preferences.json").read_bytes())
                record = data["plugin_storage"][f"{tag}:{key}"]
            else:
                record = json.loads((root / f"state/red-k1/plugin-{tag}.{key}.json").read_bytes())
            assert record["generation"] == (generation if tag == "observe" else 1)
            assert record["info"] < record["issued"] < record["later"]
            if "cancelled" in record:
                assert record["issued"] < record["cancelled"] < record["later"]
            reports.append(record)
            frames.append(frame(ed))
    return frames, reports


def compare(red, cases):
    failed = count = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-ids-", dir="/tmp") as tmp:
            home = Path(tmp).resolve() / "home"
            left, expected = run(red, True, home, case)
            home.rename(home.with_name("previous"))
            right, actual = run(BINARY, False, home, case)
            assert actual == expected, (case, expected, actual)
            for i, (a, b) in enumerate(zip(left, right, strict=True)):
                count += 1
                if diff := difference(a, b):
                    print(case, i, diff)
                    failed += 1
    print(f"{len(cases)} request histories, {count-failed}/{count} styled screens matched.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
