#!/usr/bin/env python3
"""Index Red's public surfaces and executable examples without running its code."""

import argparse
import collections
import csv
import hashlib
import json
import re
import subprocess
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
# Keep catalog IDs and historical evidence at their measured revision.
RED = "705bf1bd203f49d99aeedd9468bad19a1ffa54bd"
EDITOR_UPDATE = "8d4f5bb0a05c16494cd1f8001247fc011853cbb8"
PLATFORMS = (
    "aarch64-apple-darwin",
    "x86_64-apple-darwin",
    "x86_64-unknown-linux-gnu",
    "x86_64-pc-windows-msvc",
)


def enum(text, name):
    body = text.split(f"enum {name} {{", 1)[1].split("\n}", 1)[0]
    return re.findall(r"^    ([A-Z]\w*)\b", body, re.M)


def flags(text):
    body = text.split("pub struct Args {", 1)[1].split("\n}", 1)[0]
    result = {"--version", "--help", "-V", "-h"}
    for attr, name in re.findall(
        r"#\[clap\(([^]]*(?:\][^#]*?)?)\)\]\s+pub (\w+):", body
    ):
        if "long" in attr:
            flag = re.search(r'\blong = "([^"]+)"', attr)
            result.add("--" + (flag[1] if flag else name.replace("_", "-")))
        for alias in re.findall(r'visible_alias = "([^"]+)"', attr):
            result.add("--" + alias)
        if "short" in attr:
            short = re.search(r"short = '(.)'", attr)
            result.add("-" + (short[1] if short else name[0]))
    return sorted(result)


def paths(tree, prefix=()):
    for name, value in tree.items():
        key = (*prefix, name)
        if isinstance(value, dict) and value:
            yield from paths(value, key)
        else:
            yield key


def bindings(table, actions, prefix=()):
    for key, value in table.items():
        path = (*prefix, key)
        if isinstance(value, dict) and not (
            len(value) == 1 and next(iter(value)) in actions
        ):
            yield from bindings(value, actions, path)
        else:
            yield json.dumps(path, ensure_ascii=False)


def colon_commands(text):
    ordinary = text.split("const BUILTIN_COLON_COMMANDS:", 1)[1].split("\n];", 1)[0]
    for name, n in re.findall(
        r'CommandSpec::(?:new|exact)\("([^"]+)"(?:, (\d+))?\)', ordinary
    ):
        yield name, int(n or len(name))


def command_words(variant):
    return re.sub(r"(?<!^)[A-Z]", lambda m: "-" + m[0], variant).lower()


def inventory(red, expected_revision=RED):
    # Ignore untracked examples added to build the Rust comparison driver.
    rev = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=red, text=True
    ).strip()
    if rev != expected_revision:
        raise SystemExit(f"expected Red {expected_revision}, got {rev}")
    subprocess.run(
        ["git", "diff", "--exit-code", "--quiet", "HEAD"], cwd=red, check=True
    )
    files = subprocess.check_output(
        ["git", "ls-files"], cwd=red, text=True
    ).splitlines()
    groups = {}

    def group(key, source, owner, expected, names, mode="all"):
        ids = list(names)
        if not ids or len(ids) != len(set(ids)):
            raise ValueError(f"empty or duplicate {key} entries")
        groups[key] = dict(
            source=source, owner=owner, expected=expected, mode=mode, items=sorted(ids)
        )

    cli = "src/cli.rs"
    group(
        "flag",
        cli,
        "main.k1",
        "Parse flag, validate conflicts and match output and exit code",
        flags((red / cli).read_text()),
        "CLI",
    )
    for source, namespaces in [
        (
            cli,
            {
                "RootCommand": "",
                "PluginCommand": "plugin ",
                "LanguageCommand": "language ",
                "CompletionShell": "completions ",
            },
        ),
        (
            "src/plugin/author/cli.rs",
            {
                "AuthorCommand": "plugin ",
                "Api": "plugin api ",
                "Sdk": "plugin sdk ",
                "Skill": "plugin skill ",
            },
        ),
        (
            "crates/husk-cli/src/lib.rs",
            {
                "Command": "husk ",
                "CrateCommand": "husk crate ",
                "ExtensionCommand": "husk extension ",
            },
        ),
    ]:
        content = (red / source).read_text()
        for kind, prefix in namespaces.items():
            names = [
                prefix + command_words(n)
                for n in enum(content, kind)
                if n not in ("Author", "Worker")
            ]
            if kind == "RootCommand":
                names.append("husk")
            group(
                f"cli-{kind}",
                source,
                "main.k1",
                "Run with valid and invalid arguments and compare effects",
                names,
                "CLI",
            )
    palette = "src/command_palette.rs"
    content = (red / palette).read_text()
    special = content.split("const SPECIAL_BUILTIN_COLON_COMMANDS:", 1)[1].split(
        "\n];", 1
    )[0]
    group(
        "colon",
        palette,
        "modal/commands.k1",
        "Resolve, execute and test arguments, force and abbreviations",
        [c for c, _ in colon_commands(content)] + re.findall(r'"([^"]+)"', special),
        "command",
    )
    group(
        "palette",
        palette,
        "modal/picker.k1",
        "Find by name, invoke and compare resulting editor state",
        re.findall(r'\bbuiltin\(\s*"([^"]+)"', content),
        "picker",
    )
    group(
        "action",
        "src/action.rs",
        "modal/keys.k1",
        "Compare action dispatch and side effects",
        enum((red / "src/action.rs").read_text(), "Action"),
    )
    actions = set(groups["action"]["items"])
    for source, model in [
        ("default_config.toml", "vim"),
        ("src/editor/felix_bindings.toml", "helix"),
    ]:
        settings = tomllib.loads((red / source).read_text())
        keys = settings.pop("keys") if model == "vim" else settings
        for mode, table in keys.items():
            group(
                f"keys-{model}-{mode}",
                source,
                "modal/mappings.k1",
                "Press sequence and compare command and state",
                list(bindings(table, actions)) or ["<inherited>"],
                f"{model}/{mode}",
            )
        if model == "vim":
            group(
                "setting",
                source,
                "services/config.k1",
                "Validate default, file and CLI override",
                (".".join(key) for key in paths(settings)),
            )
    schema = "src/plugin/host_api.json"
    for kind, rows in json.loads((red / schema).read_text()).items():
        if kind == "version":
            continue
        group(
            "plugin-" + kind,
            schema,
            "services/plugin-host.k1",
            "Compare schema, payload, return, error and lifetime",
            rows if isinstance(rows, dict) else [row["name"] for row in rows],
            "plugin",
        )
    for kind, prefix, owner, suffix in [
        ("theme", "themes/", "screen/palette.k1", ".json"),
        ("plugin", "plugins/", "services/plugins.k1", ".lua"),
        ("query", "src/queries/", "services/syntax.k1", ".scm"),
    ]:
        group(
            kind,
            prefix,
            owner,
            "Load asset and compare its visible behavior",
            [f for f in files if f.startswith(prefix) and f.endswith(suffix)],
        )
    test = re.compile(
        r"#\[(?:[\w:]+::)?test(?:\(.*?\))?\]\s*(?:#\[.*?\]\s*)*(?:async )?fn (\w+)",
        re.M,
    )
    for directory in ("tests/", "src/", "crates/"):
        cases = []
        for path in files:
            if not (path.startswith(directory) and path.endswith(".rs")):
                continue
            text = (red / path).read_text()
            for match in test.finditer(text):
                cases.append(
                    f"{path}:{text.count(chr(10),0,match.start())+1}/{match[1]}"
                )
        group(
            "tests-" + directory[:-1],
            directory,
            "tests/",
            "Replay assertion or document internal-only rationale",
            cases,
            "reference",
        )
    group(
        "workflow",
        "docs/compatibility.md",
        "docs/port-plan.md",
        "Compare error paths, visible state, persistence and side effects",
        [
            "active-buffer-and-undo",
            "terminal-replay",
            "schema-2-roundtrip",
            "protocol-5-bidirectional",
            "reconnect-after-ssh-loss",
            "agent-conversation",
            "live-provider-approval",
            "incremental-search",
            "markdown-presentation",
            "grammar-trust",
            "legacy-husk-plugin",
            "workspace-edit",
            "neotree-restore",
            "install-and-rollback",
            "ime-and-accessibility",
            "first-run",
            "editor-performance",
            "data-loss-checks",
            "mac-dmg",
            "large-document",
            "filetype-fixtures",
            "helix-fixtures",
            "real-language-server",
            "runtime-precedence",
        ],
    )
    group(
        "parser",
        "src/command.rs",
        "modal/commands.k1",
        "Compare command parsing, dispatch and cancellation",
        [
            "write-quit",
            "force",
            "line-number",
            "abbreviations",
            "substitutions",
            "shell",
            "filter",
            "addresses",
            "exact-plugin",
        ],
    )
    workflow = ".github/workflows/release.yml"
    targets = re.findall(r"^ +target: ([\w-]+)$", (red / workflow).read_text(), re.M)
    if set(targets) != set(PLATFORMS):
        raise ValueError(f"release matrix changed: {targets}")
    for frontend in ("red", "revide"):
        group(
            frontend,
            workflow,
            "main.k1" if frontend == "red" else "desktop/",
            "Install shipped package, launch and test actual input and rendering",
            targets,
            frontend,
        )
    return {"red": rev, "groups": groups}


def fingerprint(groups):
    return {
        g: [
            len(v["items"]),
            hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest(),
        ]
        for g, v in groups.items()
    }


# Keep the pinned catalog and its historical evidence intact. A test that
# mentions Husk can still cover shared editor behavior, so classify by owner
# or a reviewed test name instead of dropping every matching substring.
LEGACY_HUSK = {
    "cli-RootCommand/husk",
    "flag/--no-typecheck",
    "setting/commenting.languages.husk",
    "workflow/legacy-husk-plugin",
}
LEGACY_HUSK_TESTS = {
    "src/main.rs": {
        "forwards_only_the_husk_subcommand",
        "structured_husk_errors_do_not_get_a_rust_error_prefix",
    },
    "src/highlighter.rs": {
        "specialized_husk_token_edits_match_fresh_lexer_captures",
        "markdown_fenced_husk_tokens_preserve_fresh_specialized_lexer_captures",
        "husk_highlights_tokens_from_lexer",
        "markdown_highlights_husk_fenced_code",
    },
    "src/plugin/registry.rs": {
        "pending_husk_command_takes_precedence_over_pending_rpc",
        "executes_husk_command",
        "lazily_activates_external_package_with_nested_husk_manifest",
        "single_file_husk_install_activates_and_reloads",
    },
    "src/plugin/runtime.rs": {
        "husk_can_request_correlated_buffer_text",
        "installed_native_husk_picker_survives_failed_reloads",
        "husk_can_replace_text_panel_composer_history",
        "executes_husk_command_through_host",
        "annotation_validation_remains_safe_without_static_typechecking",
        "husk_can_drive_the_native_agent_bridge",
    },
}


def scope(feature, source):
    if feature in LEGACY_HUSK or source == "crates/husk-cli/src/lib.rs":
        return "legacy-husk"
    if feature.startswith(("tests-crates/crates/husk/", "tests-crates/crates/husk-")):
        return "legacy-husk"
    if feature.startswith("tests-src/"):
        file = feature.removeprefix("tests-src/").split(":", 1)[0]
        name = feature.rsplit("/", 1)[-1]
        if name in LEGACY_HUSK_TESTS.get(file, ()):
            return "legacy-husk"
    return "editor"


def rows(catalog, evidence):
    remaining = set(evidence)
    for key, group in catalog["groups"].items():
        # Shared tests can demonstrate partial coverage across a complete catalog.
        # Acceptance always requires evidence for the specific feature.
        prefix = f"{key}/*"
        shared = evidence.get(prefix, {})
        if shared and shared.get("status") != "partial":
            raise ValueError(f"group evidence cannot grant acceptance: {prefix}")
        remaining.discard(prefix)
        for item in group["items"]:
            feature = f"{key}/{item}"
            state = evidence.get(feature, shared)
            remaining.discard(feature)
            result = state.get("status", "unverified")
            if result not in (
                "unverified",
                "missing",
                "partial",
                "blocked",
                "verified",
                "internal",
            ):
                raise ValueError(f"invalid status {feature}: {result}")
            note = state.get("note", "")
            if result != "unverified" and not note:
                raise ValueError(f"missing explanation for {feature}")
            if result == "internal" and not key.startswith("tests-"):
                raise ValueError(f"only reference tests can be internal: {feature}")
            if result == "verified":
                platforms = set(state.get("platforms", []))
                required = {item} if key in ("red", "revide") else set(PLATFORMS)
                if not required <= platforms:
                    raise ValueError(f"incomplete target coverage for {feature}")
                if (
                    state.get("red") != catalog["red"]
                    or not state.get("k1")
                    or not state.get("platforms")
                ):
                    raise ValueError(f"missing revisions or platforms for {feature}")
                if not state.get("tests"):
                    raise ValueError(f"missing evidence for {feature}")
            for check in state.get("tests", []):
                path, symbol = check.split("#", 1)
                target = (ROOT / path).resolve()
                if (
                    not symbol
                    or not target.is_relative_to(ROOT)
                    or not target.is_file()
                    or symbol not in target.read_text()
                ):
                    raise ValueError(f"lost test {check} for {feature}")
            yield dict(
                id=feature,
                scope=scope(feature, group["source"]),
                source=group["source"],
                mode=group["mode"],
                platforms=item if key in ("red", "revide") else "all applicable",
                expected=group["expected"],
                owner=group["owner"],
                procedure="; ".join(state.get("tests", []))
                or f"Compare {item} with the pinned reference",
                status=result,
                target=catalog["red"],
                tested_red=state.get("red", ""),
                tested_k1=state.get("k1", ""),
                tested_on=" ".join(state.get("platforms", [])),
                note=note,
            )
    if remaining:
        raise ValueError(f"evidence refers to missing items: {sorted(remaining)}")


def editor_names(catalog):
    # A test can move without being added or removed. Keep multiplicity
    # for repeated module-local names. Never use this to transfer evidence.
    names = collections.Counter()
    for row in rows(catalog, {}):
        if row["scope"] != "editor":
            continue
        name = row["id"]
        if name.startswith("tests-"):
            name = re.sub(r"\.rs:\d+/", ".rs/", name)
        names[name] += 1
    return names


def compare_source(catalog, checkout):
    current = inventory(checkout, EDITOR_UPDATE)
    before, after = editor_names(catalog), editor_names(current)
    print(f"Red {EDITOR_UPDATE[:8]} has {after.total()} editor entries.")
    for label, change in (("Removed", before - after), ("Added", after - before)):
        print(f"{label} {change.total()} names since {catalog['red'][:8]}")
        for name in sorted(change.elements()):
            print(" ", name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, help="Pinned checkout of codersauce/red")
    p.add_argument(
        "--compare", type=Path, help="List catalog changes in the new editor checkout without moving evidence"
    )
    p.add_argument(
        "--write-lock",
        action="store_true",
        help="Refresh only after reviewing catalog changes",
    )
    p.add_argument(
        "--report", type=Path, help="Write a CSV containing one row per feature"
    )
    p.add_argument(
        "--accept", action="store_true", help="Require complete verification"
    )
    args = p.parse_args()
    catalog = inventory(args.source)
    lock = HERE / "catalog.json"
    snapshot = {"red": RED, "groups": fingerprint(catalog["groups"])}
    if args.write_lock:
        lock.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n")
    if snapshot != json.loads(lock.read_text()):
        raise SystemExit(
            "Red inventory changed. Review the pinned source and catalog before updating."
        )
    results = list(rows(catalog, json.loads((HERE / "evidence.json").read_text())))
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        with args.report.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=results[0].keys())
            writer.writeheader()
            writer.writerows(results)
    active = [row for row in results if row["scope"] == "editor"]
    counts = collections.Counter(row["status"] for row in active)
    print(f"Red {RED[:8]}: {len(active)} editor items", dict(counts))
    print(f"Excluded {len(results) - len(active)} dedicated Husk items from {len(results)} catalog rows.")
    if args.compare:
        compare_source(catalog, args.compare)
    if args.accept and counts["verified"] + counts["internal"] != len(active):
        raise SystemExit("Parity remains open")


if __name__ == "__main__":
    main()
