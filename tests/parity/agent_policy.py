"""Compare the full Codex launch policy in both modes without a live account."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conversation import BINARY, messages, setup, terminal, wait


CASES = ("defaults", "granted", "blocked", "managed", "legacy")


def prepare(native, case):
    def configure(root, helper, cfg):
        setup(native)(root, helper, cfg)
        flags = {
            "blocked": {"plugins": True},
            "managed": {"hooks": True, "apps": True},
            "legacy": {"codex_hooks": True},
        }.get(case)
        (root / "runtime-policy.json").write_text(json.dumps({
            "servers": {"asset": {"secret": "local-only"}, "asset-other": {"enabled": True}, "internal": {}},
            "requirements": {"featureRequirements": flags} if flags else None,
        }))
        if case in ("granted", "managed"):
            with (cfg / "config.toml").open("a") as stream:
                stream.write("""
enabled_mcp_servers = ["asset", "nonexistent"]
enabled_codex_features = ["apps", "orchestrator_mcp"]
args = ["--fixture-arg", "one two"]
env = { RED_FIXTURE_LABEL = "user tag" }
""")
    return configure


def trial(exe, reference, native, case):
    with terminal(exe, reference, setup=prepare(native, case)) as (root, view, send, _):
        send(":AgentStart")
        send("Enter")
        if native:
            wait(view, "Trust this workspace?", "Trust workspace")
            assert not messages(root, "thread/start")
            time.sleep(0.42)
            send("Right")
            send("Enter")
        if case == "blocked":
            wait(view, "Managed Codex requirements", "agent-edit session")
        else:
            wait(view, "Agent session started")
        launch, = messages(root, "fixture/launch")
        threads = messages(root, "thread/start")
        assert len(threads) == int(case != "blocked")
        assert not messages(root, "turn/start")
        if threads:
            request = threads[0]
            assert request["cwd"] == str(root)
            assert len(request["dynamicTools"]) == 20
            assert "local-only" not in json.dumps(request)
            assert set(request["config"]["mcp_servers"]) == {"asset", "asset-other", "internal"}
            request["cwd"] = "$PROJECT"
        return launch, threads, view()


def compare(red):
    count = 0
    for native in (False, True):
        for case in CASES:
            target = trial(red, True, native, case)
            actual = trial(BINARY, False, native, case)
            if target != actual:
                for key, expected, got in zip(("launch", "thread", "screen"), target, actual, strict=True):
                    if expected != got:
                        print(native, case, key, str(expected)[:180], str(got)[:180])
            else:
                count += 1
    print(f"{count}/{len(CASES) * 2} launch arguments, thread requests and final screens matched")
    if count != len(CASES) * 2:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    compare(parser.parse_args().red.resolve())
