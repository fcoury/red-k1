"""Compare full editor tool reply envelopes and the editor after each turn."""

import argparse
import json
from pathlib import Path
import re
import sys
import time
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conversation import BINARY, messages, setup, terminal, wait
from agent_plugins_test import command_plugin, commands, drafts, help_requests, install_drafts, overlay
from agent_tools_test import (
    boundaries, directories, filtered, guards, navigation, notes, overlapping, pages, reads, replies, request, workspace,
)


SEQUENCES = dict(navigation=navigation, boundaries=boundaries, notes=notes,
                 overlapping=overlapping, guards=guards, plugin_help=help_requests,
                 plugin_check=drafts, plugin_overlay=overlay, plugin_commands=commands)


def with_local_ids(data):
    # Preserve the identity relation between adds, links, current state,
    # errors and dismissals. Only rewrite IDs issued in this turn.
    ids = {}
    turns = set()
    for packet in data:
        payload = packet["result"]["contentItems"][0]["text"]
        if not isinstance(payload, dict):
            continue
        field = payload.get("annotations")
        if isinstance(field, list):
            for item in field:
                uid = item["id"]
                assert UUID(uid).version == 4 and uid not in ids
                assert item["href"] == f"red://annotation/{uid}"
                ids[uid] = f"$NOTE{len(ids)}"
        elif isinstance(field, dict) and field["current"]:
            note = field["current"]
            assert note["id"] in ids
            assert note["session_id"] == "local-session"
            assert UUID(note["turn_id"]).version == 4
            turns.add(note["turn_id"])
        for uid in payload.get("dismissed", []):
            assert uid in ids
    assert len(turns) <= 1 and not turns.intersection(ids)
    text = json.dumps(data, ensure_ascii=False)
    for uid in turns:
        text = text.replace(uid, "$TURN")
    for uid, name in ids.items():
        text = text.replace(uid, name)
    return text


def normalize_drafts(data):
    # Each check has a fresh working directory. Keep all source names,
    # line numbers and traceback frames, including Lua's shortened paths.
    temp = re.compile(r"(?:\.\.\.[^:\n]*?/\.tmp[\w-]+|/(?:var|tmp|private)/[^:\n]*?/(?:\.tmp|red-plugin-)[\w-]+)(?=/)")
    for packet in data:
        result = packet["result"]["contentItems"][0]["text"]
        if "diagnostic" in result:
            result["diagnostic"] = temp.sub(".", result["diagnostic"])
        report = result.get("report", {})
        if "entry" in report:
            report["entry"] = temp.sub(".", report["entry"])
        for item in report.get("commands", []) + report.get("test_files", []):
            item["source"] = temp.sub(".", item["source"])


def prepare(root, helper, cfg):
    setup(False)(root, helper, cfg)
    workspace(root)


def with_commands(root, helper, cfg):
    prepare(root, helper, cfg)
    command_plugin(root, cfg)


def trial(exe, reference, case, timings=False):
    setup_case = with_commands if case == "plugin_commands" else prepare
    with terminal(exe, reference, setup=setup_case) as (root, view, send, _):
        calls = reads()
        if case == "plugin_commands":
            # Change the file after loading. Only a successful reload can
            # replace the source used to invoke an already-declared command.
            time.sleep(0.35)
            (root / "sample.lua").write_text('error("must not re-read")')
        if case in ("plugin_check", "plugin_overlay"):
            install_drafts(root)
            before = (root / "loose.lua").read_bytes()
            if case == "plugin_overlay":
                send(":edit loose.lua")
                send("Enter")
                wait(view, "SayHello")
                send("i-- hi")
                send("Escape")
                wait(view, "NORMAL", "-- hi")
        if case == "unsaved":
            send("i雪")
            send("Escape")
            wait(view, "NORMAL", "雪first")
            send("vll")
            wait(view, "VISUAL")
        elif case == "directories":
            calls = directories(root)
        elif case == "filtered":
            calls = filtered(root)
        elif case in SEQUENCES:
            calls = SEQUENCES[case]()
        elif case == "pages":
            calls = pages(root)
        elif case in ("split", "vsplit", "replace", "nested"):
            commands = {
                "replace": ("split", "close", "vsplit"),
                "nested": ("vsplit", "split"),
            }.get(case, (case,))
            for cmd in commands:
                send(f":{cmd}")
                send("Enter")
                time.sleep(0.16)
            calls = [request("get_editor_state"), request("read_file", path="dir/notes.txt"),
                     request("get_editor_state")]
        (root / "tool-calls.json").write_text(json.dumps(calls))
        if timings:
            (root / "runtime-policy.json").write_text(json.dumps({"measure_tools": True}))
        send(" A")
        wait(view, "Agent prompt")
        send("editor tools")
        send("Enter")
        frame = wait(view, "Fixture answer 1.", "Worked for", "Ask a follow-up",
                     absent=("agent working", "Thinking…", "Writing…", "Working…"), timeout=30)
        data = replies(root)
        assert len(data) == len(calls)
        if timings:
            elapsed_ms = int((root / "turn.ns").read_text()) / 1e6
            print(f"{case} {exe.name} {len(calls)} tools in {elapsed_ms:.2f} ms at the fixture")
        if case == "plugin_commands":
            assert "must not run" not in "\n".join(frame[0])
        if case == "directories":
            assert data[0]["result"] == data[-1]["result"]
            assert all((root / p).is_dir() for p in ("one/two/three", "one/four", "one/five"))
            assert not any((root / p).exists() for p in ("synthetic", "dir/blocked", "red.toml", "old-call"))
        elif case == "navigation":
            assert not (root / "new.txt").exists() and not (root / "retired.txt").exists()
            assert data[19]["result"] == data[-1]["result"]
        elif case not in ("pages", "filtered") and case not in SEQUENCES:
            assert data[0]["result"] == data[-1]["result"]
        thread, = messages(root, "thread/start")
        tools = {tool["name"]: tool for tool in thread["dynamicTools"]}
        assert {c["tool"] for c in calls} - {"unknown_tool"} <= set(tools)
        assert (root / "dir/notes.txt").read_bytes() == "hello\r\nsecond 東京\r\ntail".encode()
        if case != "unsaved":
            assert (root / "demo.txt").read_bytes() == b"first\nsecond\nthird\n"
        if case in ("plugin_check", "plugin_overlay"):
            assert (root / "loose.lua").read_bytes() == before
            normalize_drafts(data)
        if case == "plugin_help" and not reference:
            for packet in data:
                payload = packet["result"]["contentItems"][0]["text"]
                # The bundled guides must invoke the tested executable.
                if payload.get("guide"):
                    payload["guide"] = payload["guide"].replace("red-k1 plugin ", "red plugin ")
        normalized = json.loads(with_local_ids(data).replace(str(root), "$PROJECT"))
    return normalized, frame, tools


def compare(red, cases, timings=False):
    total = matched = screens = 0
    for case in cases:
        target, left, reference = trial(red, True, case, timings)
        actual, right, available = trial(BINARY, False, case, timings)
        assert all(reference[name] == spec for name, spec in available.items())
        if left == right:
            screens += 1
        else:
            print(case, "cursor", left[1], right[1])
            for y, (a, b) in enumerate(zip(left[0], right[0], strict=True)):
                if a != b:
                    print(f"row {y} Red {a!r}\n       K1 {b!r}")
        for index, (a, b) in enumerate(zip(target, actual, strict=True)):
            total += 1
            if a == b:
                matched += 1
                continue
            print(f"{case} request {index}")
            print("Red", str(a)[:3000])
            print(" K1", str(b)[:3000])
        print(f"{case} compared {len(actual)} replies", flush=True)
    print(f"{matched}/{total} replies, {screens}/{len(cases)} final screens matched.")
    if total != matched or screens != len(cases):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--timings", action="store_true", help="Report local provider turn time with the same checks")
    options = parser.parse_args()
    cases = options.cases or ("clean", "unsaved", "pages", "split", "vsplit", "replace", "nested", "filtered", "directories", *SEQUENCES)
    compare(options.red.resolve(), cases, options.timings)
