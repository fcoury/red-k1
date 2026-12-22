# Red comparison inventory

Run from the K1 checkout with Python 3.11+ and an isolated clone of [the reference revision](https://github.com/codersauce/red/tree/705bf1bd203f49d99aeedd9468bad19a1ffa54bd).

```fish
git clone https://github.com/codersauce/red.git .cache/reference
git -C .cache/reference checkout --detach 705bf1bd203f49d99aeedd9468bad19a1ffa54bd
python3 tests/parity/inventory.py .cache/reference --report .cache/parity.csv
```

[The inventory](inventory.py) expands the source catalogs and recorded workflows into one CSV row per item. The compiler and editor do not read this file. The frozen [catalog](catalog.json) records the count and digest for each group. A change requires reviewing the source differences, updating the pin here and in CI and running the inventory with `--write-lock`.

The CSV keeps the entire reference catalog for auditing. Its `scope` column separates `editor` from `legacy-husk` following the [port scope decision](../../docs/port-plan.md#milestone-2--full-parity-with-rust-red). Only editor rows count toward acceptance. The report preserves earlier evidence for excluded work and grants it no parity credit. Shared editor tests remain in scope even when their names mention Husk.

[Evidence](evidence.json) is keyed by the CSV identifier. Unlisted entries stay unverified. Reference test names come from source scanning, so a row can describe a Rust implementation detail. Mark such tests internal only after documenting why they have no public behavior. The count includes overlapping workflows, cases and APIs. It cannot measure the percentage of the product implemented.

For a verified row, record `red`, `k1`, `platforms`, a short `note` and `tests` containing paths with test symbols separated by `#`. Check the cited tests in each release environment. The inventory validates evidence links and revision metadata. It does not run those tests. CI checks for catalog drift and lost evidence. Use `--accept` separately for final acceptance. It fails while any gaps remain.

A shared entry such as `theme/*` can record partial evidence for a check that runs against an entire catalog. A specific entry overrides it. The inventory rejects a shared entry with any status other than `partial`, so group checks can never grant acceptance.

Use `python3 tests/parity/plugins.py path/to/red` to verify the plugin scenarios with the reference binary. Use the same command with `bin/red-k1` for the port. See [testing](../../docs/testing.md#compare-plugin-runs) for the scope of these comparisons.

## Compare the updated editor

The frozen catalog and its evidence use `705bf1bd`. Compare new Agent and interface work against [`8d4f5bb0`](https://github.com/codersauce/red/tree/8d4f5bb0a05c16494cd1f8001247fc011853cbb8) in a second checkout. The comparison counts repeated test names, ignores line-number changes and leaves the original evidence in place. It does not detect changes inside a test body, so review the [source changes](../../docs/port-plan.md#december-22-update) too.

```fish
git clone https://github.com/codersauce/red.git .cache/editor-update
git -C .cache/editor-update checkout --detach 8d4f5bb0a05c16494cd1f8001247fc011853cbb8
python3 tests/parity/inventory.py .cache/reference --compare .cache/editor-update
cargo build --manifest-path .cache/editor-update/Cargo.toml --locked --release -p red --bin red
```

The new tool schema and dialog checks need the updated executable. Keep earlier results dated to their own revision. The final check still requires the full locked build and native workflows.

## Compare every key with recovery state

The original [per-key corpus](../reference.json) checks 734 events in 138 sequences. [The extended check](editor.py) adds [47 editing sequences](editing.json), [13 window sequences](windows.json) and [12 quote-key sequences](register-compat.json). All 1,263 steps run with the default bindings. The [live editor tests](../workspace_test.py) also check named and clipboard registers with `vim_register_prefix=true`. The pinned Rust binary supplies fresh expectations for the added inputs. It asks both editors for live schema 2 snapshots without closing the current insert or writing a recovery file. It also compares pending input, command prompt, viewport and rendered caret. Both drivers disable plugins, clipboard, AI, LSP and format-on-save.

From the isolated Rust checkout, copy the current `tools/oracle.rs` from K1 to `examples/red_k1_oracle.rs` and build with `cargo build --locked --example red_k1_oracle`. From red-k1 run the following command.

```fish
python3 tests/parity/editor.py .cache/reference/target/debug/examples/red_k1_oracle --report .cache/editor-gaps.json
```

The reference harness draws the initial viewport before the first key. Without this step a motion that only displays a warning can save the temporary gutter width from startup. The check requires the original states to match before comparing extended data. It accounts for temporary paths, capture times, distinct generated transaction IDs, unordered marks and omitted fields with their schema defaults. It verifies UUID uniqueness within each snapshot. Differences in content, order of edits, transaction boundaries, labels, saved revisions, marks, registers, jumps and split state fail the command. Each difference in the report identifies the case, key number and field. A match covers these scenarios only.

Run `python3 tests/parity/movement.py .cache/reference/target/debug/examples/red_k1_oracle --report .cache/movement-gaps.json` to compare 936 more Vim histories. This uses the same per-key state and recovery comparison. Supply group names such as `paragraph`, `sent-jumps`, `combined-find`, `match`, `percentage`, `line-put`, `after-page` or `last-page` before `--report` to narrow a run. Three `crlf-word` checkpoints verify the corrected column in the editor and both session records. The report retains the original values. Use `--strict` to require the exact Rust columns as well.

Run `python3 tests/parity/multi_cursor.py .cache/reference/target/debug/examples/red_k1_oracle` for Vim occurrence selection, vertical cursors, extend mode, edits, and undo after every key. Rebuild the oracle with the current `tools/oracle.rs` so it recognizes modified arrows. Run `python3 tests/parity/multi_cursor_writes.py .cache/reference/target/release/red` for 68 terminal histories including mouse input, configured mappings, overlapping selections, styled cells and exact saved bytes. Add `--time-navigation 7` to measure seven alternating pairs on a 1 MiB file with 131,072 matches. The sample ends when the attached client reports the new active selection.

Run `python3 tests/parity/vim_repeat.py .cache/reference/target/debug/examples/red_k1_oracle` to compare 195 Vim histories after each key. These cover forward and backward Visual selections, counted changes, Insert motion, autoindent, repeat and undo. Only the listed [#535](https://github.com/codersauce/red/issues/535) shifts can differ in the painted column. The edit position, session and other fields must still match. Run `python3 tests/parity/vim_repeat_writes.py .cache/reference/target/release/red` for 32 live histories. Each one saves the original edit, the repeat or follow-up edit and both undo steps. Both drivers accept `--strict` to report every cursor difference.

Run `python3 tests/parity/vim_numbers.py .cache/reference/target/debug/examples/red_k1_oracle` to check each key of 180 Vim number-editing histories. These cover decimal, binary and hexadecimal values, counts, progressive Visual operations, repeat, selection marks and undo. For the two CRLF histories that begin with `$`, the driver compares every changed field with a second Rust run that moves directly to the visible digit. Use `--strict` for the raw [#549](https://github.com/codersauce/red/issues/549) differences. Run `python3 tests/parity/vim_number_writes.py .cache/editor-update/target/release/red` for 23 live histories, including remapped keys, first saves and saves after undo. The older Rust binary uses a different foreground for the oldest-change warning in three cases.

Run `python3 tests/parity/line_endings.py .cache/reference/target/release/red` to check [#549](https://github.com/codersauce/red/issues/549). The driver checks `j$x` in Vim and `jlrZ` in Helix for LF, CRLF, CR, vertical tab, form feed, NEL and both Unicode separators. For each corrected Vim target a second Rust run moves directly to the visible letter. Check every styled cell, save and undo.

Use `python3 tests/parity/vim_navigation.py .cache/reference/target/release/red` for 72 terminal workflows. Check the styled screen and both cursors before an edit, then compare exact saves before and after undo. [Navigation tests](../navigation.k1) also check register shape, the intermediate jump list, grapheme integrity and near-edge viewport positions.

Use `python3 tests/parity/matchit.py .cache/reference/target/release/red` for nested pairs, quoted strings, Rust lifetimes, directives, tags, Bash and custom groups. These cases distinguish a cursor move from the full range consumed by an operator. The mapped select-around cases check four stale cursor positions separately under [#535](https://github.com/codersauce/red/issues/535). Compare every other cell, the status, the exact saved bytes and undo. [The K1 checks](../matchit.k1) include crossing ranges with multibyte characters and scratch use for 65,536 flat pairs.

Use `python3 tests/parity/vim_put.py .cache/reference/target/release/red` to compare linewise paste, operator counts and undo in shared windows. [The scroll tests](../scroll.k1) check the recorded viewport, focus changes and retained half-page counts. Four additional saves check that Visual Line paste preserves CRLF separators and an unterminated final line. Use `--strict` to show the raw differences in bytes and write notices.

Run `python3 tests/parity/vim_visual_put.py .cache/editor-update/target/release/red` for 172 terminal histories replacing character and line selections with text, entire lines and blocks. The checks compare the styled display, both cursors, saved bytes and undo. Run `python3 tests/parity/vim_visual_put.py .cache/reference/target/debug/examples/red_k1_oracle --oracle` to compare registers, undo history and cursor position after each key, including redo.

Run `python3 tests/parity/vim_structure.py .cache/reference/target/release/red` for Vim structural commands. The 94 workflows compare motions, selections, counts, swaps, dot, macros and boundaries, including an explicit query that replaces the defaults. Check history, selections, marks, registers and undo records for the default bindings with `python3 tests/parity/structure_state.py .cache/reference/target/debug/examples/red_k1_oracle`. Rebuild the reference driver after updating it. Both drivers now open the file type named by each case.

[Structural K1 tests](../structure.k1) check query compilation for 16 bundled language IDs, repeated captures, UTF-8 edits, nested argument lists, a search beyond the initial 32 KiB window and refusal above 2 MiB. The [importer](../../tools/runtime.py) checks the exact source and notices with `python3 tools/runtime.py .cache/editor-update --check`.

Use `python3 tests/parity/key_hints.py .cache/editor-update/target/release/red` for delayed popups, custom and inherited bindings, pointer movement, cancellation and disabled hints. The driver compares text, both cursor representations and every cell of each keymap popup. Check the host bindings and context lists against the pinned source with `python3 tools/actions.py .cache/reference --check`.

Use `python3 tests/parity/config_diagnostics.py .cache/reference/target/release/red` to check startup recovery and `:config-diagnostics`. Both editors read the same temporary configuration path. Compare a partial fallback with an invalid file that opens the picker automatically. Filter the messages, inspect a command-line override and jump to an original line. Check the configuration and source bytes again on exit.

Use `python3 tests/parity/bracket_themes.py .cache/reference/target/release/red` to compare matched brackets across the bundled themes. Check the underline, ink and fill both on and off the active line. The [highlight importer](../../tools/highlights.py) verifies the Rust, Bash, Lua, JSON and TOML grammar sources against the pinned dependency checksums.

Use `python3 tests/parity/syntax_views.py .cache/reference/target/release/red` for source colors, font styles, bracket pairs and counted jumps. Bash checks cover commands, flags, substitutions, branches and replay of an incomplete conditional. The `last-` cases verify that a file ending without a newline is highlighted through the last complete line, including after deletion and undo. The JSON and JSONC cases cover keys, escaped strings, comments, numbers, malformed input and undo under three themes. The Lua cases cover function calls, keywords, table literals, broken code and overlapping captures under three themes. The TOML cases check nested captures, dotted keys, comments, numbers, strings, edits and undo in three themes. The large Rust case moves well beyond the first viewport, edits a function name and checks undo. The prefix cases compare typing key by key, a single burst and bracketed paste. In an incomplete declaration those paths can leave different colors even when the final text is identical. After a build, `python3 tools/highlights.py .cache/reference --check` verifies the bundled query against the checksum-pinned grammar package, its license and Red’s theme mapping.

Use `python3 tests/parity/helix_views.py .cache/reference/target/release/red` for Helix split and window commands, selection modes, searches, undo, wrapping and end-of-file carets. The window cases exercise traversal, swaps, transposition, edge placement, separate jump histories and opening selected paths. Five mixed-ending cases check how Helix movements, copies, line selection, joins and insertions use LF even when the renderer shows additional rows. Mouse cases include Alt-click, reversed drags, release at another cell and insertion with three carets. The driver also compares colors on each source row through the first cell after its last glyph. A shared-document workflow compares the file bytes after four saves, including undo and redo from another window. The [Felix suite](../felix.k1) separately checks directed ranges and document contents after individual keys.

Run `python3 tests/parity/helix_completion.py .cache/reference/target/release/red` to compare candidate previews, filtering, cancellation, acceptance and undo. The tests check both split panes during a multiline Markdown preview, overlapping edits at multiple cursors, requests to a local server and saved bytes.

Run `python3 tests/parity/write_all.py .cache/reference/target/release/red` to compare two documents served by the same formatter. Check both files before releasing the first reply, then check their final contents, each notification and whether the editor stayed open. Forced writes skip the barrier. [External tools](write_external.py) check the recorded input and destination for each call, and the active file after `:wa`. [A gated process test](../formatter_test.py) types in the second document while the first process waits. The [lifetime tests](../write-all.k1) cover an unrelated edit during quit and retiring an incomplete group.

Run `python3 tests/parity/format_save.py .cache/reference/target/release/red` to compare Save As, regular saves and undo. The [local fixture](../lsp_save_fixture.py) holds initialization or formatting until the driver has checked both paths. Compare each server's document versions, URIs relative to its private root, formatting options, text changes and saves. Check a competing destination, stale and malformed replies, and a delayed shutdown. [Lifetime tests](../lsp-save.k1) release scratch before the reply and repeat rejection and cancellation.

Run `python3 tests/parity/helix_language.py .cache/reference/target/release/red` for Helix document highlights, range and document formatting, rename prompts, code actions, document and workspace diagnostics, error filtering, diagnostic navigation, line details, language-server jumps, signature help and hover cards. The code-action fixture holds a reply until both editors display the same loading frame and records the selected command without running it. The default command checks exercise the Rust spellings with K1-only language commands disabled. After Vim jumps, three hover frames and three diagnostic frames check the approved cursor correction for [Rust #535](https://github.com/codersauce/red/issues/535) separately. The follow-up edits, saves and undo must still match. The local server checks UTF-16 positions, returns multiple destinations and holds replies across edits and window changes. The driver compares request parameters, source and preview styles, cursors, file bytes and undo in both editors. Use the case names as extra arguments to narrow the comparison.

Use `python3 tests/parity/split_reload.py .cache/reference/target/release/red` for external changes in a tall Vim split. Compare the cursors, first visible rows and saved bytes after an edit and undo. Three focused cases check the visible cursor against the deleted character separately because of the stale-column behavior in [Rust #535](https://github.com/codersauce/red/issues/535). Add `--strict` to report those raw differences.

Use `python3 tests/parity/helix_reload.py .cache/reference/target/release/red` for automatic and explicit reloads, changes around two selected words, line endings and split-specific ranges. The two isolated runs compare source colors, cursors, status and file notices, replacing only the variable temporary path. Both check the file bytes after each write and undo. [K1 tests](../helix-reload.k1) exercise the bounded fallback and reconstruct 500 random replacements.

Run `python3 tests/parity/helix_clipboard.py .cache/reference/target/release/red` for multi-selection clipboard commands. In-memory clients supply system and primary text, reject writes, simulate external copies and exercise legacy attachments. A private PTY captures OSC 52 output from the K1 client against both owners. The in-memory provider also checks clipboard searches, nested macros, invalid notation and their read and write order. The [Felix harness](../felix.k1) follows Rust’s special register-copy token for F12. A separate session sends an ordinary F12 event. The test checks decoded fragments, ordering, terminal frames, saved bytes and undo without reading or writing a desktop clipboard.

Run `python3 tests/parity/helix_filters.py .cache/reference/target/release/red` on Unix to test late filter results after the cursor moves away and back. Closing the originating split and keeping only a different split both stop the child process. The driver checks that a new filter can run and that undo restores the file.

Use `python3 tests/parity/windows.py .cache/reference/target/release/red` for keyboard and mouse divider changes, nested splits, zoom and balance. Compare the full styled grid and both cursor positions through focus loss, an interrupted drag and terminal resizing. The [callback comparison](file_events.py) also checks the order of individual divider moves within a single input batch.

Use `python3 tests/parity/divider_themes.py .cache/reference/target/release/red` for the split divider at rest, during keyboard resize and after release. Check every cell across all bundled themes and 12 fixtures with transparency, low contrast and accent fallbacks.

Run `python3 tests/parity/panels.py .cache/editor-update/target/release/red` to compare the saved NeoTree size on each axis, the source position after moves, resize mode, zoom and resetting preferences. [Additional tests](../panel_layout_test.py) cover restart, dragging, an external Lua panel and isolated workspace preferences.

Use `python3 tests/parity/markdown.py .cache/reference/target/release/red` to compare live headings, tasks, code fences, undo and picker history. Run `python3 tests/parity/links.py .cache/reference/target/release/red` to compare reference links, duplicate anchors, percent-encoded filenames and a reused split containing unsaved edits. [Local tests](../markdown_test.py) also check failed links, changing focus and clearing a route.

Run `python3 tests/parity/markup.py .cache/reference/target/release/red --tables` for 22 Markdown states and 13 full table screens. It compares the visible text, caret and feedback for inline markup, source reveal, alignment, Unicode, wrapping and clipping.

Use `python3 tests/parity/blocks.py .cache/reference/target/release/red` to compare 17 full Markdown screens at multiple widths. This covers block navigation, frontmatter, formulas, flowcharts, sequence messages, state changes, pie charts, class relationships and an unsupported diagram. It samples the reference renderer’s behavior. Arbitrary Mermaid graphs are still an open area.

Use `python3 tests/parity/explore.py .cache/reference/target/release/red` to compare 26 complete grids and cursor positions in isolated sessions. It covers file-local references, explicit types, the review trail, shortcut help, double-click follow, sidebar jumps and Markdown headings.

Use `python3 tests/parity/explore_project.py .cache/reference/target/release/red` for project and review indexing. Each session gets a fresh repository, two commits, an untracked source, ignored files and a directory with another call site. The test follows references in file order and checks the review summary against the parent commit.

Run `python3 tests/parity/plugin_json.py .cache/reference/target/release/red` to compare Lua types, complete re-encoded JSON strings and the first diagnostic line for malformed input. The cases check explicit nulls, empty containers, Unicode escapes, object key order, signed zero, large integers and decimal rounding. For sparse or cyclic tables and other invalid values, verify the plugin source path and line as well as the diagnostic.

Run `python3 tests/parity/plugin_helpers.py .cache/reference/target/release/red` to compare Lua text helpers. The driver checks offline return values and helper calls, then compares the same commands on screen. It covers Unicode whitespace, contextual lowercase and UTF-8 offsets inside a scalar.

Run `python3 tests/parity/lua_values.py .cache/reference/target/release/red` for [Lua helper values](lua_values.py). Each command runs offline and in both live editors. Compare the full report, stored output and styled screen. The cases include return counts, Unicode scalar offsets, nested values, color forms and the 1,000-line diff preview limit.

Run `python3 tests/parity/plugin_author.py .cache/reference/target/release/red` to compare plugin author commands, both output streams, exit codes and files in temporary homes. The driver requests examples for every Lua symbol and event. It accounts for the temporary roots and executable name in command suggestions, usage and guides. The generated project files must match byte for byte.

Run `python3 tests/parity/lua_context.py .cache/reference/target/release/red` with the local language-server fixture to compare Lua's context reply and the full terminal grid. The plugin stores the reply in its temporary home. No provider starts. The driver checks omissions, selections, Unicode truncation, and diagnostics crossing the excerpt boundaries. It checks the visible NUL marker separately.

Run `python3 tests/parity/control_targets.py .cache/reference/target/release/red` to check [#548](https://github.com/codersauce/red/issues/548). K1 draws a dot for each control byte. The driver edits that byte and its neighbor in Vim and Helix, checks both saves and both undos, and compares the highlighted cell against a separate Rust run with a literal dot.

Run `python3 tests/parity/lua_arguments.py .cache/reference/target/release/red` to compare live command input, typed values, error messages and the next valid command after each rejection.

Run `python3 tests/parity/lua_records.py .cache/reference/target/release/red` to compare the four event recorders. The live tests check the styled message for cursor, mode and search events. Offline tests compare the exit status, exact JSON and standard error when a recorder needs a live editor.

Run `python3 tests/parity/plugin_events.py .cache/reference/target/release/red` to compare the movement events a Lua plugin receives. The handler checks three synchronous snapshots for each queued movement and reports the editor’s grapheme position, the UTF-16 column and the byte offset. A second command reads the current cursor, viewport and windows through the request API. The driver compares both styled screens in each scenario.

Run `python3 tests/parity/references.py .cache/editor-update/target/release/red` to compare Find References in a local project. Check Vim `Space k`, the Helix plugin command, both declaration settings, UTF-16 positions, cross-file history and filtering. The server fixture holds two progress tokens open, retries empty or timed-out replies and releases cancelled requests after further input. The driver waits for the same spinner phases, compares styled cells and checks the ordered document messages and progress acknowledgments.

Run `python3 tests/parity/inlay_hints.py .cache/reference/target/release/red` with the local [inlay fixture](inlay_hints.py). It compares requested ranges, callback IDs, nested hint data, malformed replies and the bundled plugin’s rendered labels. Pass `timeout` separately for the real 30-second provider deadline. [Request lifetime tests](../plugin-symbols.k1) reject older answers after an edit and undo or replacement of the Lua worker.

Run `python3 tests/parity/clang_inlay.py .cache/reference/target/release/red` with an installed `clangd`, then repeat with `--sync`. The test changes a C call from two arguments to one and checks the hint, exact file and undo steps. The formatting case expects clangd to fold the short function onto one line, as in Apple clangd 21.0.0.

Run `python3 tests/parity/symbols.py .cache/editor-update/target/release/red` with the local [symbol server](../symbol_lsp_fixture.py) to check the bundled breadcrumb bar. Compare full styled frames, cursor positions, ordered language-server requests and notifications after initialization, and the exact bytes after a UTF-16 jump, replacement and undo. The fixture also delays and reverses replies after editing the document. The same driver exercises the document and workspace symbol pickers, nested branch guides, filtering, previews, command aliases and Helix navigation. Raw request IDs and temporary directory names differ between sessions.

Run `python3 tests/parity/unavailable_picker.py .cache/reference/target/release/red` for [#547](https://github.com/codersauce/red/issues/547). Four isolated reference cases verify the unexpected saves and undo. Twelve K1 workflows cover disabled plugins, malformed settings, remapped commands, Helix and paste, then check the first edit after Escape. The [in-process tests](../buffer-picker.k1) also reject Escape from a macro or a repeated key.

Run `python3 tests/parity/symbol_input.py .cache/editor-update/target/release/red` for the [Document Symbols safety exception](https://github.com/codersauce/red/issues/546). A local fixture holds the reply while the client types `dd`, cancels or opens another picker. The two Rust reproductions save a disposable copy before and after undo. The K1 runs check the displayed query, cancellation ID, document notifications and saved bytes. A separate [lifetime test](../plugin-symbols.k1) covers a reply already running inside Lua.

The malformed-symbol case waits for both startup symbol requests before attaching the terminal. This keeps the first movement separate from the initial bar layout. An immediate attachment can give Rust an extra `window:layout_changed` event on the first movement, triggering a third request. The driver retains the complete protocol log.

Run `python3 tests/parity/overlays.py .cache/reference/target/release/red` to compare plugin overlays. The driver checks width in display cells, both truncation directions, light and dark colors, alignment, resize, spinner phases and replacement. A late update after removal must leave the old overlay closed.

Run `python3 tests/parity/window_bars.py .cache/reference/target/release/red` to check per-window Lua bars, their priorities and how closing a single bar affects another split. The fixture checks both columns of a wide glyph, the ends of clickable segments, truncation markers, and the text a plugin actually receives on each click.

Run `python3 tests/parity/mouse_selection.py .cache/reference/target/release/red` for Vim mouse selection. Compare the styled screen, cursor, pasted selection and file after undo. Save-time formatting is disabled here so spaces at the selection boundary survive the write. [Interruptions](../text-mouse.k1) cover changes of focus, window size and document revision.

Run `python3 tests/parity/mouse_scroll.py .cache/reference/target/release/red` to check pointer capture in Vim and Helix. Cross a divider, hold the pointer outside the window, release, reconnect, delete and undo. Compare settled rows and saved bytes because the owners publish intermediate frames on different schedules. The [timer test](../text-mouse.k1) advances 32 times without sleeping and checks that focus loss, resize, release and disconnect stop the selection.

Run `python3 tests/parity/mouse_insert.py .cache/reference/target/release/red` to start a selection while typing. Check Insert-mode return after Escape, yank, delete and change, including a drag to the end of the last line. Save after typing and after each undo. Delete commits before typing resumes. Change and replacement text share a transaction.

Run `python3 tests/parity/directory_buffers.py .cache/reference/target/release/red` for directory arguments, splits, reload and read-only commands. The driver checks the original filenames and file bytes after every step, including an escaped newline and a literal backslash. Add `--large` to check the final row and compare the files before and after navigating a folder with 50,001 entries. Run `python3 tests/parity/directory_restore.py .cache/reference/target/release/red` with tmux to exchange snapshots after changing, removing or replacing a directory. [The memory test](../directory-buffer.k1) checks the retained paths after scratch resets.

Run `python3 tests/parity/long_lines.py .cache/reference/target/release/red` to compare wrapping around 16 KiB, screen motions, splits, mouse input, exact saves and undo. When a Vim jump leaves the edit target off screen in Rust, the driver also approaches the same byte from below and compares the full revealed grid. For the [Helix wheel discrepancy](https://github.com/codersauce/red/issues/536) it checks the pre-scroll selection and the exact replacement or insertion byte.

Run `python3 tests/parity/vim_objects.py .cache/reference/target/release/red` to compare inner and around words, counted objects, Visual motions, and the column remembered after `$` or End. Each case compares styled screens and cursor positions, saves the result, undoes it and checks both files byte for byte. The default leaves Visual `o` unbound. Set `vim_visual_swap = true` to enable the K1 shortcut.

Run `python3 tests/parity/vim_blocks.py .cache/reference/target/release/red` to compare rectangular edits across unequal line lengths, including rows ending at either edge of the rectangle. Insert and Change skip rows that stop before the left edge. Append pads them. Copy and paste preserve virtual spaces. The suite checks emoji insertion and files without a trailing newline. For [#550](https://github.com/codersauce/red/issues/550), run `python3 tests/parity/vim_block_cells.py .cache/reference/target/release/red`. The [cell checks](vim_block_cells.py) use explicit display columns to verify selection colors on tabs, wide characters and combining accents. They require the same text and caret. Both saves, including undo, must match the reference in each case. The `put-*` histories paste a character or block register into an active block. They include a counted paste, rows shorter than the insertion column and a block that extends past the end of the file.

Run `python3 tests/parity/vim_transform.py .cache/reference/target/release/red` for Vim case operators, character, line and block replacement, and Unicode case changes across Helix selections. The tests compare styled screens, written bytes and undo. They also check the expected output of the matching examples in Rust Red’s `tests/editing.rs`.

Run `python3 tests/parity/vim_block_lines.py .cache/reference/target/release/red` for linewise registers over a block. The driver checks each paste and its undo. When a block cuts through a tab or wide character, both `p` and `P` preserve the cells outside the rectangle with spaces. A paste at the end of a file without a final newline keeps a CRLF pair together. The driver checks the specific corrected cells and both byte strings for those differences. Use `--strict` to require identical results throughout.

The editor uses [K1 case mappings](../../services/case-data.k1) for the scalars where Rust’s Unicode 17 tables differ from the bundled utf8proc. To verify the table and compare upper, lower and toggle output for every Unicode scalar, run these commands in fish. Use a Rust compiler with Unicode 17, such as Rust 1.99.1. The exporter runs separately from the editor.

```fish
make check
set cases (mktemp -d)
rustc -O --edition=2021 -L native=libs tools/case-probe.rs -o "$cases/probe"
"$cases/probe" "$cases/reference" > "$cases/mappings.k1"
cmp services/case-data.k1 "$cases/mappings.k1"
env RED_K1_CASE_DATA="$cases/reference" ./tools/k1 test . --sanitize -- test-casing
```

[Diagnostic escaping](../../document/escaped.k1) uses the same scalar categories as the editor. The [offline probe](../../tools/escape-probe.rs) records where Rust’s Unicode 17 formatter differs. Quoted text escapes combining marks throughout. An unquoted file name keeps combining marks attached to preceding characters. Compare both outputs byte for byte over every valid Unicode scalar.

```fish
make check
set escapes (mktemp -d)
rustc -O --edition=2021 -L native=libs tools/escape-probe.rs -o "$escapes/probe"
"$escapes/probe" "$escapes/reference" > "$escapes/escape-data.k1"
cmp document/escape-data.k1 "$escapes/escape-data.k1"
env RED_K1_ESCAPE_DATA="$escapes/reference" ./tools/k1 test . --sanitize -- test-escaping
```

Run `python3 tests/parity/scrolling.py .cache/reference/target/release/red` to compare Vim paging, line scrolling, jumps and the mouse wheel. Tests include custom scroll distances, zero wheel movement, wrapping, wide characters, scroll margins and split focus. A pending count must survive physical Page keys that have no default Vim binding.

Run `python3 tests/parity/helix_wheel.py .cache/reference/target/release/red` for Helix wheel input before and after a selection exists. Compare the viewport, clicks, multiple ranges, Insert, replacement, saves and undo. For [Rust #536](https://github.com/codersauce/red/issues/536), the test takes the true selection and status from the preceding Rust frame. It checks the corrected cells separately while requiring the same file bytes for every edit.

Run `python3 tests/parity/editor_views.py .cache/reference/target/release/red` to compare full styled screens with the bundled breadcrumb and indent guide plugins running. The checks cover split focus, window resizing, Unicode paths, wrapped lines, Vim and Helix selections, counted half pages and automatic word completion. After shifting indentation, five screens check the actual edit target separately from Rust’s misplaced block cursor. The replacement and two undo steps must produce identical files. On first attach Rust can show either the old or the new last row of guides. Two startup screens require K1 to match the complete Rust grid at the same position after scrolling. Only Rust’s early guide cells may vary.

Run `python3 tests/parity/plugin_dialogs.py .cache/editor-update/target/release/red` for the Lua input and confirmation APIs. Check the styled dialog, numeric handle, selected item, submitted text and cancellation, including callbacks that open a second dialog. The [ownership tests](../plugin-dialog.k1) repeat dismissal across scratch resets, replace a plugin with the same name and reject clipboard text arriving after a field changed.

Run `python3 tests/parity/lua_mark_args.py .cache/reference/target/release/red` to compare each fixture’s full response and error status. Run `python3 tests/parity/lua_decorations.py .cache/reference/target/release/red` for [live decorations](lua_decorations.py), including column, end-of-line and right-aligned anchors. The tests cover overlapping layers, buffer changes, selection contrast, wrapping, tabs and horizontal clipping.

Run `python3 tests/parity/markdown_inline.py .cache/reference/target/release/red` to compare emphasized text, links and code spans while moving the cursor and resizing. Add `--all-themes` to compare the active and inactive row under every bundled palette.

Run `python3 tests/parity/lua_gutter.py .cache/reference/target/release/red` for [Lua gutter signs](lua_gutter.py). The driver compares complete styled rows across splits, wrapped lines and horizontal scrolling. It checks which sign wins when multiple plugins or diagnostics mark the same line. The [lifetime test](../plugin-gutter.k1) replaces 400 indexed positions across two buffers, drops the event arena and checks that clearing a namespace reveals the older sign.

Run `python3 tests/parity/lua_composer.py .cache/reference/target/release/red` for [Lua composers](lua_composer.py). A second plugin listens for the same numeric event. Only the opener should receive text or cancellation. The driver also checks history recall, paste, resize, undo and cleanup of the reserved `picker:802` preference.

Run `python3 tests/parity/neotree_files.py .cache/editor-update/target/release/red` to drive those prompts from the bundled tree. It checks the screen and file contents after every action in a temporary Git repository. The delete tests compare default cancellation with deliberate choices. Only the cancel path opens a trash confirmation.

Run `python3 tests/parity/neotree_restore.py .cache/editor-update/target/release/red` with tmux to compare standalone `--resume` screens, cursor positions and schema 2 panel state. Selected cases open the snapshot from each editor in the other one. The test also checks the file bytes, unrelated extension data, disabled plugins, filtered marks, stale selections and paths that try to escape the workspace.

Run `python3 tests/parity/file_workspace.py .cache/reference/target/release/red` to compare the exact Lua `file_workspace` result and the styled tree. Cases cover nested Git checkouts, a `.git` file, a local language server, missing Pyright, files outside the project and an unnamed draft. Track a file in each test checkout so Git reports the untracked sibling separately.

Run `python3 tests/parity/neotree.py .cache/editor-update/target/release/red` to compare the bundled tree in workspace and document roots. Tests compare the full grid, cursor and styles after navigation, double-clicks, marking, resizing, watching and opening paths. Search cases cover `/` jumps, `D` directory searches, kept `f` filters, reveal, quick input and returning to the saved selection. They verify the Git index and both source files. The `help-repeat` case selects a help entry, reopens and cancels the picker, moves in the tree and opens help a third time. If activation and input race, Rust can act on the root or the revealed row. [The local test](../workspace_test.py) sends **Ctrl-E** with **x** or a complete search query and verifies the saved file bytes.

Run `python3 tests/parity/tree_panel.py .cache/reference/target/release/red` for custom Lua trees. It compares each complete panel event, including row identity, selected index, styles and loading notices, alongside the styled terminal grid. The prompt undo case compares event payloads in the standalone editors because the session client reserves Ctrl-Z for detach. [The lifetime checks](../tree-panel.k1) cover the 192-row selection boundary, a reordered double-click, a rejected cycle, duplicate IDs, late pastes and queued input on focus loss.

Run `python3 tests/parity/file_operations.py .cache/reference/target/release/red` to drive the live Lua `workspace.file_operation` API. Each run uses a temporary project with a sibling directory outside the workspace. Compare complete callbacks, synchronous error results, styled screens, file modes and bytes, link targets and a save and undo after moving an edited file. Verify file timestamps against each fixture's own metadata. The removal cases include selecting a parent and its children together, two hard links and deleting an edited file before saving it under another name. The [race tests](../file-operations.k1) create a competing destination after preflight and check that no partial copy remains.

[File operation tests](../plugin_files_test.py) isolate the Linux Trash in a temporary `XDG_DATA_HOME` and check that a failed restore leaves both entries intact. The [storage tests](../file-trash.k1) also exercise a replaced record and two removals with the same name. On macOS the process test checks the unsupported restore reply without invoking Finder.

Run `python3 tests/parity/plugin_directory.py .cache/reference/target/release/red` to compare live Lua directory listings, callbacks and changes to watched folders. The fixtures cover local, inherited and global ignores, relative paths through symlinks, sorted entries and twelve requests arriving together. Linux also tests a filename containing invalid UTF-8. The [local process tests](../plugin_directory_test.py) check the alias and original file bytes.

Build `red-fff-parity` with `cargo build --release --locked -p red-fff-parity` in the pinned Rust checkout, then run `python3 tests/parity/workspace_content.py .cache/reference/target/release/red-fff-parity`. Compare the disk worker against Red’s own engine in a plain folder, a Git checkout and a linked worktree. Results can arrive in different file order. Check every matching line, byte range, scalar highlight, error and limit. Following links is off by default. The tests require exact results for links outside the workspace when a caller explicitly sets `follow=true`, as well as when the option is absent or false.

Run `python3 tests/parity/content_requests.py .cache/reference/target/release/red` to exercise the Lua API in both live editors. Check the first preview, final callback, totals, cancellation of active and queued requests, overwriting a matching file, and dense results with and without previews. The [lifetime tests](../content-search.k1) check repeated cancellation, process teardown and the difference between document and search byte boundaries.

Run `python3 tests/parity/project_search.py .cache/reference/target/release/red` for **Space g** in Vim and **:ProjectSearch** in both modes. The first query can arrive in the same terminal read as the command. Tests use disposable sibling folders to check the default link filter, explicit following, display spelling and unchanged target bytes. Compare the complete grid, cursor and styles, including a layout change between 99 and 100 columns. Exercise preview paging, keyboard and pointer controls, search history, filters, export, opening a split, saving and undoing. An additional cancellation case verifies the original file bytes.

Run `python3 tests/parity/shortcut_help.py .cache/editor-update/target/release/red` for keyboard help in Normal, Insert, Visual and Find in Files. Switch between active shortcuts and the read-only catalog, page through the list, filter by context and return to the same draft. The [lifetime test](../content-search.k1) replaces a picker while shortcut help is open.

Run `python3 tests/parity/workspace_paths.py .cache/reference/target/release/red` to compare the path search results a live Lua plugin saves and reads back. Check every ranked match, parent, Unicode highlight and styled screen. Separate cases cover the 48-match limit, hidden paths, symlinks, replacing a failed index, saving files and invalidating the cache. The [lifetime tests](../path-search.k1) also reload a plugin with an outstanding request.

Run `python3 tests/parity/lua_timers.py .cache/reference/target/release/red` to compare timer IDs, simulated time, debounced callbacks and deferred replies before and after reload. The [live version](lua_timer_live.py) checks registration order, cancellation, a burst of 160 callbacks, ID shape and the monotonic clock. It compares the results stored by the plugin and the final screen. The `latest` case in [Git status](git_status.py) holds the first process open and verifies that a newer request stops it.

Run `python3 tests/parity/git_status.py .cache/editor-update/target/release/red` to compare `workspace.git_status` and `workspace.cancel_git_status` from a live Lua plugin. The checks cover nested and linked checkouts, a retargeted symlink, ignored paths, directory precedence, 1,200 changed files, Git failures, edits, cancellation and out-of-order replies. Request IDs are local to each run. Each callback checks its own ID. [The process tests](../plugin_git_test.py) also reload the plugin during a blocked scan and check that the old process exits.

Run `python3 tests/parity/changed_files.py .cache/reference/target/release/red` for Helix **Space g**. Both sessions get fresh repositories at the same absolute path because the fuzzy filter can match directory names. Check the styled grid, both cursors, Git index entries and working files after every input. Cases include renames, staged and deleted paths, selection beyond 500 hits, a delayed scan after Escape, a failing Git command, preview paging, invalid UTF-8, an edit followed by save and undo, and the jump back. Only the phase of the busy spinner is normalized.

Run `python3 tests/parity/git_dialogs.py .cache/editor-update/target/release/red` for [Git input and confirmation dialogs](git_dialogs.py). Each trial initializes a private repository with no remotes. Verify the working file, index and HEAD at each step. Discard and Reset Hunk default to Cancel. The driver checks successful changes, rejected patches, and both detached and named worktrees with their files and branch tips.

Run `python3 tests/parity/git_hunks.py .cache/editor-update/target/release/red` to check editor hunk jumps, jump history, background sign refresh, exact saves after a delete and undo, and the index after staging or rejecting a change. Only the generated directory name in write confirmations is normalized.

Run `python3 tests/parity/git_range.py .cache/editor-update/target/release/red` to review local revisions, staged files and working-tree changes. Each case compares the two sides, preview targets, selected lines and the result of returning to the dashboard. The driver checks the Git index and working files after each step, then verifies the commit ID. [Row tests](../workspace-pairs.k1) cover missing final newlines, uneven replacements and metadata updates.

The `word-*` cases in that driver toggle Smart Words with `H`. They compare styled cells after navigation, wrapping and horizontal scrolling, including Unicode and tabbed lines. [K1 tests](../workspace-words.k1) check the byte ranges and the fallback to line colors for blocks over 128 lines per side or 32 KiB, pairs over 8 KiB and replacement groups over 262,144 token comparisons.

To verify the checked-in [word properties](../../document/word-data.k1) and run the full Unicode 17 word-boundary corpus, use `python3 tools/word_classes.py /path/to/unicode-segmentation-1.13.3 --verify`. The [offline exporter](../../tools/word_classes.py) checks both source hashes. Omit `--verify` to regenerate the table and its [license](../../licenses/unicode-segmentation.txt). The application build uses only the generated K1 data.

Run `python3 tests/parity/git_commit.py .cache/editor-update/target/release/red` to compare the [manual commit editor](git_commit.py). The driver creates private repositories without remotes. It checks the index and working files at each step, then verifies each new commit's message, parent and tree. The cases include cancellation, undo, an unsaved split, and both ways of amending a commit.

Run `python3 tests/parity/git_generation.py .cache/editor-update/target/release/red` to drive **Generate message** against a [local Codex process](../git_generation_fixture.py). Compare screen cells, prompt bytes, tool refusals and commit IDs. The driver verifies each client version against its own executable and ignores connection-local request IDs. A temporary Git wrapper fixes author and committer timestamps. It also runs the staged and unstaged gutter diffs in both completion orders because the Git plugin shares their color state. Pass `timeout` separately to observe both 45-second deadlines and late replies. The `plugin-ready`, `plugin-command` and `plugin-disabled` cases run a separate Lua script outside a Git repository. They compare callback values, prove that startup works without a keystroke and check that `disable_ai` prevents provider launch. [Ownership tests](../agent-commit.k1) interleave drafts with an active conversation, reuse callback numbers across workers and replace the worker during startup.

Run `python3 tests/parity/git_dashboard.py .cache/editor-update/target/release/red` to compare Git dashboard frames, cursors, exact index entries and working files in temporary repositories. The setup creates only local commits. No remotes are configured. The trials cover navigation, filtering, metadata, line and hunk staging, unstaging and deleted paths. Add case names to run a subset.

Run `python3 tests/parity/rpc_activation.py .cache/reference/target/release/red` for command and event startup. Compare complete command arguments, ordered event payloads, activation checkpoints and failure notices. Hold the handshake open to test repeated commands and file events. The `methods` case compares the complete ordered host method list, including `red/ClipboardWrite`. [Host tests](../rpc-activation.k1) check that queued payloads outlive input frames, the 65th stops only the overloaded worker, and an undeclared subscription receives nothing.

Run `python3 tests/parity/rpc_lifecycle.py .cache/reference/target/release/red` to compare the shutdown exchange. Local workers record method order and IDs in isolated sessions. Two deliberately unresponsive plugins test concurrent deadlines. The [K1 tests](../rpc-exit.k1) also exercise replacement while an old command is pending and repeated launches of one plugin.

Run `python3 tests/parity/rpc_protocol.py .cache/reference/target/release/red` for live RPC framing. [Red’s 16 v1 cases](rpc_v1_envelopes.jsonl) are unchanged from [the pinned corpus](https://github.com/codersauce/red/blob/705bf1bd203f49d99aeedd9468bad19a1ffa54bd/tests/fixtures/rpc_v1_envelopes.jsonl). The driver compares replies, command IDs, subsequent requests and stop reasons with two isolated installations. It checks the 8 MiB frame limit including the newline. [Host tests](../rpc-wire.k1) check all classifications, errors and 64 rounds of stale responses.

Run `python3 tests/parity/rpc_picker.py .cache/editor-update/target/release/red` for two temporary plugins using the same local picker ID. Compare the request replies, styled screens and per-owner event streams. Include object and array inputs, the 4,096-item limit, validation before replacement, cancellation, connection loss and filtering. [Host tests](../rpc-ui.k1) cover retained data, replacement with shortcut help open, and reloading the same plugin.

Run `python3 tests/parity/rpc_clipboard.py .cache/reference/target/release/red` to compare [clipboard writes](rpc_clipboard.py) without using an OS clipboard. An in-memory session client checks the original RPC IDs, JSON errors, empty text, embedded NUL, UTF-8 chunk boundaries and the 1 MiB limit. It also verifies K1 rejects unsolicited or repeated writes and drops permission on disconnect. An attached owner confirms that it queued the text. Only the client can observe local delivery. The [private terminal test](../rpc_clipboard_test.py) decodes OSC 52 and checks macro rejection and the terminal limit.

Run `python3 tests/parity/rpc_panels.py .cache/reference/target/release/red` to compare docked text panels. Two local RPC packages reuse a panel ID. Compare method replies, painted cells, cursor positions and per-owner event streams through key bindings, clicks, content replacement and disconnect. [Host tests](../rpc-panels.k1) replace models across scratch resets and reject stale F1 actions. The `overwide`, `overhigh`, `oversize`, `opposite` and `limit` cases exercise layouts large enough to cover the document. Keep the original replies and events. Check the corrected screens against a second Rust run that reserves ten editor columns or five rows. Use `--strict` for the original frames. [The resize comparison](panels.py) checks the 35×11 case in [#553](https://github.com/codersauce/red/issues/553) against a Rust view of the file, a docked view, both saves and undo. The [process regression](../panel_layout_test.py) also checks the saved dimensions on restart.

Run `python3 tests/parity/rpc_edits.py .cache/reference/target/release/red` for Apply and Undo. The [package fixture](../rpc_status_fixture.py) waits while the driver types, switches buffers or closes the target. It sends actual transaction IDs back to the editor. Only the independent comparison replaces opaque IDs with their producing step and checks uniqueness. The [host checks](../rpc-documents.k1) assert that a rejected batch leaves undo and the revision untouched.

Run `python3 tests/parity/rpc_documents.py .cache/reference/target/release/red` for two locally installed RPC packages. Follow actual document IDs across creation, splits, selection, rename, reindexing and close. Compare snapshots, exact saves, styled screens and each owner's event stream. [Host tests](../rpc-documents.k1) check document lifetime after disconnect, coalescing and the 8 MiB response limit including the request ID.

Run `python3 tests/parity/rpc_storage.py .cache/reference/target/release/red` for configuration and storage replies across two locally installed RPC packages, normal removal, reinstall and purge. The `purge` and `purge-count` cases check both plugins’ data directories and replies after reinstall. K1 must clear only the removed plugin’s values. [Rust #552](https://github.com/codersauce/red/issues/552) tracks the two values that remain readable in Rust. Use `--strict` to expose both raw differences. The driver uses disposable homes and keys.

Run `python3 tests/parity/storage_scope.py .cache/reference/target/release/red` to check the same keys across independent launches. Separate Agent history by provider and workspace, sessions by workspace and content filters by checkout. The Agent test uses a local script and disables both provider executables. Include an unrelated plugin, malformed filters and a symlink whose target must remain untouched.

Run `python3 tests/parity/storage_order.py .cache/reference/target/release/red` to compare every stored slot after successful and failed commands, nested callbacks, delayed replies and canceled searches. Each case seeds an existing value so a discarded write is distinguishable from deletion. The [lifetime tests](../plugin-storage.k1) reset scratch between staging and reading, exercise a second owner and check the batch limits.

Run `python3 tests/parity/lua_storage.py .cache/reference/target/release/red` for Lua storage keys across restarts. Check case differences, Unicode normalization, path separators, empty strings and embedded NULs. Four invalid calls are checked live and offline. The [K1 storage tests](../plugin-storage.k1) also exercise case-preserving legacy filenames and RPC limits.

Run `python3 tests/parity/rpc_messages.py .cache/editor-update/target/release/red` for native plugin notices. Two isolated packages use the same issue key. The driver checks that only the publisher can resolve an issue, an invalid update leaves the old remedy intact, and transient messages never enter history. Compare the advertised notification methods, exact responses, severity markers and the styled message browser.

Run `python3 tests/parity/rpc_status.py .cache/reference/target/release/red` to install two RPC fixtures in temporary homes and compare exact replies and styled status lines. The driver checks ordering, placement, narrow terminals, rejected updates, repeated clears and disconnects. It also checks that invalid request framing removes only the offending plugin's text.

Run `python3 tests/parity/macro_plugins.py .cache/reference/target/release/red` for gated plugin commands during Vim macros and key bindings. The [worker](../rpc_gate.py) returns success, denial, an invalid result or a process exit after a snapshot of a Unicode file with CRLF. The driver also verifies undo after plugin edits and checks a known [unsafe reference behavior](../../docs/compatibility.md#decisions-that-matter-when-switching). K1 preserves the original bytes on denial. [Local tests](../macro_plugin_test.py) cover counted and nested playback, interruption, Lua, lazy activation, busy workers, resize and reconnect.

Run `python3 tests/parity/inline_prompt.py .cache/reference/target/release/red` for source targets, Unicode drafts, split and resize behavior, keyboard help, mouse hits and draft recovery. An isolated provider stub checks that opening, saving and discarding a draft send nothing. The light and dark runs compare foregrounds, backgrounds, bold keys and italic cards. [Process tests](../assist_test.py) check actual submissions, late replies, other splits and changed targets. The opt-in context preview has a separate Ctrl-S send path.

Run `python3 tests/parity/inline.py .cache/reference/target/release/red` for 25 offline history screens across three terminal sizes. The two exports must have identical bytes, private permissions and no overwrite on a second attempt. With tmux installed, `python3 tests/parity/inline_recovery.py .cache/reference/target/release/red` compares 58 restored screens across four workflows. It checks each row through the last visible character, including Markdown answers, links, diff backgrounds and selected comments. The `pin` and `comment` histories check both restore keys, resolution and exported identities. For `edit` and `pin`, both editors reopen and undo a K1 transaction without another call to the offline fixture. [Lifetime tests](../inline-history.k1) cover scratch resets, repeated dismissal and separation from Agent tool state.

Use `python3 tests/parity/languages.py .cache/reference/target/release/red` to reload a language over a dirty file. It verifies an invalid replacement leaves the active definition usable and checks comment toggling and undo. [The local LSP fixture](../language_test.py) also records which changed servers receive the current contents of open documents.

Run `python3 tests/parity/set_options.py .cache/reference/target/release/red` to compare default `:set` parsing in Vim and Helix. Rejected options must leave line numbers, wrapping, indentation and the ability to edit unchanged. The driver checks the styled messages, saved bytes and undo. The [workspace tests](../workspace_test.py) also enable the extended K1 options explicitly.

Run `python3 tests/parity/ex_commands.py .cache/reference/target/release/red` for 87 buffer, range, join and split screens, including messages and cursor positions. [Twelve command replays](../ex-pty.json) also check saved bytes for new and existing files, multi-buffer writes, forced joins, CRLF and undo.

Run `python3 tests/parity/lua_surfaces.py .cache/reference/target/release/red` to compare Lua’s log and language-pack actions, direct shortcuts, compact layouts, both themes and returning to unsaved work. The log is a temporary UTF-8 file. The package list uses an invalid catalog URL and the local test manifest. Compare the styled screen, both cursor positions, active text, window layout and saved log copy.

Run `python3 tests/parity/language_packs.py .cache/reference/target/release/red` to compare installing, disabling, enabling and removing a local language pack with the catalog unavailable. [Package tests](../package_test.py) simulate transfers and verify that a changed release or grammar cannot reuse a previous selection.

With Cargo installed, run `python3 tests/parity/crates.py .cache/reference/target/release/red`. The comparison uses disposable local crates, an empty Cargo home and offline resolution. It checks exact reports, generated WebAssembly Interface Types (WIT) declarations, rejection of invalid selections and that inspection leaves no build or lockfile in the crate.

## Compare command-line startup

```fish
python3 tools/cli_help.py .cache/reference/target/release/red --k1 bin/red-k1
python3 tests/parity/launch.py .cache/reference/target/release/red
```

The first command compares 182 help invocations across 64 topics. The second compares 89 launches, including exit status, both streams, ejected assets and process-editor output. Each launch uses a disposable home and workspace. It parses effective TOML as data, and accounts for the different executable names, versions, paths and shell function names. It does not contact providers or run an updater.

## Check settings and recovery

```fish
python3 tools/actions.py .cache/reference --check
python3 tests/parity/settings.py .cache/reference/target/release/red
python3 tests/parity/settings.py .cache/reference/target/release/red --group catalog
python3 tests/parity/settings.py .cache/reference/target/release/red --group themes
```

- The parser accepts 237 unit actions and one alias from the 397 public actions in the pinned enum. The other 47 enum variants are internal. This checks spelling and deserialization. Dispatch needs separate coverage.
- The main comparison exercises 258 launches with strict overrides, user-file recovery, disabled plugins, missing tools, invalid themes and language definitions. It checks both output streams and exit status.
- The catalog compares all 155 shipped settings from a user file and from `-c`, with both `--check-config` and `--print-config`. The theme comparison reads the resolved JSON of all 134 bundled themes.
- Red serializes hash-map keys in a different order between invocations. Compare the actual TOML and JSON values and the stable precedence comments. A theme error still leaves the effective TOML on stdout.

## Compare Agent prompts and conversations

Run these tests with tmux installed. The commands start the regular terminal editors with separate homes, private sockets and a disposable project. A local executable stands in for Codex. Consent applies only to that temporary directory.

```fish
python3 tests/parity/agent_prompt.py .cache/editor-update/target/release/red
python3 tests/parity/conversation.py .cache/editor-update/target/release/red
python3 tests/parity/agent_policy.py .cache/editor-update/target/release/red
python3 tests/parity/agent_native.py .cache/editor-update/target/release/red
python3 tests/parity/agent_activity.py .cache/editor-update/target/release/red
python3 tests/parity/agent_tool_activity.py .cache/editor-update/target/release/red
python3 tests/parity/agent_follow.py .cache/editor-update/target/release/red
python3 tests/parity/agent_changes.py .cache/editor-update/target/release/red
python3 tests/parity/agent_history.py .cache/editor-update/target/release/red
python3 tests/parity/agent_models.py .cache/editor-update/target/release/red
python3 tests/parity/agent_lifecycle.py .cache/editor-update/target/release/red
python3 tests/parity/agent_sessions.py .cache/editor-update/target/release/red
python3 tools/agent_tools.py .cache/editor-update --check
python3 tests/parity/agent_tools.py .cache/editor-update/target/release/red
python3 tests/parity/annotations.py .cache/editor-update/target/release/red
python3 tests/parity/agent_writes.py .cache/editor-update/target/release/red
python3 tests/parity/agent_language.py .cache/editor-update/target/release/red
env PYTHONPATH=tests python3 -m unittest agent_prompt_test conversation_test agent_activity_test agent_tool_activity_test agent_follow_test agent_native_test agent_tools_test agent_writes_test agent_plugins_test agent_language_test
```

[Draft comparisons](agent_prompt.py) check modal editing, soft wraps, Unicode, help and the cursor. [Conversation comparisons](conversation.py) check the visible grid, caret and both `turn/start` payloads, including the context received by the fixture. They normalize the project path and spinner time. The decline case checks that no turn started. [Model selection](agent_models.py) uses a two-page catalog with hidden and duplicate entries. It compares the settings requests before and during a conversation and verifies that changing models never interrupts the running response. [Additional process tests](../conversation_test.py) exercise stale events, queued input, retry, cancellation, plugin ownership and files excluded after submission. These checks cover neither a live account nor the full tool protocol.

[Startup comparisons](agent_policy.py) compare the executable arguments, a test environment variable, the entire `thread/start` request and the final screen. They cover both execution modes, exact MCP server grants, current and legacy hook requirements, and a required extension with no grant. No real provider or server runs. The blocked case must start neither a thread nor a turn.

[Native approvals](agent_native.py) compare request IDs, decisions, full text grids, cursors and the colors of the approval dialog, including after scrolling and changing the selection. Only spinner frames and elapsed time are normalized. The fixture impersonates the provider without executing the command or applying the patch. [Process tests](../agent_native_test.py) also cover pasted keys, queued decisions and trust revoked before acceptance. [Lifetime tests](../agent-native.k1) release packet scratch before checking the question and command output.

[Activity comparisons](agent_activity.py) expand and collapse a turn by keyboard, click and command. They check the visible grid and cursor, compare prompt colors and highlighting in both themes, and follow command output into the inspector across selection and layout changes. The style check covers the conversation pane and skips its running time. [K1 lifetime tests](../agent-activity.k1) replace models, remove action targets and release the inspector without losing the draft.

[Tool activity](agent_tool_activity.py) compares the 20 advertised tools in both modes at two terminal sizes. It inspects compact paths and full titles, successful reads, refusals, failures, durations, rename outcomes, undo boundaries and saved or unsaved labels. The fixture emits notifications without making editor calls. It checks the files stayed unchanged and excludes successful read contents from the transcript.

[Follow trials](agent_follow.py) write disposable files, jump between changed ranges and inspect the preview while the original document remains active. They compare the grid, cursor, nonblank preview colors, saved bytes, tool replies and the submitted prompts, including the file and cursor in the context. The trials use reduced motion. [Lifetime tests](../agent-follow.k1) advance the animation clock directly, replace the latest file, reject stale targets and check the original viewport and jump list.

[Change navigation](agent_changes.py) opens the review picker by click and by command. It filters a path and a line number, opens different edits, and checks the viewport, cursor and editor after undo and redo. The disk and tool checks use the Follow fixture.

[History trials](agent_history.py) compare visible cells and the caret through filtering, detail navigation, layout changes, conflict detection, and undo. After a resize, tmux can include cells beyond the current width. The test uses the reported width on each side and checks the expanded grid again. Two checkpoints separately validate the corrected preview after an empty filter. [Process tests](../plugin_test.py) check that filter text cannot trigger Revert and that the highlighted edit, its preview, the buffer after reverting and the result of undo agree.

[Workspace shortcuts](../workspace-rows.k1) verify that an action chosen in an old menu cannot act on a replaced model. The history trials also open **?** and **F1**, search by action, run Revert, resize the file pane, change wrapping, and exercise pointer selection and dragging.

[Pane lifecycle tests](agent_lifecycle.py) compare Clear, Close, New, queued messages and mouse edits. [Session browser tests](agent_sessions.py) compare query and preview requests, scope changes, keyboard and mouse selection, resizing and text carried over to a fresh thread. [K1 lifetime tests](../agent-sessions.k1) cover scratch resets, separate draft ownership and omission of tool calls from history transfers.

Run `python3 tests/parity/agent_tools.py .cache/editor-update/target/release/red plugin_commands --timings` for the 17-call plugin workflow. The local provider clocks the interval from receiving `turn/start` until sending `turn/completed`. The timer excludes startup and rendering. Each run still checks the reply data and the final screen.

[Editor tool comparisons](agent_tools.py) verify the advertised schemas, reply envelopes, source bytes, selection ranges, window identities and final screens. They check each generated annotation link and reference before substituting comparable names for fresh UUIDs. [Comment workflows](annotations.py) replay keys through the same terminal and fixture, compare the screen and cursor after each step and verify that the file on disk stayed unchanged. The filtered workspace case distinguishes recursive discovery from explicitly named reads. A child whitelist can allow a direct read even when the search walk prunes its directory. The [lifetime checks](../annotations.k1) exercise repeated dismissal, overlap order, private context, undo and redo.

[Write comparisons](agent_writes.py) use the local fixture to change temporary files. The `wrong-page`, `same-page` and `checked` cases exercise the `old_text` precondition, single-transaction undo, zero-based UTF-16 positions in a one-based page, non-LF display breaks and a quoted 400-scalar mismatch report. They compare saved bytes and permissions, rejection reasons, edit receipts, the approval dialog and the buffers after undo and redo. The comparison normalizes the temporary root, spinner and elapsed time. It waits for the file watcher in the external-change case. [Process tests](../agent_writes_test.py) also change the file immediately before accepting, to exercise the save-time check. [K1 tests](../agent-writes.k1) inspect the transaction’s origin, hidden buffers, scalar boundaries and the lifetime of answers.

[Lua tool fixtures](../agent_plugins_test.py) check API lookups, examples and an isolated package with real tests. The comparison preserves source names, revisions, line numbers and Lua traceback frames. It accounts for each worker’s temporary directory and the executable name in bundled guides (`red` or `red-k1`). The unsaved overlay check compares disk bytes before and after the request. The granted-command case changes the plugin on disk after loading and verifies that the existing commands retain their original behavior. It tests argument checks, denied effects, symbol ancestry and exact generation IDs.

[Language-server checks](agent_language.py) start separate Agent and language-server fixtures. They require an observed `didOpen`, check pull counts, compare full replies and final grids, and bound each receipt timestamp by the time of the trial. Cases include paging a changed generation, private related locations, hidden buffers, combined push and pull, edits, undo, redo and a server that never publishes. The offline case verifies that a status request does not start a server. Rename trials compare the ordered document notifications, preview diffs, affected files and unsaved results. Generated plan IDs must be distinct version 4 UUIDs and the fixture must send back the correct one. The test tracks each ID within its trial and normalizes the elapsed-time label. The [process checks](../agent_language_test.py) undo both files independently. [Sanitizer coverage](../agent-language.k1) encodes the reply after releasing the preview.

Use the [schema extractor](../../tools/agent_tools.py) with `--check` to verify the bundled catalog and the provider instructions for both conversation modes and Git drafts against the pinned checkout. It runs a local fixture with a disposable home. Only tools with a registered K1 handler appear in a conversation.

## Exercise the offline Copilot server

Run `python3 tests/parity/copilot.py .cache/reference/target/release/red`. The [local fixture](../copilot_fixture.py) is the only provider in both sessions. The script compares saved settings, cancelled sign-in, device authorization and sign-out. It checks the actual source bytes, UTF-16 position, telemetry settings, displayed completion and acceptance message. The [local tests](../copilot_test.py) exercise malformed suggestions, blocked files, remapped keys and late responses. Live service behavior requires a separate authorized check.

## Compare a fresh installation

Run `python3 tests/parity/welcome.py .cache/reference/target/release/red` to open both session owners with fresh homes. The same v5 client exercises each owner, checks that the starter file is byte-identical, protects an existing config and compares all nine snapshots of quick-tour progress. It also checks that the source file remains unchanged.

Add `--guided` to compare 22 checkpoints in the seven-lesson track. On Red `705bf1bd`, `u` restores the practice text at lesson 1, phase 3. Esc closes the theme browser at lesson 7, phase 1. The script checks the saved state at both points, then issues `:tutorial next` in both editors and checks the resulting state. The [first-run tests](../first_run_test.py) also exercise a direct `Undo` binding and K1’s opt-in `tutorial_auto_advance` setting.

Run `python3 tests/parity/learn.py .cache/reference/target/release/red` to compare the four Essentials lessons. All 31 checkpoints include the set of completed lesson IDs and the bytes of any disposable practice note. Both editors must remove the temporary workspace when leaving the last lesson. [Local tests](../learn_test.py) also cover external changes, symlinks, restart, resize and restoration of unsaved split windows.

## Check command-line editing

`python3 tests/parity/prompts.py .cache/reference/target/release/red` compares 101 live drafts and the saved command and search history through the v5 client. It includes caret movement, prefix recall, forward and reverse Tab, file paths, nested `bufdo` commands and multiline paste. [Prompt tests](../prompt_test.py) also exercise Unicode suffixes, a fresh process and quoted Helix split arguments.

Run `python3 tests/parity/release_notes.py .cache/reference/target/release/red` to compare panel sizing, tabs, scrolling, F1, keyboard and mouse navigation. Each editor uses its own version and release text. The test checks each panel height against the amount of content it has to show. [The local fixtures](../release_notes_test.py) intercept both network and browser commands and check timeout, cancellation and published metadata.

Run `python3 tests/parity/positions.py .cache/reference/target/release/red` to compare status positions, physical cursor cells and mouse targets across variable tabs, wide glyphs, combining marks and emoji. It covers wrapped indentation, counted horizontal motions and the Normal-mode `z` commands.

Run `python3 tests/parity/clang_completion.py .cache/reference/target/release/red` with an installed clangd to compare C field completion and calls with two arguments. The trial checks the active parameter, diagnostics, undo, redo and exact bytes written to a second file. Add `--sync` to exercise clangd in single-threaded mode.

Run `python3 tests/parity/diagnostics.py .cache/reference/target/release/red` to compare the signs, inline text, colors, italic styling, truncation and status counts for controlled server messages. The [live clangd workflow](../../docs/testing.md#check-live-language-servers) exercises diagnostic updates while completing a C field.

## Compare Insert-mode completion

```fish
python3 tests/parity/completion.py .cache/reference/target/release/red
python3 tests/parity/completion_server.py .cache/reference/target/release/red
```

The [word cases](completion.py) compare each terminal grid, menu colors, bold matches, selection, caret, undo and redo. The [local server](completion_server.py) waits for an explicit release before it answers. The test compares the visible choices before and after the reply, UTF-16 request positions, trigger characters, saved bytes and undo. Cases cover typing during a request, retaining a manually selected word and dismissing a pending update.

## Compare themes and appearance

```fish
python3 tests/parity/lua_theme.py .cache/reference/target/release/red
python3 tests/parity/lua_theme.py .cache/reference/target/release/red --themes
python3 tests/parity/theme_picker.py .cache/editor-update/target/release/red
python3 tests/parity/theme_picker.py .cache/editor-update/target/release/red --themes
python3 tests/parity/settings.py .cache/reference/target/release/red --group themes
```

[The Lua comparison](lua_theme.py) checks style fallbacks, inherited scopes, transparency, previews, persistent changes and the order of user, runtime and embedded assets. [The picker comparison](theme_picker.py) checks the grid and saved preferences after each input, including keyboard help, resizing, mouse actions, invalid themes and restored preferences. The `--themes` sweeps run separately with each bundled theme active. Compare the [printed settings](settings.py) too, since printed layers and runtime lookup have different precedence requirements.

## Compare plugin navigation and language actions

Run `python3 tests/parity/plugin_status.py .cache/reference/target/release/red` to check `:plugin-status`, including file and command-line settings, filters, history, selected messages, icons and resizing in both editing models. An active bundled command is registered with the editor and can start its worker when invoked. The disabled rows are the paths removed by the last configuration layer. Earlier removals still prevent activation.

Run `python3 tests/parity/file_events.py .cache/reference/target/release/red` for edit, external change, reload, save, split, focus and resize callbacks. Compare both the named action and its enclosing command, including the window list, directory headers and viewport size. The driver captures both the screen before requesting the events and the screen after reading them. It compares the ordered payloads, exact saves, and the cursor after an external rewrite, undo and redo. The [busy-worker test](../plugin-changes.k1) holds the worker busy across 512 edits and checks the position at each revision after scratch resets.

Run `python3 tests/parity/plugin_watches.py .cache/reference/target/release/red` for shared picker, confirmation, input and watch IDs. The two editors use private directories and matching modification times for recursive listings. Closing and reusing an ID must never revive the old handler. A separate check confirms offline subscription rejection.

Run `python3 tests/parity/plugin_streams.py .cache/reference/target/release/red` to compare explicitly granted local helpers. The plugin validates each process ID against its own stream before replacing that random UUID in the recorded event. The driver checks line and raw output, nonzero and cancelled exits, two stop requests, and a 300-line burst. The offline fixture uses a mock process.

Run `python3 tests/parity/plugin_config.py .cache/reference/target/release/red` to compare named reads, full settings and `red.configure` callbacks with synthetic permissions. The driver checks each executable and log path before comparing the remaining fields and styled grids. It checks the launch file count after opening files, tests both ways to resume a workspace and exercises the offline fixture. The bundled symbol picker runs its config callback at startup, including when the plugin settings omit its entry.

Run `python3 tests/parity/plugin_requests.py .cache/reference/target/release/red` for public request IDs across plugins. The driver compares immediate calls, callback handles, cancellation, activation hooks, delayed directory reads and reloads. A local language server holds a reference request until the test replaces the plugin, submits a broken replacement or keeps the original worker. The test checks the next request and the stored results after both server replies.

Run `python3 tests/parity/plugin_exit.py .cache/reference/target/release/red` to compare final Lua storage in isolated terminal editors and stopped sessions. The driver checks each snapshot timestamp against that run’s wall clock and compares the remaining fields. The `attached-wq` case uses each editor’s own client and owner. It checks the saved bytes, clean buffer state and shutdown hook, and requires K1 to return success after confirmed shutdown. [Rust #551](https://github.com/codersauce/red/issues/551) tracks the client’s broken pipe. The [session test](../session_test.py) also closes a connection after a save notice without a final acknowledgment. That must fail. [The protocol test](../plugin-exit.k1) records shutdown calls and checks the stored result after a failing hook.

Run `python3 tests/parity/plugin_reload.py .cache/reference/target/release/red` to change configured Lua scripts and their imports in two private workspaces. Check activation, export, import, teardown, command state, timers, file creation and picker callbacks after success and rejection. The [lifetime tests](../plugin-reload.k1) check saves and cursor changes that arrive during activation.

Run `python3 tests/parity/plugin_manifests.py .cache/reference/target/release/red` for TOML ownership, adjacent JSON, rejected reloads, recovery and activation on the first command or event. Compare the palette and Tab completion before and after activation. [Metadata ownership](../plugin-metadata.k1) also covers replacing the declaration list and retaining strings across a scratch reset.

Run `python3 tests/parity/plugin_dependencies.py .cache/reference/target/release/red` to check a three-plugin chain in reverse registration order. The status panel and command results show which generations survived a failed edit, which dependents restarted, and whether an unrelated plugin still works. The driver also checks the exact scripts and package files after every step.

[Dependency version checks](../plugin-versions.k1) accept the output of the [offline SemVer probe](../../tools/semver-probe.rs). Use the `semver` 1.0.28 library from the locked Rust Red build with the same Rust toolchain. Check the corresponding `.d` file for the version when multiple builds are present.

```fish
set deps .cache/reference/target/release/deps
set matched (grep -l '/semver-1.0.28/src/lib.rs' $deps/semver-*.d | head -n 1)
set ref $deps/lib(path change-extension rlib (path basename $matched))
rustc --edition 2021 -L dependency=$deps --extern semver=$ref tools/semver-probe.rs -o .cache/semver-probe
.cache/semver-probe > .cache/semver.tsv
env RED_K1_SEMVER_CASES=$PWD/.cache/semver.tsv ./tools/k1 test . --sanitize -- test-plugin-versions
```

Run `python3 tests/parity/plugin_failures.py .cache/reference/target/release/red` to follow diagnostics from the status picker to the source. The wide preview exposes the host's Lua stack frames. The comparison reports these differences separately and checks the source frames and surrounding styled cells. Add `--strict` to fail on any difference, including host frames.

Run `python3 tests/parity/plugin_commands.py .cache/reference/target/release/red` to check default command names, Lua overrides, warnings, redraw and Escape. The K1 guide at `:help` and `:h` requires `k1_help_commands = true`. The K1-only plugin loader and summary commands are enabled in their own tests with `k1_plugin_commands = true`. The lowercase `:plugins` catalog and `:plugin-status` remain available by default.

```fish
python3 tests/parity/lua_navigation.py .cache/editor-update/target/release/red
python3 tests/parity/lua_state.py .cache/reference/target/release/red
python3 tests/parity/lua_panels.py .cache/reference/target/release/red
python3 tests/parity/lua_buffers.py .cache/reference/target/release/red
python3 tests/parity/lua_picker.py .cache/editor-update/target/release/red
python3 tests/parity/lua_language.py .cache/reference/target/release/red
./tools/k1 test . --sanitize -- language-tool-tests
```

[Navigation](lua_navigation.py) loads a local Lua plugin in each session. It checks file and buffer selection, aliases, jumps, missing targets, the command-line names, picker history and the reported buffer records. [Language actions](lua_language.py) run a local server and compare method names, parameters, timing relative to input, and terminal cells. They cover push and pull reports, unchanged reports, cancelled requests, explicit refreshes, repeated requests, server-initiated refresh, saving and undo. [The runtime checks](../diagnostic-refresh.k1) hold requests across edits, a change of server and document closure.

[Session snapshots](lua_state.py) compare the live Lua response and the styled terminal grid. Each run checks the capture time against its own clock. The two editors use the same absolute paths. The cases include multiple views of a document, an unnamed draft between two files, a hidden viewport and a visible tree. Restore cases compare both the report and the subsequent `editor:state_restored` window identities. Edits made before and after capture must survive restoration, save and undo. They also cover earlier formats, missing or linked files, repeated restores, pane-only sessions and drafts without a path.

[The ownership tests](../plugin-state.k1) check that snapshots omit file contents and undo history, keep registry allocations bounded and reject invalid layouts before changing a window. [Process tests](../plugin_test.py) cover later input in the same document and an external link. As with other plugin locations, K1 limits unopened files to the workspace. A snapshot does not grant new file access.

[Panel snapshots](lua_panels.py) compare live visibility, stacking order, both sizes, selected IDs and transcript positions. The tests close, replace and repopulate panels, then inspect the pending restore event and terminal cells. The [package example](../panel.lua) also checks focus on a Markdown heading. [Lifetime tests](../plugin-panels.k1) reset scratch between receiving the snapshot and publishing the missing row. Unsent composer text stays with the worker that owns it.

Run `python3 tests/parity/lua_transcript.py .cache/reference/target/release/red` to compare streamed blocks, replacing and disabling buttons, pointer and key actions, hiding and restoring a panel, and copying answers into a local buffer. The 85 workflows check full terminal cells, owner events, text submitted after prompt undo or redo and panel snapshots. Clipboard integration stays disabled.

All 32 owner snapshots compare the unsent text and grapheme cursor along with the rest of the report. The [restore test](../panel_draft_test.py) checks that reopening an empty panel restores its saved prompt and that a newer edit wins. [Draft lifetime tests](../panel-drafts.k1) cover ownership, stale instances, malformed data and repeated restores. [Panel lifetime checks](../plugin-panels.k1) exercise repeated replacement and a rejected action update.

[Lua menus](lua_picker.py) compare styled cells and the sequence of queries, changed selections, actions and final callbacks. The `full-filter` case checks every prefix in a 4,096-key burst. The `last-row` and `rows-replaced` cases check the ID delivered to Lua after opening 52,000 choices or replacing a live list. Run the [worker lifetime tests](../plugin-dialog.k1) and [JSON tests](../plugin-json.k1) with `./tools/k1 test . --sanitize -- test-plugin-dialog test-plugin-json`.

[Temporary buffers](lua_buffers.py) compare the local submit and cancel commands, exact draft bytes, active document, window identities and syntax. The return from a Vim scratch buffer checks the two cursor cells separately for the [stale goal-column issue](https://github.com/codersauce/red/issues/535). The file must change from `second` to `seond` on `x`, then return to `second` after undo. Check staged diff lines, Git commit comments and ordinary files with [syntax comparisons](syntax_views.py).

The same driver opens read-only splits with either source or target focus. It compares replies, the active text, both windows, cursor positions and styled grids before and after edits, refresh and close. The [lifetime tests](../plugin-previews.k1) check reuse by two workers, the last visible split and 48 replacement cycles without growth in retained metadata.

## Compare plugin coordinates

```fish
./tools/k1 test . --sanitize -- test-plugin-coordinates
python3 tests/parity/lua_coordinates.py .cache/reference/target/release/red
python3 tools/widths.py /path/to/unicode-width-0.2.1 --check
```

Run `python3 tests/parity/lua_reads.py .cache/reference/target/release/red` for `ctx.buffers.text` and `ctx.editor.selection`. The driver compares saved plugin results, live callback values, and styled screens. It repeats the line ranges through `plugin try`. The line-range checks include standalone CR, VT, FF, NEL and Unicode line and paragraph separators. Ten Visual Block screens check corrected highlights against explicit display columns, both before and after the Lua callback.

[The Lua checks](lua_coordinates.py) compare callback and direct replies, the live cursor and every terminal cell. Character indices count Unicode scalars. The two conversion calls give control characters zero width. The active cursor counts graphemes and its display column uses the editing model and configured tab stops. Text width combines ligatures and joined emoji. The checks include CRLF, trailing and missing lines, variable tab stops, narrow and wide characters, and zero-width marks.

[The exporter](../../tools/widths.py) uses Rust only when regenerating or checking the [Unicode tables](../../document/width-data.k1). Point it at the local Cargo source for the pinned version. It checks the table digest, enumerates each scalar across all reachable right-hand contexts, and merges identical transitions. The normal build reads K1 constants. The [width calculation](../../document/display-width.k1) walks the input without allocating a character array.

## Compare open buffers

```fish
./tools/k1 test . --sanitize -- test-buffer-picker
python3 tests/parity/buffer_picker.py .cache/editor-update/target/release/red
```

[The comparison](buffer_picker.py) checks Vim and Helix, recent visits and file order, alternate selection, unvisited files, live split cursors, dirty drafts, previews, shortcuts, plugin errors, startup with 502 files and the 500-result cap. It compares styled terminal cells, cursors, search history and exact saves around undo. The rapid-input cases deliver the shortcut and follow-up keys in one write. The [runtime checks](../buffer-picker.k1) also cover buffer identity when filtering Agent metadata and rejecting a late error from a retired picker.

## Exchange large sessions

```fish
python3 tests/parity/large_session.py .cache/reference/target/release/red --buffers 502
python3 tests/parity/large_session.py .cache/reference/target/release/red --buffers 1024
```

[The session comparison](large_session.py) starts with a different editor in each direction. It edits the last of many files in a vertical split, resumes the other editor from the generated snapshot and tries undo, redo and undo again. It checks every buffer index, path, dirty flag, text and original file, the active split and cursor, and the standalone terminal text. The [K1 process test](../session_test.py) also covers named workspaces and removing a middle file before an ordinary reopen.

## Compare Find Files

```fish
./tools/k1 test . --sanitize -- test-file-picker
python3 tests/parity/find_files.py .cache/editor-update/target/release/red
python3 tests/parity/file_picker_filters.py .cache/editor-update/target/release/red
python3 tests/parity/file_picker_race.py .cache/editor-update/target/release/red
python3 tests/parity/file_picker_large.py .cache/editor-update/target/release/red --files 50001
python3 tests/parity/file_picker_refresh.py .cache/editor-update/target/release/red
```

At 119×28, the footer leaves room for 16 results per page. From the first result, 31 and 32 page advances must open `piece496.txt` and `piece512.txt`. The taller last-result case reaches `piece559.txt`.

[Find Files](find_files.py) compares styled screens, cursor placement, filter settings and search history. The two sessions use the same project path with their configuration outside the search root. Cases include Vim and Helix split keys, line suffixes, aliases, paging, saved names, ignore rules, help and preview toggles. [Checkout filters](file_picker_filters.py) checks both pickers across directories and a linked worktree. It compares exact grids when the search has at most one result. For multi-file content searches, Rust's parallel walk can deliver several different orders. Check every matching path and detail, then verify that the first selected row, preview, saved file and undo agree within each run. Report row order differences separately.

[Fast Enter](file_picker_race.py) sends the final filter characters and Enter together. Either editor can still be waiting for the current results. The driver records any second Enter separately and requires the same final file, grid and history. [Large projects](file_picker_large.py) creates the requested number of temporary files plus an initial file and a target, then adds a new file for refresh. It checks the completed list, query, jump to line 3, cached reopening, refresh and new match. Its times measure one pass to terminal output and include polling. They exclude display latency.

[Refresh cancellation](file_picker_refresh.py) moves a prepared tree into the project in one operation. It filters the previous list while the new scan runs, sends Escape, reopens and jumps to a newly discovered file. It reports whether the second open was still refreshing or had already caught up. The in-flight check needs a tree large enough to overlap input and discovery. The [runtime tests](../file-picker.k1) also stage a late reply, a partial replacement and cancellation in a fixed order.

## Compare command discovery

Commands, code actions and Lua menus use the same [glyph table](../../screen/picker-glyphs.k1). Run `python3 tools/picker_icons.py .cache/editor-update --check` to compare all three icon styles with the Rust source. Run the same command without `--check` to regenerate the table after reviewing an upstream change. The `git-icons`, `git-icons-light` and `status-icons` cases in [lua_picker.py](lua_picker.py) check selected and unselected colors, labels and callbacks.

```fish
python3 tools/palette.py .cache/reference --check
./tools/k1 test . -- palette-tests
python3 tests/parity/discovery.py .cache/editor-update/target/release/red
python3 tests/parity/command_views.py .cache/editor-update/target/release/red
python3 tests/parity/command_views.py .cache/editor-update/target/release/red --themes
python3 tests/parity/search_views.py .cache/reference/target/release/red
```

The export uses a temporary archive of the pinned Red commit. It appends a test-only module in that copy to call the private registry and filter. Build the reference with its lockfile first so Cargo can run the test offline. The normal K1 build only reads the generated metadata. The expected scores and shortcut rows belong to the tests.

[Registry checks](../palette.k1) compare the ordered Vim palette with all bundled plugins, effective bindings, and 40 queries against all 145 rows. This covers 262 default shortcuts and 5,800 match or no-match decisions. The Helix-only command brings the built-in catalog to 110. [The session test](discovery.py) compares 17 visible search results, picker history and keyboard shortcut search. [Full grid comparisons](command_views.py) check styled cells and cursors for both input positions, filtered and empty lists, paging, splits, small terminals, search and keyboard help. Vim uses the configured bindings and Helix lists its native commands. The theme run checks the entire screen with the filtered command palette open and after Escape, including line numbers and the restored block cursor. Catalog coverage does not prove every action's behavior.

[Search comparisons](search_views.py) read the actual background color of each matching character in the terminal, including the block caret. They exercise both Red themes, wrapped lines, multiline matches, Markdown, both clear commands, repeated searches and the bundled `cool_search` plugin with and without activation. The rapid typing case disables ordinary completion so that the next line stays visible.

Run `python3 tests/parity/inspection.py .cache/reference/target/release/red` to compare macro parsing and rejection, the resulting undo record, unified diff and safe default. [The editor tests](../inspection_test.py) also exercise branch and register restoration, file replacement, deletion, recreation, overwrite, truncation and cancellation.

Run `python3 tests/parity/messages.py .cache/editor-update/target/release/red` for `:messages`, `:jobs`, dismissal, details, shortcuts and mouse input. The local plugin publishes repeatable issues. The driver checks each displayed timestamp against the run interval and masks its digits. It also normalizes the first spinner cell on a running job. Three copy and paste cases verify the bytes saved to fresh files with system clipboard access disabled.

Run `python3 tests/parity/jobs.py .cache/editor-update/target/release/red` to start two concurrent shell commands in each editor, cancel the second, search output from the first, apply a filter and undo it. The test also drops the v5 client during a second filter. It waits for output without a client, reattaches to the same owner, checks undo and redo, and leaves the saved file untouched. The [local shell tests](../jobs_test.py) cover split control sequences, truncation, CRLF preservation, warnings and dismissal. See [the transport trial](../../docs/testing.md#reconnect-after-losing-a-terminal) for the same disconnect during an inline request and a filter over loopback OpenSSH.

Run `python3 tests/parity/statusline.py .cache/reference/target/release/red` to compare each character, foreground, background and attribute across the complete status line. Hidden sections retain their configured color slot. The cases include custom layouts, narrow terminals, diagnostics, filetype aliases, Vim, Helix and theme changes between runs. Add case names to select individual comparisons. Run the same command with `--themes` for a diagnostic status line in every bundled theme.

Use `python3 tests/parity/settings_ui.py .cache/reference/target/release/red` to preview and reorder status-line fields in each editor. The check compares entire styled frames and exact TOML after every step, including cancellation, resizing and shortcut choices through F1 or a click. [The local settings tests](../settings_ui_test.py) exercise CRLF, comments, symlinks, file permissions, concurrent writers, malformed TOML, size changes, Git refresh and restarting the editor.

Run `python3 tests/parity/themes.py .cache/reference/target/release/red` to compare terminal appearance and theme selection. Both v5 sessions receive light and dark reports while typing. The check compares actual background colors, preview rollback, the two catalog sizes and exact configuration bytes after enabling automatic switching, changing one preference and returning to a fixed theme.
