"""Exercise legacy attributes and legacy activate() through the live SDK."""

import json
from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor, visible_columns


def pick_buffer(root, source):
    (root / "one.txt").write_text("first buffer\n")
    (root / "two.txt").write_text("second buffer\n")
    editor = Editor(root, ["-c", "k1_plugin_commands=true", "one.txt", "two.txt"])
    try:
        editor.sees("NORMAL")
        editor.send(f":PluginLoad {source}\r")
        editor.sees("Loaded husk-buffers")
        # The menu shows absolute names and clips at 80% of the viewport.
        path_width = visible_columns(str(root / "two.txt"))
        editor.resize(max(editor.cols, (path_width + 5) * 5 // 4), editor.rows)
        editor.send(":HuskBuffers\r")
        editor.sees("Open buffers")
        editor.sees("two.txt")
        editor.send("two\r")
        editor.wait(
            lambda: "NORMAL" in editor.screen and "second buffer" in editor.screen
        )
        editor.quit()
    finally:
        editor.close()


class HuskPluginTest(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory(prefix="red-plugin-husk-")
        self.addCleanup(home.cleanup)
        self.root = Path(home.name).resolve()
        self.script = self.root / "sample.hk"
        (self.root / "test.txt").write_text("original\n")

    def start(self):
        editor = Editor(self.root, ["-c", "k1_plugin_commands=true", "test.txt"])
        self.addCleanup(editor.close)
        editor.sees("NORMAL")
        return editor

    def test_picker_with_sidecar_manifest(self):
        self.script.with_suffix(".red-plugin.toml").write_text(
            'schema_version=1\n[plugin]\nid="husk-buffers"\nname="Test"\n'
            'version="0.1.0"\nred_api="^0.23.0"\nentry="sample.hk"\n'
            'semantic_profile="native"\n'
        )
        self.script.write_text("""
            #[red::command(name="HuskBuffers", aliases=["buffers"])]
            fn choose() { red::request("GetEditorInfo", show); }

            fn show(info: Json) {
                let rows: [PickerItem] = [];
                for row in info.buffers {
                    rows = red::push(rows, PickerItem {
                        label: row.name, data: row.id, id: "b" + row.id,
                    });
                }
                red::execute("OpenPicker", "Open buffers", rows, PickerOptions {}, PickerHandlers {
                    selected: |choice: PickerItem| {
                        red::execute("OpenBufferById", choice.data);
                    },
                });
            }
            """)
        pick_buffer(self.root, self.script.name)

    def test_configured_plugin_state_and_reload_rejection(self):
        config = self.root / "config/red-k1/config.toml"
        config.parent.mkdir(parents=True)
        config.write_text(f"[plugins]\nexample={json.dumps(str(self.script))}\n")
        self.script.write_text("""
            struct State { number: i32 }
            #[red::state] fn initial() -> State { State { number: 0 } }
            #[red::lifecycle("activate")]
            fn init() { red::state_set(State { number: 7 }); }

            #[red::command(name="HuskCount", arguments=true)]
            fn increment(inv: CommandInvocation) {
                let state: State = red::state();
                state.number += 1;
                red::state_set(state);
                red::execute("Print", inv.raw_args + ": " + state.number);
            }
            """)
        editor = self.start()
        editor.sees("Loaded sample")
        editor.send(":HuskCount before\r")
        editor.sees("before: 8")
        self.script.write_text('#[red::command(name="Bad")] fn fail(n:i32) {}')
        editor.send(":PluginLoad sample.hk\r")
        editor.sees("Stopped sample")
        editor.send(":HuskCount after\r")
        editor.sees("after: 9")
        editor.quit()

    def test_package_callbacks(self):
        (self.root / "Husk.toml").write_text(
            'schema_version=1\n[package]\nname="project"\nversion="0.1.0"\nentry="sample.hk"\n'
        )
        (self.root / "tools.hk").write_text(
            'pub fn greet() { red::execute("Print", "Hello through a module"); }'
        )
        self.script.write_text(
            'mod tools; pub fn activate(){red::add_command("HuskHello", tools::greet);}'
        )
        editor = self.start()
        editor.send(":PluginLoad Husk.toml\r")
        editor.sees("Loaded Husk")
        editor.send(":HuskHello\r")
        editor.sees("Hello through a module")
        self.assertFalse((self.root / "Husk.lock").exists())
        editor.quit()

    def test_no_typecheck_preserves_host_validation(self):
        self.script.write_text(
            '#[red::command(name="PrintLoose")]\n'
            'fn show(){ let x: i32 = "unchecked value"; red::execute("Print", x); }'
        )
        strict = self.start()
        strict.send(":PluginLoad sample.hk\r")
        strict.sees("Stopped sample")
        strict.quit()
        editor = Editor(self.root, ["-c", "k1_plugin_commands=true", "--no-typecheck", "test.txt"])
        self.addCleanup(editor.close)
        editor.sees("NORMAL")
        editor.send(":PluginLoad sample.hk\r")
        editor.sees("Loaded sample")
        editor.send(":PrintLoose\r")
        editor.sees("unchecked value")
        self.script.write_text(
            '#[red::command(title="missing name")] fn invalid() {}\n'
            'pub fn activate(){red::execute("Print", "invalid activation");}'
        )
        editor.send(":PluginLoad sample.hk\r")
        editor.sees("Stopped sample")
        self.assertNotIn("invalid activation", editor.screen)
        editor.send(":PrintLoose\r")
        editor.sees("unchecked value")
        editor.quit()
