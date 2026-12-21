"""Protect the user-selected editor scope without losing catalog history."""

import unittest

from parity.inventory import rows, scope


class ParityScopeTest(unittest.TestCase):
    def test_legacy_ownership_is_separate_from_editor_use(self):
        self.assertEqual(scope("cli-RootCommand/husk", "src/cli.rs"), "legacy-husk")
        self.assertEqual(scope("cli-CrateCommand/husk crate inspect", "crates/husk-cli/src/lib.rs"), "legacy-husk")
        self.assertEqual(scope("tests-crates/crates/husk-lsp/src/lib.rs:1/lookup", "crates/"), "legacy-husk")
        self.assertEqual(scope("tests-src/src/plugin/registry.rs:1/executes_husk_command", "src/"), "legacy-husk")
        for feature in (
            "cli-RootCommand/plugin",
            "tests-src/src/plugin/package.rs:1/language_only_package_installs_without_husk_or_native_companion",
            "tests-src/src/plugin/runtime.rs:1/neotree_search_virtualizes_deep_results_without_husk_rendering",
            "tests-src/src/highlighter.rs:1/markdown_fenced_husk_boundaries_and_custom_definitions_reparse",
            "tests-crates/crates/red-filetype/src/lib.rs:1/detect_husk",
        ):
            with self.subTest(feature=feature):
                self.assertEqual(scope(feature, "src/"), "editor")

    def test_scoping_preserves_evidence_and_keeps_new_items_open(self):
        catalog = {"groups": {"cli-RootCommand": dict(
            source="src/cli.rs", items=["husk", "plugin", "future"], mode="CLI",
            owner="main.k1", expected="Check arguments",
        )}}
        evidence = {"cli-RootCommand/husk": {"status": "partial", "note": "Historical comparison"}}
        report = list(rows(catalog, evidence))
        self.assertEqual([row["scope"] for row in report], ["legacy-husk", "editor", "editor"])
        self.assertEqual([row["status"] for row in report], ["partial", "unverified", "unverified"])
        self.assertEqual(report[0]["note"], "Historical comparison")
