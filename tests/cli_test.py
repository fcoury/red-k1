"""CLI checks use temporary directories and local stand-ins for providers."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from terminal_test import BINARY


class UtilityTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-k1-cli-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "config/red-k1"
        self.home.mkdir(parents=True)
        self.env = dict(
            HOME=tmp.name, PATH="/usr/bin:/bin", XDG_CONFIG_HOME=str(self.home.parent)
        )

    def cli(self, *args, check=True):
        return subprocess.run(
            [BINARY, *args],
            text=True,
            env=self.env,
            cwd=self.root,
            capture_output=True,
            check=check,
            timeout=8,
        )

    def test_manual_pages_never_load_config_or_activate_plugins(self):
        (self.home / "config.toml").write_text("invalid = [")
        self.assertEqual(self.cli("-V").stdout, self.cli("--version").stdout)
        self.assertEqual(self.cli("husk", "-V").stdout.strip(), "husk 0.1.0")
        self.assertIn("Usage: red-k1 ", self.cli("-h").stdout)
        long = self.cli("--help").stdout
        self.assertEqual(self.cli("help").stdout, long)
        self.assertIn("languages.rust.indent_width=2", long)
        self.assertIn("--config-override", long)
        self.assertIn("--recover", self.cli("--help-k1").stdout)
        api = self.cli("plugin", "api", "describe", "--help").stdout
        self.assertEqual(self.cli("help", "plugin", "api", "describe").stdout, api)
        self.assertEqual(self.cli("plugin", "help", "api", "describe").stdout, api)
        self.assertEqual(
            self.cli("husk", "help", "run").stdout,
            self.cli("husk", "run", "--help").stdout,
        )
        missing = self.cli("plugin", "api", check=False)
        self.assertEqual(missing.returncode, 2)
        self.assertEqual(missing.stdout, "")
        self.assertEqual(missing.stderr, self.cli("plugin", "api", "--help").stdout)

    def test_cli_reports_invalid_flags_choices_and_commands(self):
        for args, suggestion in [
            (["--chec-config"], "'--check-config'"),
            (["plugin", "insall"], "'skill', 'disable', 'install'"),
            (["keys", "--protocol", "kit"], "'kitty'"),
            (["completions", "fi"], "'fish'"),
            (["--badflag"], "'-- --badflag'"),
        ]:
            with self.subTest(args=args):
                result = self.cli(*args, check=False)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn(suggestion, result.stderr)

    def test_separator_protects_utility_names_and_help_flags(self):
        for name in ("--help", "help", "plugin", "language", "husk"):
            with self.subTest(name=name):
                result = self.cli("--self-check", "--", name, check=False)
                self.assertEqual(result.returncode, 1)
                self.assertIn("cannot be used with files", result.stderr)

    def test_effective_toml_and_cli_precedence(self):
        (self.home / "config.toml").write_text("scrolloff=9\n")
        report = self.cli(
            "--print-config",
            "-c",
            "theme=onedark.json",
            "--config",
            "languages.rust.indent_width=2",
            "-cscrolloff=8",
            "--config-override",
            "scrolloff=4",
            "-c",
            'disabled_plugins=["fidget"]',
        )
        self.assertIn(
            "precedence: embedded defaults < config.toml < -c/--config", report.stdout
        )
        self.assertIn('theme = "onedark.json"', report.stdout)
        self.assertIn('disabled_plugins = ["fidget"]', report.stdout)
        self.assertIn("indent_width = 2", report.stdout)
        self.assertIn("scrolloff = 4", report.stdout)
        self.assertIn("# resolved theme onedark.json", report.stdout)

    def test_errors_include_override_position_and_suggestion(self):
        for raw, why in (
            ("themee=unknown", "did you mean 'theme'"),
            ("nope", "key=value"),
        ):
            result = self.cli("--print-config", "-c", raw, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(f"-c/--config '{raw}'", result.stderr)
            self.assertIn("override #1", result.stderr)
            self.assertIn(why, result.stderr)

    def test_override_checks_each_layer_before_combining(self):
        for bad, reason in [
            ("lsp.enabld=true", "did you mean 'lsp.enabled'?"),
            ("clipboard.max_bytes=0", "between 1 and 262144"),
            ("tabstop=0", "between 1 and 9999"),
            ("agent.env.TEST=32", "expected a string"),
            ("keys.normal.x=Quit", "KeyAction"),
        ]:
            with self.subTest(bad=bad):
                result = self.cli(
                    "--print-config", "-c", "wrap=true", "-c", bad, "-c", "tabstop=3",
                    check=False,
                )
                self.assertEqual(result.returncode, 1)
                self.assertIn("override #2", result.stderr)
                self.assertIn(reason, result.stderr)

    def test_config_defaults_include_command_options_and_plugin_removals(self):
        output = self.cli(
            "--print-config",
            "-c", "disabled_plugins=['git']",
            "-c", "lsp.format_on_save=false",
            "-c", "languages.rust.indent_width=2",
            "-c", "scrolloff=750",
        ).stdout
        self.assertIn("scrolloff = 750", output)
        self.assertIn("on_save = false", output)
        self.assertIn("shebangs = []", output)
        self.assertNotIn('git = "git.lua"', output)

    def test_conflicting_subcommand_never_writes(self):
        plugin = self.root / "would-create"
        result = self.cli("--print-config", "plugin", "new", plugin, check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("cannot be combined with a subcommand", result.stderr)
        self.assertFalse(plugin.exists())
        self.assertEqual(
            self.cli("--print-config", "completions", "fish", check=False).returncode, 1
        )
        for args in [
            ["--print-config", "--print-config"],
            ["--no-typecheck", "--no-typecheck"],
            ["--root", ".", "-r.", "--check-config"],
            ["--detach", "--core-session=owner"],
            ["--attach=foo", "--stop=foo"],
            ["--resume", "-r."],
            ["--check-config", "--config"],
            ["keys", "--count=1", "--count=2"],
        ]:
            with self.subTest(args=args):
                self.assertEqual(self.cli(*args, check=False).returncode, 2)

    def test_attached_arguments_and_utility_precedence(self):
        for flag in ("-r.", "-r=.", "--root=.", "--root=absent"):
            result = self.cli(flag, "--print-config", "-ctabstop=4", "-c=tabstop=8")
            self.assertIn("tabstop = 8", result.stdout)
        self.assertIn(
            "# effective configuration",
            self.cli("--runtime-files", "--print-config").stdout,
        )
        result = self.cli("--runtime-files", "target", check=False)
        self.assertEqual(result.returncode, 1)
        self.assertFalse((self.root / "target").exists())

    def test_register_prefix_requires_a_boolean(self):
        valid = self.cli("--print-config", "-c", "vim_register_prefix=false")
        self.assertIn("vim_register_prefix = false", valid.stdout)
        bad = self.cli("--check-config", "-c", "vim_register_prefix=0", check=False)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("vim_register_prefix must be true or false", bad.stderr)

    def test_plugin_commands_are_opt_in(self):
        self.assertNotIn("k1_plugin_commands", self.cli("--print-config").stdout)
        for on in ("true", "false"):
            valid = self.cli("--print-config", "-c", f"k1_plugin_commands={on}")
            self.assertIn(f"k1_plugin_commands = {on}", valid.stdout)
        invalid = self.cli("--check-config", "-c", "k1_plugin_commands=1", check=False)
        self.assertNotEqual(invalid.returncode, 0)
        self.assertIn("k1_plugin_commands must be true or false", invalid.stderr)

    def test_original_file_tree_is_opt_in(self):
        self.assertNotIn("k1_file_tree", self.cli("--print-config").stdout)
        enabled = self.cli("--print-config", "-c", "k1_file_tree=true")
        self.assertIn("k1_file_tree = true", enabled.stdout)
        bad = self.cli("--check-config", "-c", "k1_file_tree=1", check=False)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("k1_file_tree must be true or false", bad.stderr)

    def test_lexical_highlighting_requires_a_boolean(self):
        key = "k1_lexical_highlighting"
        self.assertNotIn(key, self.cli("--print-config").stdout)
        self.assertIn(f"{key} = true", self.cli("--print-config", "-c", f"{key}=true").stdout)
        bad = self.cli("--check-config", "-c", f"{key}=1", check=False)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn(f"{key} must be true or false", bad.stderr)

    def test_extended_set_options_require_a_boolean(self):
        self.assertNotIn("k1_set_options", self.cli("--print-config").stdout)
        enabled = self.cli("--print-config", "-c", "k1_set_options=true")
        self.assertIn("k1_set_options = true", enabled.stdout)
        bad = self.cli("--check-config", "-c", "k1_set_options=1", check=False)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("k1_set_options must be true or false", bad.stderr)

    def test_inline_context_preview_is_opt_in(self):
        self.assertNotIn("inline_context_preview", self.cli("--print-config").stdout)
        opt_in = self.cli("--print-config", "-c", "inline_context_preview=true")
        self.assertIn("inline_context_preview = true", opt_in.stdout)
        bad = self.cli("--check-config", "-c", "inline_context_preview=1", check=False)
        self.assertIn("inline_context_preview must be true or false", bad.stderr)

    def test_tutorial_auto_advance_requires_a_boolean(self):
        default = self.cli("--print-config")
        self.assertNotIn("tutorial_auto_advance", default.stdout)
        opt_in = self.cli("--print-config", "-c", "tutorial_auto_advance=true")
        self.assertIn("tutorial_auto_advance = true", opt_in.stdout)
        bad = self.cli("--check-config", "-c", "tutorial_auto_advance=1", check=False)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("tutorial_auto_advance must be true or false", bad.stderr)

    def test_theme_validation_checks_the_merged_document(self):
        folder = self.home / "themes"
        folder.mkdir()
        path = folder / "invalid.json"
        (self.home / "config.toml").write_text('theme = "invalid.json"\n')
        cases = [
            ({"colors": {}}, "missing field `tokenColors`"),
            ({"tokenColors": []}, "missing field `colors`"),
            ({"colors": {}, "tokenColors": [{}]}, "missing field `settings`"),
            ({"colors": {}, "tokenColors": [{"scope": "comment", "settings": {"foreground": "bad"}}]},
             "Invalid hex string: bad"),
        ]
        for value, message in cases:
            with self.subTest(message=message):
                data = json.dumps(value)
                path.write_text(data)
                result = self.cli("--check-config", check=False)
                self.assertEqual(result.returncode, 1)
                self.assertIn("CFG302", result.stdout)
                self.assertIn(message, result.stdout)
                self.assertEqual(path.read_text(), data)
        path.write_text('{"colors": {}, "tokenColors": []}')
        self.assertEqual(self.cli("--check-config").returncode, 0)
        path.write_text('{"extends": "red.json", "colors": {"editor.foreground": "#000"}}')
        self.assertEqual(self.cli("--check-config").returncode, 0)

    def test_theme_extends_resolves_parent_and_rejects_cycles(self):
        themes = self.home / "themes"
        themes.mkdir()
        path = themes / "mine.json"
        path.write_text(
            '{"extends":"red.json","type":"light","colors":{"editor.background":"#FFFFFF"}}'
        )
        result = self.cli("--print-config", "-c", "theme=mine.json")
        data = result.stdout.split("# resolved theme mine.json\n")[1]
        theme = json.loads(
            "\n".join(line.removeprefix("# ") for line in data.splitlines())
        )
        self.assertEqual(theme["colors"]["editor.background"], "#FFFFFF")
        self.assertIn("editor.foreground", theme["colors"])
        self.assertNotIn("extends", theme)
        path.write_text('{"extends":"mine.json"}')
        result = self.cli("--check-config", "-c", "theme=mine.json", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cycle", result.stdout)
        self.assertIn("CFG302", result.stdout)

    def test_offline_agent_check(self):
        provider = self.root / "provider"
        option = "agent.command=" + json.dumps(str(provider))
        report = self.cli("--agent-check", "--strict", "-c", option, check=False)
        self.assertEqual(report.returncode, 1)
        self.assertIn("Codex was not found", report.stdout)
        provider.write_text(
            '#!/bin/sh\n[ "$1" = --version ] || exit 2\necho codex-cli 0.180.1\n'
        )
        provider.chmod(0o755)
        ready = self.cli("--agent-check", "--strict", "--config-override=" + option)
        self.assertIn("agent-edit readiness: ready", ready.stdout)
        provider.write_text("#!/bin/sh\ntouch invoked\necho codex-cli 0.144.0\n")
        report = self.cli("--agent-check", "-c", option, "-cdisable_ai=true")
        self.assertIn("agent support: disabled", report.stdout)
        self.assertFalse((self.root / "invoked").exists())
        self.assertIn("not ready", self.cli("--agent-check", "-c", option).stdout)
        self.assertTrue((self.root / "invoked").exists())

    def test_strict_and_session_conflicts(self):
        for args in [
            ("--strict",),
            ("--check-config", "example"),
            ("--stop", "test", "example"),
            ("--self-check", "example"),
            ("--attach", "test", "--detach"),
            ("--runtime-files", "example"),
        ]:
            with self.subTest(args=args):
                self.assertNotEqual(self.cli(*args, check=False).returncode, 0)

    def test_clipboard_report_does_not_copy(self):
        result = self.cli("-c", "clipboard.enabled=false", "clipboard")
        self.assertIn("Clipboard backend: None", result.stdout)
        self.assertNotIn("\x1b]52;", result.stdout)

    def test_process_editor_replaces_exactly_one_target(self):
        target = self.root / "msg"
        target.write_text("before")
        for args in [(), ("msg",), ("msg", "other")]:
            self.assertNotEqual(
                self.cli("--process-editor-replace", *args, check=False).returncode, 0
            )
        self.assertEqual(target.read_text(), "before")
        self.env["RED_PROCESS_EDITOR_CONTENT"] = "α staged\n"
        self.cli("--process-editor-replace", "msg")
        self.assertEqual(target.read_text(), "α staged\n")

    def test_self_check_uses_only_the_embedded_themes_and_plugins(self):
        plugins = self.home / "plugins"
        themes = self.home / "themes"
        plugins.mkdir()
        themes.mkdir()
        (self.home / "config.toml").write_text("invalid = [\n")
        (themes / "red.json").write_text("{")
        (plugins / "agent.lua").write_text('error("loaded user plugin")')
        self.env["RED_RUNTIME"] = str(self.home)
        assets = Path(__file__).resolve().parents[1] / "runtime/plugins"
        expected = sorted(path.stem for path in assets.glob("*.lua"))
        self.assertEqual(len(expected), 13)
        for flags in ((), ("--no-typecheck",)):
            result = self.cli("--self-check", *flags)
            self.assertEqual(
                result.stdout.splitlines(),
                [f"plugin {name}: active" for name in expected] + ["red-k1 self-check ok"],
            )
            self.assertEqual(result.stderr, "")
        self.assertEqual(
            sorted(path.name for path in self.home.iterdir()),
            ["config.toml", "plugins", "themes"],
        )

    def test_recovered_settings_and_diagnostics_preserve_locations(self):
        cfg = self.home / "config.toml"
        cfg.write_text(
            "tabstop=0\nwrap=false\n[search]\nignorecase=true\n"
            "  wrong=false\n[agent]\ncommand=123\n"
        )
        report = self.cli("--check-config", check=False)
        self.assertEqual(report.returncode, 1)
        self.assertIn("validation failed with 3 problem(s)", report.stderr)
        self.assertEqual(
            [line.split(";")[0] for line in report.stdout.splitlines()],
            [
                f"{cfg}:1:1: CFG102 error at tabstop: value does not match the expected configuration type",
                f"{cfg}:5:3: CFG101 warning at search.wrong: unknown configuration field",
                f"{cfg}:6:2: CFG102 error at agent: value does not match the expected configuration type",
            ],
        )
        output = self.cli("--print-config", "-c", "tabstop=7").stdout
        self.assertIn("wrap = false", output)
        self.assertIn("ignorecase = true", output)
        self.assertIn("tabstop = 7", output)
        self.assertIn("disable_ai = true", output)
        self.assertNotIn("wrong =", output)
        self.assertNotIn('agent = "agent.lua"', output)

    def test_bad_document_disables_service_startup(self):
        provider = self.root / "provider"
        provider.write_text("#!/bin/sh\ntouch invoked\n")
        provider.chmod(0o755)
        (self.home / "config.toml").write_text("wrap = [")
        bad = self.cli(
            "--agent-check", "-c", "agent.command=" + json.dumps(str(provider)),
            check=False,
        )
        self.assertEqual(bad.returncode, 1)
        self.assertIn("CFG002", bad.stderr)
        self.assertFalse((self.root / "invoked").exists())
        output = self.cli("--print-config").stdout
        self.assertNotIn('agent = "agent.lua"', output)
        self.assertNotIn("log_file =", output)
        self.assertNotIn("[lsp.servers.rust]", output)
        self.assertIn("disable_ai = true", output)
        self.assertIn("on_save = false", output)

    def test_missing_theme_still_prints_the_effective_settings(self):
        result = self.cli("--print-config", "-c", "theme=gone.json", check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn('theme = "gone.json"', result.stdout)
        self.assertNotIn("# resolved theme", result.stdout)
        self.assertIn("could not resolve theme gone.json", result.stderr)
