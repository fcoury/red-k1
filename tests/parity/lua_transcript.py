"""Replay live text-panel updates, changing actions, focus and owner events."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import with_plugin, BINARY, frame, difference, settle

PLUGIN = r"""
local red = require("red")
local id = "results"
local events = red.array()
local function command(name, run)
    red.command {name="Panel"..name, run=run}
end
local function initial()
    return {{id="first",key="Alt-u",label="First"}}
end
local function replacement()
    return {
        {id="next",key="Alt-u",label="Next",description="Next entry"},
        {id="done",key="Alt-y",label="Finish",compact_label="OK"},
        {id="more",key="Alt-p",label="Previous",show_in_header=false},
    }
end
local function open(composer, actions)
    red.ui.create_text_panel(id, {
        side="left",width=42,title="Notes",
        composer=composer and {placeholder="Ask",rows=3} or nil,
        header_actions=actions
    })
end
local function seed()
    red.ui.update_text_panel(id, {{id="body",kind="text",text="first\nπ and 🌊\nthird"}})
end
local function block(id,kind,text)
    return {id=id,kind=kind,text=text}
end
command("Turns",function()
    red.ui.update_text_panel(id, {
        block("first","user","Question one"),
        block("p1","agent","one 👋"),
        block("act","activity","checked"),
        block("p2","agent","continuation"),
        block("again","user","Question two"),
        block("p3","agent","two"),
    })
end)
command("MultiPrompt",function()
    red.ui.update_text_panel(id, {
        block("main","user","Look at this assumption near the end of the first sentence λ\nand then read this line"),
        {id="raw",kind="agent",format="markdown",text="One **bold** thing.\n\n- two"},
        block("hidden","queued","Not sent"),
    })
end)
command("NoPrompt",function()
    red.ui.update_text_panel(id, {
        block("agent","agent","A response without an owner"),
        block("queue","queued","Not sent"),
    })
end)
command("LongTurns",function()
    local transcript = {}
    for i=1,12 do
        table.insert(transcript,block("user"..i,"user","Question "..i))
        table.insert(transcript,block("agent"..i,"agent","Reply "..i))
    end
    red.ui.update_text_panel(id, transcript)
end)
command("Quote",function()
    red.ui.update_text_panel(id, {
        block("q","user","A question"),
        {id="body",kind="agent",format="markdown",text="> thing\n\n---\n\n+ hello\n+ second\n\n3. three\n4. four"},
        block("end","text","End")
    })
end)
command("NoAnswer",function()
    red.ui.update_text_panel(id, {
        block("first","user","Question one"),
        block("a","agent","one"),
        block("again","user","Unanswered"),
    })
end)
command("Key",function()
    red.ui.set_text_panel_actions(id,{
        {id="letter",key="r",label="Read"},
        {id="modified",key="Alt-z",label="Zoom"},
        {id="function",key="F6",label="List",show_in_header=false},
    })
end)
command("Open", function() open(false,nil) end)
command("Start", function() open(false,initial());seed() end)
command("Compose", function() open(true,initial());seed() end)
command("Plain", function() open(true,nil);seed() end)
command("Text", seed)
command("Markdown", function() red.ui.update_text_panel(id, {
    {id="a",kind="text",format="markdown",text="## Hi"},
    {id="body",kind="agent",format="markdown",text="This **is"}
}) end)
command("Rows", function()
    local rows={}
    for n=1,45 do table.insert(rows,"Line "..n) end
    red.ui.update_text_panel(id,{{id="body",kind="text",text=table.concat(rows,"\n")}})
end)
command("Add", function() red.ui.append_text_panel(id, "body", " and more 👋") end)
command("Finish", function() red.ui.append_text_panel(id, "body", " complete**.\n\n- one\n- two") end)
command("Lines", function() red.ui.append_text_panel(id, "body", "\nline a\nline b\nline c\nline d") end)
command("Another", function() red.ui.append_text_panel(id, "second", "Other *text*") end)
command("Empty", function() red.ui.append_text_panel(id, "empty", "") end)
command("Replace", function() red.ui.set_text_panel_actions(id,replacement()) end)
command("None", function() red.ui.set_text_panel_actions(id,red.array()) end)
command("Disable", function()
    red.ui.set_text_panel_actions(id,{{id="first",key="Alt-u",label="First",enabled=false}})
end)
command("Letters",function()
    red.ui.set_text_panel_actions(id,{
        {id="letter",key="j",label="Jump"},
        {id="one",key="Alt-e",label="Go"},
        {id="two",key="Alt-e",label="Other"},
    })
end)
command("Off",function() red.ui.set_text_panel_composer_state(id,false,"Disabled") end)
command("Hide", function() red.ui.set_panel_visible(id,false) end)
command("Show", function() red.ui.set_panel_visible(id,true) end)
command("Close", function() red.ui.close_panel(id) end)
command("Focus", function() red.ui.focus_panel(id) end)
command("Prompt", function() red.ui.focus_text_panel_composer(id) end)
command("Restore", function() red.ui.restore_panel_focus(id) end)
command("Report", function(ctx)
    ctx.storage.set("report",{events=events,panels=ctx.editor.state().panels,source=ctx.buffers.text()})
    ctx.ui.message("report ready")
end)
red.on("panel:event:results", function(ctx, ev)
    table.insert(events,ev)
end)
"""
CASES = {
    "first-chunk": "Open Add",
    "next-chunk": "Open Add Add Finish",
    "append": "Open Text Add",
    "lines": "Open Text Lines Lines",
    "markdown": "Open Markdown Finish",
    "markdown-second": "Open Markdown Another",
    "empty": "Open Empty",
    "clear": "Open Add Text",
    "hidden": "Start Hide Add Show",
    "hidden-restore": "Start Hide Restore",
    "hidden-focus": "Start Hide Focus",
    "restore": "Start Restore Out",
    "restore-open": "Open Text Restore Out",
    "restore-pos": "Start Focus Down Right Out Restore Out",
    "long": "Open Rows Lines",
    "scrolled": "Open Rows Focus Top Out Lines Restore Out",
    "tail": "Open Rows Focus Bottom Out Lines Restore Out",
    "offscreen": "Open Rows Focus Top Down Right Out Add Focus Out",
    "absent": "Add Replace Restore",
    "after-close": "Start Close Add Replace Restore",
    "actions": "Open Text Replace",
    "actions-change": "Start Replace",
    "actions-none": "Start None",
    "actions-disabled": "Start Disable",
    "actions-reopen": "Start Replace Close Start",
    "initial-key": "Start Focus First Out",
    "new-key": "Start Replace Focus FinishKey Out",
    "reused-key": "Start Replace Focus First Out",
    "disabled-key": "Start Disable Focus First Out",
    "cleared-key": "Start None Focus First Out",
    "compose": "Compose",
    "compose-append": "Compose Add",
    "compose-actions": "Compose Replace",
    "compose-none": "Compose None",
    "compose-disabled": "Compose Disable",
    "compose-restore": "Compose Prompt Type Out Restore Out",
    "compose-scroll": "Compose Focus Down Out Restore Out",
    "compose-new": "Compose Replace Prompt FinishKey Out",
    "compose-hidden": "Compose Replace Prompt HiddenKey Out",
    "compose-old": "Compose Replace Prompt First Out",
    "plain-actions": "Plain Replace",
    "key-simple": "Open Text Key Focus Letter Out",
    "key-fn": "Open Text Key Focus Function Out",
    "key-alt": "Open Text Key Focus Modified Out",
    "key-scroll": "Open Rows Key Focus Top Modified Out",
    "key-bottom": "Open Rows Key Focus Bottom Modified Out",
    "compose-submit": "Compose Prompt Type Submit Out",
    "compose-blank": "Compose Prompt Submit Out",
    "compose-cancel": "Compose Prompt Type Esc Esc Out",
    "compose-tab": "Compose Prompt Type Tab Down Out Restore Out",
    "copy-turn": "Open Turns Focus Copy Out Paste",
    "copy-bottom": "Open Turns Focus Bottom Copy Out Paste",
    "copy-whole": "Open Turns Focus All Out Paste",
    "copy-alone": "Open Markdown Focus Copy Out Paste",
    "copy-alternate": "Open Turns Focus FinishKey Out Paste",
    "copy-none": "Open NoAnswer Focus Bottom Copy Out",
    "copy-plain": "Open Text Focus Copy Out",
    "copy-scrolled": "Open Rows Focus All Out Paste",
    "copy-none-retain": "Yank Open NoAnswer Focus Bottom Copy Out Paste",
    "copy-whole-retain": "Yank Open Turns Focus All Out Paste",
    "click-change": "Start Replace ClickNext Out",
    "click-finish": "Start Replace ClickFinish Out",
    "click-cleared": "Start None ClickFinish Out",
    "click-disabled": "Start Disable ClickFinish Out",
    "compose-click": "Compose Replace ClickBottom Out",
    "compose-disabled-restore": "Compose Prompt Type Out Off Restore Out",
    "compose-disabled-prompt": "Compose Off Prompt",
    "compose-disabled-short": "Compose Off Focus First Out",
    "compose-disabled-input": "Compose Off Focus Down Out",
    "key-priority": "Start Letters Focus Down Out",
    "key-duplicate": "Start Letters Focus Other Out",
    "key-raw": "Start Focus Function Out",
    "key-raw-modified": "Start Focus Modified Out",
    "compose-key": "Compose Prompt Word Left Bksp RightOne Out",
    "compose-motion": "Compose Prompt Word Esc MoveStart MoveEnd Out",
    "compose-undo": "Compose Prompt Word Esc Undo Out",
    "compose-redo": "Compose Prompt Word Esc Undo Redo Out",
    "compose-undo-delete": "Compose Prompt Word Esc Undo Cut Submit Out",
    "compose-undo-replace": "Compose Prompt Word Esc Undo Overwrite Submit Out",
    "compose-undo-left": "Compose Prompt Word Esc Undo Left Cut Submit Out",
    "compose-undo-type": "Compose Prompt Word Esc Undo Insert Submit Out",
    "compose-redo-delete": "Compose Prompt Word Esc Undo Redo Cut Submit Out",
    "compose-redo-left": "Compose Prompt Word Esc Undo Redo Left Cut Submit Out",
    "compose-redo-type": "Compose Prompt Word Esc Undo Redo Insert Submit Out",
    "compose-undo-emoji": "Compose Prompt Emoji Esc Undo Cut Submit Out",
    "turn-copy-answer": "Open Turns Focus TurnMenu ArrowDown Submit Out Paste",
    "turn-copy-prompt": "Open Turns Focus TurnMenu Submit Out Paste",
    "turn-copy-second": "Open Turns Focus Bottom TurnMenu Submit Out Paste",
    "turn-copy-latest": "Compose Turns Focus Bottom TurnMenu ArrowDown Submit Out Paste",
    "turn-none": "Open NoAnswer Focus Bottom TurnMenu Esc Out",
    "turn-no-cursor": "Open Text Focus TurnMenu Out",
    "turn-off": "Compose Turns Off Focus TurnMenu Esc Out",
    "turn-close": "Open Turns Focus TurnMenu Esc Out",
    "turn-filter": "Open Turns Focus TurnMenu NoMatch Back Back Back ArrowDown Submit Out Paste",
    "turn-reuse": "Compose Turns Focus TurnMenu ReuseText Submit Out",
    "turn-reuse-second": "Compose Turns Focus Bottom TurnMenu ReuseText Submit Out",
    "turn-reuse-default": "Compose Turns Prompt Type Tab TurnMenu ReuseText Submit Submit Out",
    "turn-reuse-esc": "Compose Turns Prompt Type Tab TurnMenu ReuseText Submit Esc Out",
    "turn-reuse-reject": "Compose Turns Prompt Type Tab TurnMenu ReuseText Submit Reject Out",
    "turn-reuse-accept": "Compose Turns Prompt Type Tab TurnMenu ReuseText Submit Confirm Out",
    "turn-reuse-confirm": "Compose Turns Prompt Type Tab TurnMenu ReuseText Submit Left Submit Out",
    "turn-reuse-undo": "Compose Turns Prompt Type Tab TurnMenu ReuseText Submit Confirm Esc Undo Out",
    "turn-reuse-redo": "Compose Turns Prompt Type Tab TurnMenu ReuseText Submit Confirm Esc Undo Redo Out",
    "turn-reuse-submit": "Compose Turns Prompt Type Tab TurnMenu ReuseText Submit Confirm Submit Out",
    "turn-reuse-combined": "Compose Turns Prompt Type Tab TurnMenu ReuseText Submit Confirm Word Esc Undo Out",
    "turn-reuse-same": "Compose Turns Focus TurnMenu ReuseText Submit Tab TurnMenu ReuseText Submit Out",
    "turn-reuse-version": "Compose Turns Focus TurnMenu ReuseText Submit Esc Undo Out",
    "turn-menu-help": "Open Turns Focus TurnMenu Help Esc Esc Out",
    "turn-confirm-help": "Compose Turns Prompt Type Tab TurnMenu ReuseText Submit Help Esc Esc Out",
    "turn-multi": "Compose MultiPrompt Focus TurnMenu ReuseText Submit Out",
    "turn-queued": "Open MultiPrompt Focus Bottom TurnMenu Submit Out Paste",
    "turn-markdown": "Open MultiPrompt Focus Bottom TurnMenu ArrowDown Submit Out Paste",
    "turn-no-prompt": "Open NoPrompt Focus Bottom TurnMenu Out",
    "turn-end": "Open LongTurns Focus Bottom TurnMenu Submit Out Paste",
    "turn-start": "Open LongTurns Focus Top TurnMenu ArrowDown Submit Out Paste",
    "turn-next": "Open LongTurns Focus Top Down Down TurnMenu ArrowDown Submit Out Paste",
    "turn-repeat": "Compose LongTurns Focus Bottom TurnMenu ReuseText Submit Tab TurnMenu ReuseText Submit Out",
    "turn-pointer": "Open Turns Focus TurnMenu ChooseAnswer Out Paste",
    "turn-unanswered": "Open NoAnswer Focus Bottom TurnMenu Submit Out Paste",
    "turn-quote": "Open Quote Focus Bottom Out",
    "turn-compact": "Compose Turns Prompt Type Tab TurnMenu ReuseText Submit Reject Out",
    "turn-overflow": "Compose Turns Prompt Type Tab TurnMenu ReuseText Submit Confirm Out",
}
KEYS = {
    "Down": "j",
    "Right": "ll",
    "Out": "\x17l",
    "Top": "gg",
    "Bottom": "G",
    "Type": "local 👋",
    "First": "\x1bu",
    "FinishKey": "\x1by",
    "HiddenKey": "\x1bp",
    "Letter": "r",
    "Function": "\x1b[17~",
    "Modified": "\x1bz",
    "Submit": "\r",
    "Esc": "\x1b",
    "Tab": "\t",
    "Copy": "y",
    "TurnMenu": "m",
    "ChooseAnswer": "\x1b[<0;40;10M\x1b[<0;40;10m\x1b[<0;40;10M\x1b[<0;40;10m",
    "ArrowDown": "\x1b[B",
    "ReuseText": "reu",
    "Confirm": "y",
    "Reject": "n",
    "Help": "\x1bOP",
    "NoMatch": "zzz",
    "Back": "\x7f",
    "All": "Y",
    "Paste": "p",
    "Yank": "yw",
    "ClickNext": "\x1b[<0;29;1M\x1b[<0;29;1m",
    "ClickFinish": "\x1b[<0;37;1M\x1b[<0;37;1m",
    "ClickBottom": "\x1b[<0;5;23M\x1b[<0;5;23m",
    "Other": "\x1be",
    "Word": "abc",
    "Left": "\x1b[D",
    "Bksp": "\x7f",
    "RightOne": "\x1b[C",
    "MoveStart": "0",
    "MoveEnd": "$",
    "Undo": "u",
    "Redo": "\x12",
    "Cut": "x",
    "Overwrite": "rZ",
    "Insert": "iQ",
    "Emoji": "β👋q",
}


def run(exe, reference, root, steps, size=(132, 25)):
    screens = []
    with with_plugin(exe, reference, root, PLUGIN, content="one\ntwo\n") as (ed, read):
        ed.resize(*size)
        settle(ed, 0.2)
        for step in steps.split():
            ed.send(KEYS.get(step, ":Panel" + step + "\r"), frame=False)
            settle(ed, 0.16)
            screens.append((step, frame(ed)))
        ed.send(":PanelReport\r", frame=False)
        ed.sees("report ready")
        result = read("report")
        if "Paste" not in steps:
            assert result["source"]["text"] == "one\ntwo\n", result
        return screens, result


def check_turn(name, report):
    multiline = "Look at this assumption near the end of the first sentence λ\nand then read this line"
    events = report["events"]
    prompts = [e["text"] for e in events if e["action"] == "submit"]
    assert prompts == (["Question one"] if name == "turn-reuse-submit" else []), (name, events)
    pasted = {
        "turn-copy-prompt": "Question one",
        "turn-copy-second": "Question two",
        "turn-copy-answer": "one 👋\n\ncontinuation",
        "turn-copy-latest": "two",
        "turn-queued": multiline,
        "turn-markdown": "One **bold** thing.\n\n- two",
        "turn-end": "Question 12",
        "turn-start": "Reply 1",
        "turn-next": "Reply 2",
        "turn-pointer": "one 👋\n\ncontinuation",
        "turn-unanswered": "Unanswered",
        "turn-filter": "one 👋\n\ncontinuation",
    }
    text = "o" + pasted.get(name, "") + "ne\ntwo\n"
    assert report["source"]["text"] == text, (name, report)
    if name in ("turn-compact", "turn-overflow"):
        views = [e["text"] for e in events if e["action"] == "view"]
        assert views == ["hidden", "visible", "hidden"], views
    panel = report["panels"]["panels"][0]["text"]
    if name in ("turn-queued", "turn-markdown"):
        assert panel["cursor"] == 110, panel
    draft = panel.get("composer")
    if draft is None:
        assert not CASES[name].startswith("Compose"), name
        return False
    expected = ""
    if name in ("turn-reuse", "turn-reuse-accept", "turn-reuse-confirm", "turn-reuse-redo",
                "turn-reuse-same", "turn-overflow"):
        expected = "Question one"
    if name == "turn-reuse-second":
        expected = "Question two"
    if name == "turn-multi":
        expected = multiline
    if name == "turn-repeat":
        expected = "Question 12"
    if name in ("turn-reuse-undo", "turn-reuse-default", "turn-reuse-esc", "turn-reuse-reject",
                "turn-confirm-help", "turn-compact"):
        expected = "local 👋"
    if name == "turn-reuse-combined":
        expected = "Question oneab"
    assert draft == {"text": expected, "cursor": len(expected)}, (name, draft)
    return True


def check_draft(name, rust, k1):
    if name.startswith("turn-"):
        has_draft = check_turn(name, rust)
        assert has_draft == check_turn(name, k1)
        return has_draft
    if not (name.startswith("compose") or name == "plain-actions"):
        return False
    left = rust["panels"]["panels"][0]["text"]
    right = k1["panels"]["panels"][0]["text"]
    assert right["composer"] == left["composer"], (name, left, right)
    draft = left["composer"]
    expected = {
        "compose-key": "ac",
        "compose-motion": "abc",
        "compose-undo": "ab",
        "compose-redo": "abc",
    }
    if name in ("compose-restore", "compose-cancel", "compose-tab", "compose-disabled-restore"):
        expected[name] = "local 👋"
    assert draft["text"] == expected.get(name, ""), (name, draft)
    assert 0 <= draft["cursor"] <= len(draft["text"])
    submitted = {
        "compose-undo-delete": "ab",
        "compose-undo-replace": "ab",
        "compose-undo-left": "a",
        "compose-undo-type": "abQ",
        "compose-redo-delete": "abc",
        "compose-redo-left": "ab",
        "compose-redo-type": "abcQ",
        "compose-undo-emoji": "β👋",
        "compose-submit": "local 👋",
    }
    if name in submitted:
        for report in (rust, k1):
            values = [event["text"] for event in report["events"] if event["action"] == "submit"]
            assert values == [submitted[name]], (name, values)
    return True


def compare(red, names, show):
    frames = bad = wrong = events = drafts = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-stream-") as tmp:
            root = Path(tmp).resolve() / "home"
            size = {"turn-compact": (72, 18), "turn-overflow": (58, 18)}.get(name, (132, 25))
            expected, a = run(red, True, root, CASES[name], size)
            root.rename(root.with_name("reference"))
            actual, b = run(BINARY, False, root, CASES[name], size)
            for (step, left), (_, right) in zip(expected, actual, strict=True):
                frames += 1
                if why := difference(left, right):
                    bad += 1
                    print(name, step, why)
            events += len(a["events"])
            if check_draft(name, a, b):
                drafts += 1
            wrong += a != b
            if show or a != b:
                print(name, "Rust", a, "K1", b)
    print(
        f"{frames-bad}/{frames} styled grids, {len(names)-wrong}/{len(names)} reports, "
        f"{events} reference events, {drafts} owner drafts."
    )
    if bad or wrong:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    parser.add_argument(
        "--strict", action="store_true", help="Retained for compatibility. Every comparison includes drafts."
    )
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
