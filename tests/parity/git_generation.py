"""Generate and review commit drafts with local providers and disposable Git repositories."""

import argparse
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_commit import ENTER, ESC, MENU, OPEN, QUIT, SAVE, SOURCE, git, prepare, working_files
from lua_host import BINARY, difference, frame, settle
from welcome import first_launch

FIXTURE = Path(__file__).resolve().parents[1] / "git_generation_fixture.py"
DRAFT = [*MENU, ENTER]
SUBJECT = "Update café 🌊"
BODY = "Describe staged edits."
SUCCESS = {"review", "reverse", "write", "edit", "repeat", "no-history", "fence", "routing", "tool", "extensions", "legacy"}
BLOCKED = {"disabled", "unstaged", "malformed", "managed", "managed-apps", "config-error", "thread-error"}
CASES = {
    "review": [*DRAFT, "G", "gg", QUIT],
    "reverse": [*DRAFT, "G", "gg", QUIT],
    "write": [*DRAFT, SAVE],
    "edit": [*DRAFT, "A!", ESC, SAVE],
    "repeat": [*DRAFT, QUIT, *DRAFT, QUIT],
    "no-history": [*DRAFT, QUIT],
    "legacy": [*DRAFT, QUIT],
    "extensions": [*DRAFT, QUIT],
    "fence": [*DRAFT, SAVE],
    "routing": [*DRAFT, QUIT],
    "tool": [*DRAFT, QUIT],
    "disabled": [*DRAFT, QUIT],
    "unstaged": [*DRAFT, QUIT],
    "empty": [*DRAFT, QUIT],
    "limit": [*DRAFT, QUIT],
    "failure": [*DRAFT, QUIT],
    "interrupt": [*DRAFT, QUIT],
    "malformed": [*DRAFT, QUIT],
    "managed": [*DRAFT, QUIT],
    "managed-apps": [*DRAFT, QUIT],
    "config-error": [*DRAFT, QUIT],
    "thread-error": [*DRAFT, QUIT],
    "turn-error": [*DRAFT, QUIT],
}


def configure(cfg, case):
    cfg.mkdir(parents=True, exist_ok=True)
    helper = cfg / "codex"
    shutil.copyfile(FIXTURE, helper)
    helper.chmod(0o700)
    (cfg / "case").write_text(case)
    settings = f'[agent]\nbackend="codex"\ncommand={json.dumps(str(helper))}\n'
    if case == "legacy":
        settings += "native_codex=false\n"
    if case == "extensions":
        settings += 'enabled_mcp_servers=["files"]\nenabled_codex_features=["apps","plugins"]\n'
    if case == "no-history":
        # A partial plugin_config in Rust drops unrelated symbol defaults.
        settings += "[plugin_config.lsp_symbols.icons]\nenabled=true\n"
        settings += "[plugin_config.git.commit_generation]\nhistory_count=0\n"
    (cfg / "config.toml").write_text(settings)


def requests(cfg):
    log = cfg / "requests.jsonl"
    if not log.exists():
        return []
    messages = [json.loads(line) for line in log.read_bytes().splitlines()]
    # IDs on client requests are connection-local. Keep provider IDs and
    # every argument, including instruction text and the exact prompt.
    for msg in messages:
        if "method" in msg:
            msg.pop("id", None)
    return messages


def validate(messages, root, case, context):
    if case in ("disabled", "unstaged"):
        assert messages == [], messages
        return
    assert messages[0]["cwd"] == str(root)
    starts = [m["params"] for m in messages if m.get("method") == "thread/start"]
    turns = [m["params"] for m in messages if m.get("method") == "turn/start"]
    count = 2 if case == "repeat" else 1
    assert len(starts) == (0 if case in BLOCKED - {"thread-error"} else count), starts
    assert len(turns) == (0 if case in BLOCKED else count), turns
    for req in starts:
        assert req["ephemeral"] and req["sandbox"] == "read-only" and req["approvalPolicy"] == "never", req
        assert req["dynamicTools"] == req["environments"] == [] and req["cwd"] == str(root)
        settings = req["config"]
        assert not any(settings["features"].values()) and settings["notify"] == []
        assert settings["mcp_servers"] == {"files": {"enabled": False}}
        assert not settings["orchestrator"]["mcp"]["enabled"]
    for turn in turns:
        assert turn["sandboxPolicy"] == {"type": "readOnly"} and turn["approvalPolicy"] == "never", turn
        item, = turn["input"]
        assert item["type"] == "text"
        actual = json.loads(item["text"].split("Context JSON:\n", 1)[1])
        assert actual == context, (actual, context)
    if case == "timeout":
        stopped, = [m["params"] for m in messages if m.get("method") == "turn/interrupt"]
        assert stopped == {"threadId": "draft-1", "turnId": "turn-1"}
    if case == "tool":
        response, = [msg["result"] for msg in messages if msg.get("id") == "probe"]
        assert not response["success"] and "tools are unavailable" in str(response)
        assert "fresh();" not in str(response)


def git_program(cfg, case, env):
    # Freeze Git's clock after the editor sanitizes the plugin environment.
    # The two sign diffs share a Lua style. Run both completion orders and
    # check the resulting colors instead of ignoring them on the last grid.
    folder = cfg / "commands"
    folder.mkdir()
    program = folder / "git"
    real = shutil.which("git", path=env["PATH"])
    reverse = case == "reverse"
    program.write_text(
        "#!/bin/sh\n"
        "export GIT_AUTHOR_DATE=2020-02-04T11:00:00+0000\n"
        "export GIT_COMMITTER_DATE=$GIT_AUTHOR_DATE\n"
        'case "$*" in\n'
        f'  *"--cached"*"--unified=0"*) {":" if reverse else "sleep 0.16"};;\n'
        f'  *"--unified=0"*) {"sleep 0.16" if reverse else ":"};;\n'
        "esac\n"
        f'exec {shlex.quote(real)} "$@"\n'
    )
    program.chmod(0o700)
    env["PATH"] = f'{folder}:{env["PATH"]}'


def run(exe, reference, root, case):
    cfg = root / ("config/red" if reference else "config/red-k1")
    source = SOURCE + "// not in the index\n"
    options = ["key_hints.enabled=false", "completion.auto_trigger=false"]
    if case != "disabled":
        options.append("disable_ai=false")

    def setup(folder, env):
        prepare(folder, env, "one")
        git(folder, env, "config", "user.name", "Test")
        git(folder, env, "config", "user.email", "local@example.invalid")
        if case != "unstaged":
            git(folder, env, "add", "sample.rs")
        (folder / "sample.rs").write_text(source)
        assert not git(folder, env, "remote")
        configure(cfg, case)
        git_program(cfg, case, env)

    frames = []
    with first_launch(exe, reference, options=options, content=source, name="sample.rs", home=root,
                      prepare=setup, enable_plugins=("git",), expect_welcome=False) as (ed, _):
        ed.sees("NORMAL")
        ed.resize(126, 27)
        settle(ed, 0.3)
        files = working_files(root)
        before = git(root, ed.env, "rev-parse", "HEAD").strip()
        index = git(root, ed.env, "ls-files", "--stage", "-z")
        context = {
            "branch": "topic/demo",
            "staged_changes": git(root, ed.env, "diff", "--cached", "--stat", "--patch",
                                  "--no-ext-diff", "--color=never").decode(),
            "recent_commit_messages": "" if case == "no-history" else git(
                root, ed.env, "log", "--no-merges", "-n", "20", "--format=%H%n%B%x1e").decode(),
        }
        for step in CASES[case]:
            ed.send(step, frame=False)
            if step == OPEN:
                ed.sees("Hunk 1 of 1")
            elif step == "c":
                ed.sees("Generate message")
            elif step == ENTER:
                ed.wait(lambda: "[Git Commit].gitcommit" in ed.screen, timeout=57 if case == "timeout" else 6)
            elif step in (SAVE, QUIT):
                ed.wait(lambda: "[Git Commit].gitcommit" not in ed.screen)
                if step == SAVE:
                    ed.wait(lambda: git(root, ed.env, "rev-parse", "HEAD").strip() != before, timeout=6)
            settle(ed, 0.5 if step in (OPEN, "c", ENTER, SAVE, QUIT) else 0.16)
            if step == ENTER:
                assert (SUBJECT in ed.lines[1]) == (case in SUCCESS), (case, ed.screen)
                assert "not in the index" not in ed.screen
                if case == "timeout":
                    assert "timed out after 45 seconds" in ed.screen
            frames.append(frame(ed))
            assert git(root, ed.env, "ls-files", "--stage", "-z") == index
            assert working_files(root) == files and not (root / "[Git Commit].gitcommit").exists()
            if step != SAVE:
                assert git(root, ed.env, "rev-parse", "HEAD").strip() == before
        head = git(root, ed.env, "rev-parse", "HEAD").strip()
        if SAVE in CASES[case]:
            subject = SUBJECT + ("!" if case == "edit" else "")
            assert git(root, ed.env, "log", "-1", "--format=%B").decode() == f"{subject}\n\n{BODY}\n\n"
            assert git(root, ed.env, "show", "HEAD:sample.rs") == SOURCE.encode()
            assert git(root, ed.env, "rev-parse", "HEAD^").strip() == before
        if case in ("review", "reverse"):
            signs = [cell[4] for cell in frames[-1][3] if cell[0] in (2, 4) and cell[1] == 0]
            assert signs == [b"229;72;77" if case == "reverse" else b"123;44;49"] * 2, signs
        events = requests(cfg)
        validate(events, root, case, context)
        # Each binary must announce its own release. Compare every other
        # field literally, including the provider's nested JSON strings.
        if events:
            info = events[1]["params"]["clientInfo"]
            version = subprocess.check_output([exe, "--version"], cwd=root, env=ed.env, text=True).split()[1]
            assert info["version"] == version, (info, version)
            info["version"] = "$EDITOR_VERSION"
        return frames, events, head


def compare(red, cases):
    screens = failures = messages = commits = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-git-text-") as tmp:
            root = Path(tmp).resolve() / "home"
            expected, wire, head = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            actual, other, current = run(BINARY, False, root, name)
            assert wire == other, (name, wire, other)
            assert head == current, (name, head, current)
            messages += len(wire)
            commits += SAVE in CASES[name]
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                screens += 1
                if reason := difference(a, b):
                    failures += 1
                    print(name, i, reason)
    print(f"{screens-failures}/{screens} Git draft screens, {messages} provider records, {commits} local commits.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if "timeout" in args.cases:
        CASES["timeout"] = [*DRAFT, QUIT]
    compare(args.red.resolve(), args.cases or CASES)
