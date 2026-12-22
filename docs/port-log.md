# Red K1 port log

**Red K1 0.1 is a preview.** The terminal and desktop apps share one K1 editor. The [current editor target](port-plan.md#december-22-update) is Rust Red `8d4f5bb0`. The [comparison inventory](#what-the-comparison-inventory-counts) and earlier results use [`705bf1bd`](https://github.com/codersauce/red/tree/705bf1bd203f49d99aeedd9468bad19a1ffa54bd). Each result covers the named scenarios and revision.

[Port plan](port-plan.md) · [Current limits](compatibility.md) · [Comparison inventory](#what-the-comparison-inventory-counts) · [Typing latency](#typing-in-a-10-mib-text-file) · [Build times](#checking-and-rebuilding-after-an-edit) · [How to run the comparisons](../tests/parity/README.md)

## Rust Red bugs

| Upstream issue | What happens in Rust Red at `705bf1bd` | Verified K1 behavior |
| --- | --- | --- |
| [#533](https://github.com/codersauce/red/issues/533) · Request | Vim leaves `"` unbound in Normal mode. Typing `"ap` appends a literal `p`. | K1 matches the default. Set [`vim_register_prefix = true`](#matching-rust-reds-default-keys) to use named registers. |
| [#535](https://github.com/codersauce/red/issues/535) | Following a type link from hover can put Vim’s cursor on the wrong character. | The cursor marks [the character that `x` deletes](#hover-help-and-the-vim-edit-position). |
| [#536](https://github.com/codersauce/red/issues/536) | After wheel scrolling in Helix, the cursor can show line 10 while edits land on line 7. | K1 [keeps the selection](#where-helix-edits-after-wheel-scrolling) and hides the cursor when the target scrolls offscreen. |
| [#546](https://github.com/codersauce/red/issues/546) | Typing `dd` just after Ctrl-T can delete a line before Document Symbols opens. | K1 [queues the filter for the picker](#keeping-document-symbols-input-out-of-the-file). Escape cancels the request. |
| [#547](https://github.com/codersauce/red/issues/547) | Filter keys can edit the file when the theme or buffer picker is disabled. | K1 [blocks typing and paste until Escape](#protecting-the-file-when-a-picker-is-unavailable). The picker stays disabled. |
| [#548](https://github.com/codersauce/red/issues/548) | Vim hides a NUL byte, so two edit targets can share a cursor cell. | K1 [shows a middle dot](#seeing-which-control-byte-an-edit-will-change) in Vim and Helix. |
| [#549](https://github.com/codersauce/red/issues/549) | Vim’s `$x` can target an invisible CR or CRLF line ending. | K1 [deletes the last visible character](#editing-the-last-visible-character) and preserves the line ending. |
| [#550](https://github.com/codersauce/red/issues/550) | A leading tab can make Visual Block delete text outside the highlight. | K1 [uses the same display columns](#matching-visual-block-highlights-to-edits) for highlighting and editing. |
| [#551](https://github.com/codersauce/red/issues/551) | An attached client can exit with status 1 after a successful `:wq`. | K1 [requires a confirmed close](#confirming-a-session-close-after-saving) before reporting success. |
| [#552](https://github.com/codersauce/red/issues/552) | A plugin can recover saved values after `remove --purge` and reinstall. | K1 [purges only the named plugin’s data](#purging-one-plugins-saved-data). |
| [#553](https://github.com/codersauce/red/issues/553) | Resizing with NeoTree above the editor can hide a file that still accepts edits. | K1 [shrinks the dock](#keeping-the-edit-target-visible-after-a-resize) to keep the edit target visible. |

<details>
<summary>Browse milestones by topic</summary>

| Area | Jump to a workflow |
| --- | --- |
| Vim and Helix | [Vim navigation](#vim-navigation-and-crlf-line-endings) · [Key hints](#key-hints-and-helix-selections) · [Mouse input](#scrolling-a-selection-beyond-a-window) · [Clipboard](#helix-clipboard-transfers-and-prompt-history) · [Scrolling](#vim-scrolling-in-split-windows) · [Reloads](#keeping-helix-selections-on-the-right-words-after-a-reload) |
| Files and search | [Find Files](#finding-files-by-name-or-path) · [Find in Files](#typing-into-find-in-files) · [Buffers](#switching-buffers-and-reopening-a-split) · [NeoTree](#opening-the-bundled-neotree-sidebar) · [Git changes](#inspecting-and-staging-local-git-changes) |
| Language servers | [Symbols](#keeping-document-symbols-input-out-of-the-file) · [References](#finding-references-while-the-language-server-is-busy) · [Diagnostics](#jumping-to-diagnostics-in-another-file) · [Completion](#typing-while-completion-results-arrive) · [Signature help](#signature-help-in-vim-and-helix) |
| Agent and inline assistance | [Workspace trust](#agent-conversations-and-workspace-trust) · [Approval input](#waiting-for-approval-choices-to-appear) · [Drafts](#saving-an-inline-draft-without-sending-it) · [File edits](#agent-edits-and-unsaved-work) · [History](#reverting-one-edit-from-history) |
| Plugins and sessions | [Messages and jobs](#searching-messages-and-reviewing-shell-jobs) · [Plugin activation](#starting-a-plugin-on-its-first-command-or-event) · [Lua reloads](#reloading-lua-plugins-and-opening-errors-at-their-source) · [Lua helpers](#lua-text-helpers-and-overlays) · [Panel restore](#restoring-lua-panels-after-their-rows-arrive) · [Large sessions](#reopening-large-sessions-and-preserving-the-last-split) · [Reconnect](#reconnecting-after-a-client-drops) |
| Appearance and platforms | [Themes](#theme-previews-and-saved-preferences) · [Status line](#status-line-colors-and-labels) · [Markdown](#markdown-in-split-windows) · [Desktop accessibility](#desktop-text-input-and-accessibility) · [Windows builds](#how-the-windows-build-works) |

</details>

## 22 December 2026

### Pasting over a Vim character or line selection

At `d2231c9`, Vim can paste characters, whole lines or a rectangular block over selected characters or lines. Use `P` to keep the original register contents. With `p`, the replaced text goes into the register. These results cover the initial paste. Repeating that paste with `.` remained a separate check.

The first comparison matched 1,141 of 1,504 key states. Differences affected 121 of 136 histories. The expanded [Visual paste suite](../tests/parity/vim_visual_put.py) matched all 1,864 states in 172 histories against Rust `705bf1bd`. The same reference matched 1,202 of 1,204 terminal screens. Two warning colors differed when replacing spaces with identical spaces. All 344 saves matched.

All 66 comparison groups against the isolated `8d4f5bb0` terminal passed, including 1,204 Visual paste screens and 344 saves. The separate [linewise paste check](../tests/parity/vim_put.py) matched 207 screens and 58 saves directly. Four byte-count notices and four saves were checked separately for `p` and `P` on CRLF lines in the middle and at an unterminated end of file.

Fifty focused editor sanitizer checks passed. The frozen Apple Silicon archive passed 566 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 115.014 seconds, with 442 passes and two skips. The desktop build and benchmarks passed.

### Repeating Visual edits and undoing Insert changes

At `6d1b377`, Vim’s `.` repeats the size of a Visual edit. For example, uppercasing two characters selected backward and pressing `.` on a new line uppercases two characters forward. Pressing `gv` still reselects the original range.

The [per-key comparison](../tests/parity/vim_repeat.py) covered 195 histories. It matched 1,612 of 1,638 states directly and checked 26 [Rust #535](https://github.com/codersauce/red/issues/535) cursor positions separately. Pasted-text repeat and Backspace behavior remained open at this revision.

The initial [live comparison](../tests/parity/vim_repeat_writes.py) passed 28 of 32 histories. The investigation found a previous save notice still visible after a count, a column reset after `:w` and two incorrect expectations involving erasure counts and Unicode.

Before the final refactor, the 32 histories matched 277 screens against each Rust reference, with one additional cursor check. Each history saved the first edit, the follow-up edit and both undo steps. All 128 saves matched each reference. Another 20 notice checks matched the isolated `8d4f5bb0` terminal. The focused run passed 67 sanitizer checks, including [48 replacement cycles](../tests/vim-repeat.k1) with different strings of equal length.

The frozen Apple Silicon archive at `6d1b377` passed 563 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 117.274 seconds, with 442 passes and two skips. The desktop build, benchmarks and signed AppKit hidden-window checks passed, including a visual check of the capture.

The same archive matched all 1,263 original key states. Repeat matched 1,612 states directly with 26 corrections checked separately. Number edits matched 1,105 with 13 separate checks, and movement matched 3,520 with three separate checks.

All 83 comparison groups against the isolated `8d4f5bb0` terminal passed on this archive, before later paste changes. Repeat matched 277 screens and all 128 saves, with one separate cursor check. The [editor views](../tests/parity/editor_views.py) matched 287 screens and three saves, with five [Rust #535](https://github.com/codersauce/red/issues/535) corrections and two startup variations checked separately. The run also covered number edits, paste, block operations, transformations and text objects.

All four Windows x64 binaries were checked byte for byte. The Wine 8 smoke test passed, including Lua file operations and a desktop capture showing the project tree and Unicode text.

The Debian x86-64 guest under QEMU at `6d1b377` passed 562 tests per runtime configuration and 22 keyboard cases. The process suite took 304.070 seconds, with 443 passes and one skip. The package and executable checksums matched (binary digest prefix `2701bcdb1236`). All 63 terminal replays passed before and after installation.

### Changing numbers in Vim

At `266830a`, Ctrl-A and Ctrl-X adjust decimal, binary and hexadecimal numbers. For example, incrementing `0X09` gives `0X0A`. In a Visual selection, `g` before the adjustment increases the step on successive matching rows. The [editing tests](../tests/vim-numbers.k1) cover padding, 64-bit boundaries, mapped keys, repeating with `.`, reselecting with `gv` and undo.

In the first 122 histories, matching key states rose from 383 of 734 to 688 and then all 734. The [expanded comparison](../tests/parity/vim_numbers.py) against Rust `705bf1bd` matched 1,105 of 1,118 states across 180 histories. For the other 13, a second Rust run used `2l` in place of `$` to target the visible digit on CRLF lines, following [Rust #549](https://github.com/codersauce/red/issues/549).

Across 23 [live histories](../tests/parity/vim_number_writes.py), all 127 screens matched the isolated `8d4f5bb0` terminal. On `705bf1bd`, 124 matched and three used a different foreground color for the oldest-change warning. Both references matched all 46 saves, including undo.

All 69 comparison groups against `8d4f5bb0` passed, including text objects, blocks and transformations. Five Rust number tests and 63 focused K1 sanitizer checks passed. The frozen Apple Silicon archive passed 557 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 115.244 seconds, with 442 passes and two skips. The desktop build and benchmarks passed.

The hidden AppKit test at `266830a` passed. The Debian x86-64 guest under QEMU (digest prefix `197cdb43844a`) passed 556 tests per runtime configuration and 22 keyboard cases. The process suite took 308.234 seconds, with 443 passes and one skip. Package verification and 63 replays before and after installation passed.

### Keeping the right turn selected after text wraps

At `1c3e294`, selecting turn 12 returns its own prompt where the editor previously returned turn 10. A space consumed by word wrapping still counts toward the saved position. The [offset test](../tests/agent-activity.k1) checks wrapped text and Markdown list markers. One saved position changed from 107 to the expected 110.

Before the final shared hover adjustment, the Mac development build matched 766 styled screens, 122 reports, 249 events and 52 owner drafts against the isolated Rust `8d4f5bb0` terminal. The run included 21 sanitizer checks and 17 offset probes.

The final focused checks covered six Markdown hover cases, 155 matching hover screens, three [Rust #535](https://github.com/codersauce/red/issues/535) cursor corrections, 44 requests, six saves and 54 process tests. A clean clone passed `make check`.

The frozen Apple Silicon archive at `1c3e294` passed 553 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 111.680 seconds, with 442 passes and two skips. The desktop build and benchmarks passed.

The Windows x64 console and desktop builds passed subsystem, system import and resource checks. The console and I/O test executables matched their copies in the guest. Wine 8 passed file and state checks, plugin workers, private console input and writes, Lua file operations, authenticated session startup and shutdown, desktop editing, undo and project tree capture. The capture was inspected visually.

The Debian x86-64 guest under QEMU at `1c3e294` passed 552 tests per runtime configuration and 22 keyboard cases. The process suite took 312.840 seconds, with 443 passes and one skip. Package verification passed, including the host checksum (prefix `59e1c925826d`) and 63 terminal replays before and after installation.

### Copying or reusing a transcript turn

At `d90c9a5`, press `m` in a transcript to open **Turn actions**. Copy the prompt or the answer’s source text, or load the prompt into the composer. If an unsent draft is present, Enter defaults to **Keep draft**. Pressing `y` replaces it in one undoable edit. Reusing a prompt does not submit it.

The Mac development build was compared with the isolated Rust `8d4f5bb0` terminal. The 26 new [transcript workflows](../tests/parity/lua_transcript.py) matched 244 styled screens and 103 events, including focus and visibility in compact panels. All 48 comparison groups passed. Including the new cases, 111 Lua transcript histories matched 676 screens, 249 events, 111 reports and 50 owner drafts.

Seven related suites matched 95 Lua panel records and 224 screens, 177 dialog screens and 42 replies, 63 activity screens including 50 style checks, 122 history screens, 88 Agent prompt screens, 53 lifecycle screens and 55 conversation screens.

The 70 process tests included [editing and explicitly submitting a reused prompt](../tests/conversation_test.py) with an offline Agent fixture. The 18 sanitizer checks included [32 cycles](../tests/turn-actions.k1) that guarded against replacing a newer draft.

The frozen Apple Silicon archive at `d90c9a5` passed 552 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 116.401 seconds, with 442 passes and two skips. The desktop build and benchmarks passed. A separate signed AppKit test in a hidden window covered input, menus, files, the project tree, two carets and drafts. The capture was inspected visually.

**Separate check against `705bf1bd`.** All 18 keyboard reports matched. Only 63 of 160 styled screens matched exactly. The older menus and shortcuts differed, and a double-click left the picker open. The 18 reports include two interrupted keyboard histories that ran again separately. These results belong to the historical inventory.

### Waiting for an RPC edit before the next Helix command

[Upstream PR #554](https://github.com/codersauce/red/pull/554) advanced Rust Red to `5da5f2e1` by changing one test file. The editor and dependency inputs stayed at `8d4f5bb0`. The [K1 comparison](../tests/parity/rpc_helix.py) at `87efa34` now waits for the RPC command reply after the edit appears.

Against both `705bf1bd` and the isolated `8d4f5bb0` terminal, seven replies and 15 screens matched. One more screen checked the actual edit targets separately. Rust left an extra cursor at the old column. Both editors saved `plugin-hZllZ` after changing the two selected vowels and `plugin-hello` after undo.

After Save As and a switch to another file, the editor rejected a delayed edit with no explicit target. The first test used the old filename. The corrected test looks up the document by ID and checks its new filename. All 16 groups passed against `8d4f5bb0`, including 238 document replies, 282 screens, two saves and 13 events, plus 208 edit replies, 242 screens, three saves and three events.

### Matching diagnostic icons and completion selection colors

An early Mac development run passed 34 of 38 groups and matched 868 of 877 ordinary language screens. The four failing groups involved hint colors, a code action list stuck on loading after filtering, Rename help capitalization and the contrast of selected completion details.

At `ef8dc28`, a frozen Apple Silicon build passed all 33 [language comparison groups](../tests/parity/helix_language.py) against the isolated Rust `8d4f5bb0` terminal. Across 162 histories, 921 screens matched directly, along with 161 requests and 68 saves. Six [Rust #535](https://github.com/codersauce/red/issues/535) cursor corrections were verified separately. Cases covered light mode, ASCII and Unicode icons, icons and colors disabled separately, and code actions with the prompt at the top.

An earlier development build passed 71 sanitizer checks and matched 442 Helix completion screens with 79 requests and 65 saves, plus 117 Vim completion screens.

The full Apple Silicon archive at `ef8dc28` passed 549 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 135.972 seconds, with 441 passes and two skips. The desktop build and benchmarks passed.

### Restoring inline annotations without repeating the edit

At `2e60977`, pressing `p` or `s` in inline history restores a change summary or comment. The [Mac development comparison](../tests/parity/inline_recovery.py) opened the same recorded K1 transaction in both editors, using the isolated Rust `8d4f5bb0` terminal. It checked file bytes, transaction IDs, undo, resolution and session exports. Restoring the annotation made no new calls to the offline provider.

All 58 restored screens matched, including 33 history dialogs. The driver compared each row through its last visible character and ignored foreground color on spaces without underlining. Other checks matched 96 annotation screens, 25 offline history screens and 157 inline prompt checkpoints.

The focused run passed 27 process tests and 16 sanitizer checks. The [lifetime tests](../tests/inline-history.k1) repeated show, dismiss and clear 32 times and checked that editor annotations stayed out of Agent tool state. These checks did not establish Space v change review or follow-up actions.

The Debian x86-64 guest under QEMU at `2e60977` (digest prefix `25f9851390b9`) passed 548 tests per runtime configuration and 22 keyboard cases. The process suite took 335.695 seconds, with 442 passes and one skip. The package checksum and 63 replays before and after installation passed.

### Pasting whole lines over a Vim block

At `6544434`, pasting a linewise register over a block preserves unselected cells when the block cuts through a tab or a wide character. It also keeps CRLF pairs together. The original comparison matched the first save in only one of 36 histories.

On the Mac development build against the isolated Rust `8d4f5bb0` terminal, the [36 linewise histories](../tests/parity/vim_block_lines.py) matched 312 screens and 68 saves, including every undo. Another 14 screens checked selection and padding separately. Four additional saves had explicit byte checks.

All 64 groups across the block and text object suites passed. The totals include the new cases. Across 251 histories, 1,920 screens and 498 saves matched directly. Another 120 screens and four saves had separate checks. The focused run passed 47 sanitizer checks, including counts and tab widths of two, four and eight.

Six cases also ran against the older Rust `705bf1bd` reference. They matched 43 screens and eight saves, with ten screens and four saves checked separately.

The frozen Apple Silicon archive at `6544434` passed 548 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 136.032 seconds, with 441 passes and two skips. The desktop build and benchmarks passed with a guest running.

A separate signed AppKit smoke test used a hidden window from the same archive. It checked native input, selection, command focus, menus, paste, two carets, directory navigation, a blocked Save As, saving during Insert mode, independent undo and Save All. The capture showed the expected text and project tree.

### Reading restored answers and following source links

At `d6f97b6`, inline history shows linked source locations, status, Markdown, code and both sides of a diff. The [recovery comparison](../tests/parity/inline_recovery.py) used the isolated Rust `8d4f5bb0` terminal on Mac. All 19 restored screens matched, including every styled cell in 16 visible dialogs. The tests checked the resolved flag in the export and confirmed that both editors could undo the same restored transaction without another provider call.

The run also matched 25 offline history screens, 157 prompt checks including styles and 42 styled Markdown screens. Eight focused sanitizer checks passed before the final test rename.

Five of the first six comparison groups passed. The annotation view matched 94 of 96 screens because it omitted `No matches` for an empty filter result. At `ceec7c2`, the shared message restored both screens. All four groups in the final rerun passed, covering 96 annotation screens, inline history, recovery and prompts.

### Reading inline history and diagnostic badges

At `51cc747`, inline history and messages share the layout for selected rows. A pending configuration warning no longer changes the color of the foreground notice. The Apple Silicon development build was compared with the isolated Rust `8d4f5bb0` terminal.

The [history comparison](../tests/parity/inline.py) improved from 12 matching screens out of 25 to all 25. All 19 [restored history](../tests/parity/inline_recovery.py) text screens matched. The [prompt comparison](../tests/parity/inline_prompt.py) improved from 54 of 157 checks to all 157, including 145 prompt screens.

The configuration comparison went from 118 matches to all 122 screens. Message history matched 392 screens. RPC notices matched 75 replies and 94 screens. At `b875916`, diagnostic badges blend with the background of each status line section. The [status line comparison](../tests/parity/statusline.py) improved from 126 of 134 bundled themes to all 134. Fifteen focused sanitizer checks passed.

The GTK desktop at `b875916` passed under Xvfb on Debian x86-64. Checks covered native keys, menus, drafts, directory input, clipboard, save, undo and redo. The 1080 × 655 capture showed the text and project tree. The archive checksum matched and the extracted desktop executable was byte-identical to the tested binary (digest prefix `b1905930fca3`).

The separate `b875916` terminal run under Debian x86-64 in QEMU (digest prefix `791c93ebe879`) passed 544 tests per runtime configuration and 22 keyboard cases. The process suite took 400.206 seconds, with 442 passes and one skip. The package checksum and all 63 terminal replays before and after installation passed.

### Confirming Git changes and creating worktrees

At `053d024`, K1 imported six Git plugin files from [Rust Red’s dialog update](https://github.com/codersauce/red/pull/540). All 199 runtime assets were checked. Discard and `:GitHunkReset` default to **Cancel**. A confirmed discard changes the working file outside the editor’s undo history.

The Apple Silicon development checks used the isolated Rust `8d4f5bb0` terminal and disposable repositories with no remotes. The first 16 cases matched 76 of 90 styled screens. A destructive action lacked its icon. All file and index checks matched. A test reading a file during Git’s replacement briefly found no file. It now waits for the refreshed view before checking final bytes.

The expanded [dialog comparison](../tests/parity/git_dialogs.py) matched 102 screens in 19 repositories. It verified the file, staged index and HEAD at each step, plus branch names, detached worktrees, file bytes and paths containing spaces. Both editors rejected the single added line in the fixture and left the file unchanged. Discarding the two-line selection, the whole hunk or the file succeeded.

**Related checks.** The dashboard matched 208 screens and working files with 205 index checks. One earlier gutter color difference after staging did not recur in three repeats or either later dashboard run. Its cause remains unknown. Hunk navigation matched 58 screens and indexes and two saves. Before the final icon color cleanup, range review matched 527 screens and indexes with 67 HEAD checks.

An earlier combined run passed 22 of 24 groups. The following results came from separate reruns after correcting the test drivers.

- The [commit comparison](../tests/parity/git_commit.py) now checks HEAD before confirmation and waits for **Amend commit** and **Cancel**. The rerun matched 119 screens and index checks and nine local commits, including amends.
- The [draft comparison](../tests/parity/git_generation.py) initially matched 104 of 105 screens. After waiting for the previous success notice to clear before a second draft, it matched 105 screens, 178 local provider records and three disposable commits.

The frozen Apple Silicon archive at `053d024` passed 545 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 119.160 seconds, with 441 passes and two skips. The desktop build and benchmarks passed. Both Windows x64 builds passed static checks and the Wine 8 smoke test. The captured desktop showed the expected text and project tree.

### Picker icons and early plugin replies

At `28a99e1`, one [generated table](../screen/picker-glyphs.k1) covers 85 Rust icon kinds in three styles. Tests matched 41 Lua screens, 32 callbacks and 23 command screens, including Git and status icons in light and dark themes. All 32 focused sanitizer checks passed.

With AI disabled, the Rust fixture saved its plugin result before the first client attached in two of 14 runs and again on follow-up. At `295c9fc`, the test driver accepts an early result only after verifying the expected error and zero provider messages. Sixteen repeats and the enabled startup and command cases passed.

### Reopening NeoTree help and filtering symbols

At `cc1401a`, K1 imported NeoTree, Fidget and LSP Symbols from Rust Red `8d4f5bb0`. The [upstream NeoTree fix](https://github.com/codersauce/red/pull/539) keeps the plugin running when the user presses `?`. The [help test](../tests/parity/neotree.py) selects an entry, cancels a second search, moves in the tree and opens help a third time.

Three of five early histories failed. Icon differences remained in three of seven groups, followed by one filter difference for `/`. The shared matcher now searches the full label as a fallback. Loading and empty results no longer reserve a blank preview.

The final Mac development run against the isolated `8d4f5bb0` terminal passed all 50 groups. These included 815 styled NeoTree screens with 118 unchanged Git indexes, 126 Lua navigation screens, 171 reference screens with 75 protocol messages, and 235 symbol screens with two saves and 147 messages. The run also passed 12 symbol input workflows, 17 discovery checks, 85 process tests and 35 focused sanitizer checks.

An offline catalog check caught two outdated ellipses. After comparing the rendered rows against Rust, `850209f` updated only the [Fidget and NeoTree expectations](../tests/parity/plugins.json). Both executables passed 13 offline scenarios and 39 plugin tests.

### Paging through Find Files with the updated footer

At `6cd00b4`, a failed buffer lookup uses neutral text and still stops the command sequence. At `2cc6787`, Find Files follows the updated progress labels and footer. At 119 × 28, each page moves 16 results. The [comparison](../tests/parity/find_files.py) now checks the exact file after 31 pages (`piece496.txt`) and 32 pages (`piece512.txt`). The tall layout reached `piece559.txt`.

The Mac development comparison against the isolated `8d4f5bb0` terminal matched 412 screens and 66 preference states, including a rerun of 127 screens and eight states. An additional check matched 20 filter screens across 14 launches. All 12 rapid Enter trials reached the same final state. Rust needed a second Enter in 11 trials and K1 needed none.

The [large directory test](../tests/parity/file_picker_large.py) matched six settled screens with 50,001 entries plus two files. One run with other work active measured these times to settled terminal output.

| Build | Scan | Query | Reopen | Refresh |
| --- | ---: | ---: | ---: | ---: |
| Rust `8d4f5bb0` | 141.1 ms | 109.7 ms | 111 ms | 208.7 ms |
| K1 development | 495.8 ms | 8.7 ms | 23 ms | 310.8 ms |

The [refresh test](../tests/parity/file_picker_refresh.py) with 100,001 files matched four settled screens and the query during refresh. Rust had finished when the picker reopened. K1 was still refreshing. Both reached the final row.

### Clicking picker results while the list changes

At `0128141`, a second press accepts a result only if the same item is still selected. A refreshed list can put another item in the same row. Scrolling over the preview moves the preview within its visible bounds. The 26 focused sanitizer checks included [96 rounds of replacing an item between presses](../tests/picker-pointer.k1).

The first comparison matched four of 11 pointer histories. An intermediate fix matched 79 screens and 38 callbacks across 19 cases. The broader Mac development run against the isolated Rust `8d4f5bb0` terminal passed 41 of 42 groups. The [74 Lua histories](../tests/parity/lua_picker.py) matched 265 styled screens and 4,474 callbacks. RPC pickers matched 66 replies, 198 styled screens and 43 events. Other comparisons matched 144 command screens, 54 Buffers screens and 43 Find Files screens.

The theme group showed one mouse difference before a process ID mismatch interrupted attachment to Rust. All 26 isolated checks passed. At `a4b06c7`, only the [test driver](../tests/parity/welcome.py) changed. It waits for the fixture’s exact process ID before attaching. The 11 [theme groups](../tests/parity/theme_picker.py) then matched 300 screens and settings states, plus 18 writes.

The frozen Apple Silicon archive at `0128141` passed 544 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 136.792 seconds, with 440 passes and two skips. The desktop build, benchmarks and static checks of both Windows x64 executables passed.

### Navigating message history

At `036f556`, `g` and Home select the first message, while `G` and End select the last. The development build also updated selection and severity colors. The [message comparison](../tests/parity/messages.py) matched 392 screens and three saves. The [RPC comparison](../tests/parity/rpc_messages.py) matched another 94 screens and 75 replies. All 73 focused sanitizer checks passed.

### Reading a Lua worker’s final reply

The Apple Silicon archive at `0373f39` stopped at 540 of 541 ordinary tests. A worker could exit before the editor read its final reply, leaving a completed request marked pending. The [regression test](../tests/plugin-exit.k1) reproduced that order. At `9f0da78`, K1 reads complete replies left in the pipe and rejects an unfinished frame.

Twelve sanitizer checks passed, followed by 30 repeat runs of all 12 and 36 process tests. All 27 shutdown records matched the isolated Rust terminal at `8d4f5bb0`. The [attached client exit status](#confirming-a-session-close-after-saving) was checked separately.

The frozen Mac archive at `9f0da78` passed 542 ordinary tests, 542 optimized tests, 22 keyboard cases and 63 terminal replays. The process suite had 437 passes, two skips and three failures. Two test files still expected the old query marker and empty theme message.

At `fa59ef9`, only the [palette tests](../tests/palette_test.py) and [theme tests](../tests/theme_test.py) changed. They now expect `/` before a query and `No matches · Ctrl+r shows all` for an empty theme result. After 12 focused checks passed, the same archived binary (digest prefix `c7b530d78978`) passed 440 process tests with two skips in 131.831 seconds. All 542 sanitizer checks, the desktop build and benchmarks passed.

**Debian retry at `9f0da78`.** The first run passed 541 ordinary and 541 optimized tests. The process suite recorded 438 passes, one skip and the same three obsolete assertions. The guest kept its original binary (digest prefix `c2dd63ace3e1`) and used only the two updated test files from `fa59ef9`. All three isolated checks passed. The full process suite took 342.711 seconds, with 441 passes and one skip. All 541 sanitizer checks, the package checksum, the installed self-check and 63 replays before and after installation passed.

### Wrapping dialogs and showing keyboard shortcuts

At `0373f39`, the Mac development build was compared with the [isolated Rust terminal at `8d4f5bb0`](#testing-the-updated-rust-editor). An earlier run passed 28 of 31 groups, with differences in confirmation wrapping, input scrolling and F1 labels. All 21 groups in the focused rerun passed.

The [plugin dialogs](../tests/parity/plugin_dialogs.py) matched 177 styled screens and 42 replies. [F1 help](../tests/parity/shortcut_help.py) matched 136 styled screens, including 20 new checks for paging, Home and End, empty lists and clicks on wrapped entries. Lua pickers matched 219 screens and 4,454 callbacks. All ten Agent launch cases passed. An earlier development build matched 88 draft and 55 conversation screens.

The first sanitizer run passed 79 of 80 checks. The compact picker test expected the caret on row 15. Both running editors placed it on row 14, with Enter and Escape shortcuts on row 15. All 80 checks passed after correcting the assertion.

### Checking the original text before an Agent edit

At `4ba8231`, the Agent’s [edit schema](../runtime/agent-tools.json) requires `old_text` for every replacement. K1 compares the expected text with the selected range before applying the batch. One mismatch rejects the whole batch. Older calls that omit `old_text` or send `null` still get only the revision check for that range.

CRLF and LF compare equal. A bare carriage return separates lines when grouping changes, while the provider’s line numbers advance only on LF. Mismatch reports quote up to 400 Unicode scalars. At `112fd65`, an offline comparison with Rust 1.99.1 and Unicode 17 checked quoted and plain output for all 1,112,064 Unicode scalars.

The Apple Silicon development build used the [terminal reference at `8d4f5bb0`](#testing-the-updated-rust-editor). Before the shared dialog changes at `d5b1d99`, 35 of 50 approval screens matched despite matching all 32 replies and seven files in that subset. The final [write comparison](../tests/parity/agent_writes.py) matched 69 screens, 135 replies and 18 file checks. Cases included the wrong page, a mismatch within a mixed batch, line endings, approval and undo. The final run also passed 54 process tests and 15 focused sanitizer checks. Eight Rust Agent tests, 20 tool schemas and three instructions were checked.

**Other interface checks before the final diagnostic wording change.** All 53 approval screens, including 35 styled dialogs, matched with 49 replies. The session browser matched 54 screens. Tool activity matched all 176 screens after a partial capture in the first run. The shared dialog changes passed 66 sanitizer checks.

At this point, keyboard help and command picker differences remained. Drafts matched 86 of 88 screens, conversation matched 51 of 55 and launch policy matched eight of ten. The [later dialog and shortcut checks](#wrapping-dialogs-and-showing-keyboard-shortcuts) repeated these workflows.

**Apple Silicon archive.** The frozen K1 build at `4ba8231` passed its self-check, 22 keyboard cases, 541 ordinary tests, 541 optimized tests and 63 terminal replays. The process suite had 438 passes, two skips and one error. A synthetic catalog lacked the Rust revision field.

At `f85857a`, only the [inventory tests](../tests/parity_scope_test.py) changed. They now provide the revision and check that repeated test names count separately when line numbers move. All three focused tests passed. The rerun used the original binary (SHA-256 prefix `604446f9a3f7` verified before and after) with just that test file replaced. Of 442 process tests, 440 passed and two were skipped in 119.313 seconds. All 541 sanitizer checks, the desktop build and benchmarks passed.

### Testing the updated Rust editor

Rust Red advanced [ten commits](https://github.com/codersauce/red/compare/705bf1bd203f49d99aeedd9468bad19a1ffa54bd...8d4f5bb0a05c16494cd1f8001247fc011853cbb8) to [`8d4f5bb0`](https://github.com/codersauce/red/tree/8d4f5bb0a05c16494cd1f8001247fc011853cbb8). The [catalog comparison](../tests/parity/README.md#compare-the-updated-editor) at `ca7cf70` found 34 added editor names and three removed after ignoring line-number shifts. The new catalog has 6,203 editor entries, up from 6,172. The 482 excluded entries stayed outside the count. No earlier evidence carried over.

The configured Cargo registry lacked the locked Wasmtime 48.0.12 dependency. No matching release or Actions build was available for this revision. The comparison used an isolated terminal build without the desktop app, WebAssembly or standalone companion tools. Two conditional compilation guards covered command forwarding and its host adapter. The editor and Agent code stayed unchanged. All 492 retained packages matched the upstream lockfile by name, version, source and checksum.

On December 22 at 19:54 UTC, a retry of `cargo build --release --locked -p red --bin red` on unmodified `8d4f5bb0` still stopped at Wasmtime 48.0.12. These checks establish results for the tested terminal workflows only. Full reference build verification and acceptance remain open.

### Writing to the clipboard from an RPC plugin

At `8bc3061`, a direct user command permits one clipboard write by its plugin before the command replies. A panel action permits one write within three seconds while that panel remains visible. A new key, paste, loss of focus or disconnect revokes the permission.

**RPC v1 limitation.** The protocol carries no parent action ID. Another callback in the same worker can consume that one write.

On the Apple Silicon development build, the [clipboard comparison](../tests/parity/rpc_clipboard.py) matched 15 replies and transfers against Rust `705bf1bd`. Seven blocked writes were checked separately, including six paired permission cases and one K1 reconnect case. An in-memory client checked the transferred text. A [private terminal test](../tests/rpc_clipboard_test.py) decoded OSC 52 output. Neither used the live system clipboard.

The first run passed 32 of 33 comparison groups. The file-open case produced identical final events and passed three isolated retries. After the driver waited for receipt of `file:opened`, all 33 groups passed. All 53 activation histories matched across 135 messages, including the ordered method list with `red/ClipboardWrite`. The run also matched 12 shutdown histories, 75 message replies and 94 screens. It passed 74 sanitizer checks and 78 process tests.

The frozen Apple Silicon archive at `8bc3061` passed 538 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 130.962 seconds, with 436 passes and two skips. The desktop build, hidden AppKit window test, benchmarks and static checks of both Windows x64 binaries passed.

The [Lua read comparison](../tests/parity/lua_reads.py) ran again on the same `8bc3061` binary. It matched 180 screens, 69 live replies and 12 offline fixtures. Ten additional screens checked corrected Visual Block highlights. At `04a0227`, two evidence records were updated to reference this run. The inventory totals stayed unchanged.

The `8bc3061` Windows x64 builds passed under Wine 8.0. Tests covered private console input, writing and exit, Lua file operations, session startup and shutdown, desktop input, undo and project tree capture. The capture was inspected visually.

### Keeping the edit target visible after a resize

At `cec870e`, shrinking the terminal to 35 × 11 with NeoTree above the file keeps the first `t` in `the editor` visible. Both editors placed the cursor at column 5, row 5. Rust showed a blank row there. In both editors, pressing `x` and saving wrote `he editor`. Undo and a second save restored `the editor`. The original scroll position returned when the window grew and the save notice cleared.

The [#553 comparison](../tests/parity/panels.py) passed 16 dock and preference checks. Seven resize screens matched directly. Five corrected screens combined the tree rows from a docked Rust session with the file rows from a second Rust session without the dock.

The strict [RPC panel comparison](../tests/parity/rpc_panels.py) found 19 differences in 39 screens from the five oversized layouts. Across all 74 histories, 362 replies and 80 events matched. Of 578 screens, 559 matched directly. The other 19 were verified against Rust layouts reserving ten columns or five rows for the editor.

An intermediate run passed 43 of 46 groups. The search test now waits for the result before navigating. K1 records a plugin’s explicit row selection immediately, so the plugin can read it back before the first draw. The final development run passed all 51 groups, including 95 Lua panel records and 224 screens, 803 NeoTree screens with 117 unchanged indexes, and 101 custom tree screens with 100 events. All 78 focused sanitizer checks passed.

The frozen Apple Silicon archive at `cec870e` passed 534 tests per runtime configuration and 63 terminal replays. The process suite took 124.471 seconds, with 433 passes and two skips. The desktop build and benchmarks passed.

**Debian refresh test.** The `cec870e` guest run stopped after 532 ordinary tests passed and one failed. The file picker still showed `old` when the test expected `new`. Letting the stand-in worker echo its request before supplying the final page reproduced the failure on a Mac.

At `7c252c2`, only the [file picker test](../tests/file-picker.k1) changed. It now reads and verifies the echoed request before supplying the final page. All eight sanitizer checks passed on Mac, followed by 24 more successful runs of the same eight checks.

The Debian rerun used the same `cec870e` terminal binary (SHA-256 prefix `e3452773bf6e` checked before and after), with only the updated file picker test from `7c252c2`. All eight picker tests passed nine times. The full run passed 533 tests per runtime configuration, both self-checks and 22 keyboard cases. The process suite took 363.817 seconds, with 434 passes and one skip. The package checksum, installed self-check and all 63 replays before and after installation passed.

### Purging one plugin’s saved data

At `33c6e1a`, the [#552 comparison](../tests/parity/rpc_storage.py) installed two plugins and checked files and stored values for both. Normal removal preserved both sets. After `remove --purge` and reinstall, K1 returned `null` for the removed plugin’s `count` and `foo/bar` keys. The other plugin kept its file and the values `72` and `second`.

Of 133 RPC replies, 131 matched directly. Two checks verified that Rust returned `31` and `first` where K1 returned `null`. Every other field matched. The `--strict` comparison reports both differences. The installed-package purge test also passed.

### Confirming a session close after saving

At `a80b7fc`, the [#551 comparison](../tests/parity/plugin_exit.py) repeated `:wq` ten times with each editor’s own attached client. Both saved the same 17 bytes, reported a clean buffer and completed the shutdown hook. Both session owners returned status 0. Rust’s client returned status 1 with `Broken pipe`. K1’s client returned 0 after the owner confirmed shutdown.

In a [separate test](../tests/session_test.py), the connection closed after the save notice without a final acknowledgement. K1 correctly returned status 1. All 27 shutdown histories and 40 session and formatter tests passed.

### Pasting into a Visual Block selection

All 20 initial cases changed extra rows. At `31c13fa`, pasting a character or block register replaces one range per selected row. The [comparison](../tests/parity/vim_block_cells.py) matched 216 screens and 40 saves. Six additional screens checked corrected highlights for [Rust #550](https://github.com/codersauce/red/issues/550). All 48 comparison groups and 58 focused sanitizer checks passed. [Pasting a linewise register](#pasting-whole-lines-over-a-vim-block) was checked later.

### Matching Visual Block highlights to edits

At `db16e30`, Vim uses the same rectangle for highlighting, copying and editing. For example, selecting a four-column tab and extending the block down one line highlights all four columns on the next line. The [cell tests](../tests/editor.k1) checked tab widths of two, four and six. The terminal tests also covered eight-column and variable tab stops, partial tabs, wide characters and combining accents.

In an early 98-workflow sample, 34 saved edits matched. Using display columns brought the count to 96. The last two cases involved `r雪` on a one-column selection. The two-column character cannot fit, so the editor fills the selected cell with a space.

The final [#550 comparison](../tests/parity/vim_block_cells.py) covered 89 histories. It matched 575 screens exactly and verified 100 corrected highlights against independently specified columns. All 178 saves matched, including undo. Lua reads matched 180 shared screens, 69 live replies and 12 offline fixtures. Ten more screens verified the corrected highlights before and after Lua callbacks.

The earlier block suite matched 452 screens and 102 saves. Transformations matched 676 screens and 196 saves. The focused run passed 76 sanitizer checks.

### Helix movement across mixed line endings

The frozen Apple Silicon run at `22f8403` stopped at 529 of 530 ordinary tests. In one Felix motion group, 123 of 137 cases passed. All 14 failures involved mixed line separators. Both Windows x64 builds passed static checks.

At `d90c201`, Helix uses line feeds (LF) to determine logical lines for movements, copies and edits, even when other separators add rows on screen. Five [live workflows](../tests/parity/helix_views.py) checked selection across Unicode line and paragraph separators, copying, Home and End, joining with `J` and opening a line with `o`.

The five workflows went from 15 matching screens out of 52 to 47 and then all 52. The 102 focused sanitizer checks included all 240 [Felix cases](../tests/felix.k1), covering 4,044 motion keys.

All 25 wider development comparison groups passed. Helix matched 488 screens and four split-window saves. Wheel checks matched 209 screens and 64 saves, with 61 verified cursor corrections. Line-ending checks matched 77 screens and 32 saves, with 35 corrected screens checked separately.

The frozen Apple Silicon archive at `d90c201` passed 530 tests per runtime configuration and 63 terminal replays. The process suite took 124.887 seconds, with 432 passes and two skips. The desktop build and benchmarks passed.

### Keeping a scrolled Helix split in place

Editing in one pane pulled a selection on line 7 back into view in the other pane, which had been scrolled to line 10. The problem reproduced in three builds, including one before the half-page changes. It came from the inactive pane adjustment at `890665b`.

At `22f8403`, the [regression test](../tests/scroll.k1) keeps line 10 at the top of the inactive pane after `rZ` and undo in the active pane. Line 7 remains selected offscreen. The first run had reported line 7 at the top.

The focused run passed 74 sanitizer checks and 24 comparison groups. The 31 [Helix wheel histories](../tests/parity/helix_wheel.py) matched 209 screens and 64 saves, with 61 cursor corrections for [Rust #536](https://github.com/codersauce/red/issues/536). The 38 [editor view histories](../tests/parity/editor_views.py) matched 287 styled screens and three saves. Five [Rust #535](https://github.com/codersauce/red/issues/535) cursor checks and two variable startup frames were assessed separately.

The Windows x64 binaries at `22f8403` passed console, Lua file operation, authenticated session and desktop checks under Wine 8. The run included a visual check of the desktop capture.

### Editing the last visible character

At `ee55d4c`, editing and Lua reads share a [line index](../document/line-ranges.k1). Each line start uses eight bytes for the byte and Unicode scalar offsets. In Vim, `$x` deletes the last visible character and leaves the line break intact.

The [#549 comparison](../tests/parity/line_endings.py) covered Vim and Helix with LF, CRLF, CR, vertical tab, form feed, NEL and the Unicode line and paragraph separators. Across 16 cases, 77 screens matched directly. Another 35 Vim screens matched a second Rust run that used `jlx0` to delete the visible letter and return to the start of the line. The test verified all 32 saves, including undo, with formatting disabled.

All 1,263 original key states matched. The movement suite matched 3,520 of 3,523 states directly and verified the three corrected columns in the editor and both session records. The `--strict` comparison still exposes the three Rust column differences.

The development run passed 48 comparison groups. Lua reads matched 184 screens, 69 replies and 12 offline fixtures. Six Visual Block highlights remained open until the [later column checks](#matching-visual-block-highlights-to-edits). Other checks matched 588 coordinate replies and 35 screens, 458 Vim screens and 144 saves, and 436 Helix views. The 120 focused sanitizer checks included 4,000 randomized replacements with undo and redo and a comparison against a fresh parse.

**Typing during a guest run.** Five alternating trials used a 10 MiB file at 80 × 24 with a busy Linux guest. Each sent 64 keys and measured terminal output, excluding physical display time. The table gives the median of each measurement across runs.

| Build | Launch | Typing p50 | Typing p95 |
| --- | ---: | ---: | ---: |
| `853189d` | 22.03 ms | 0.154 ms | 0.686 ms |
| Intermediate | 37.75 ms | 0.157 ms | 0.351 ms |
| `ee55d4c` | 16.45 ms | 0.144 ms | 0.261 ms |

The [field log](../meta/k1_fieldlog) at `7ccc4eb` explains how the scanner finds candidate line breaks in parallel and handles the final bytes individually. Two signed 32-bit offsets per line allow positions on either side of the editing gap. The [boundary tests](../tests/text.k1) move CRLF and multibyte separators through every position in a vector. The [storage test](../tests/lifetimes.k1) checks capacity reuse while repeatedly inserting and removing 16,384 lines.

### Seeing which control byte an edit will change

The [#548 comparison](../tests/parity/control_targets.py) at `65b60c0` checked the existing `853189d` development binary. Vim and Helix both displayed `·` for NUL, bell, Escape, unit separator and DEL. Ten histories edited each control byte and its neighbor. All 40 saves matched exactly, including undo.

Twenty screens matched Rust directly. The other 80 checked the marker against a separate Rust run with a literal middle dot, retaining the actual file’s notice and accounting for the marker’s dim color. The Lua context rerun matched all 34 replies and 33 shared screens. It checked every styled cell in the corrected NUL row separately. All 42 focused sanitizer checks passed.

### Generating commit messages from an enabled Lua plugin

At `853189d`, any enabled Lua plugin can call `agent.generate_commit_message` with its own text when AI is enabled. The request can run at startup and uses the configured Codex provider. Set `disable_ai = true` to block these requests.

The [generation comparison](../tests/parity/git_generation.py) used a local provider fixture. Across 26 workflows, 105 styled screens, 178 provider records and three commits in temporary repositories matched. The separate timeout test matched four screens and nine records. No live provider account was used.

After a transient notice was missed in Rust, the startup, command and disabled cases checked saved callback results across six repeats each. The [ownership tests](../tests/agent-commit.k1) covered two workers using callback number 1. The focused run passed 13 sanitizer checks and 49 process tests. The manual Git comparison matched 119 screens, 119 index checks and nine commits.

The Windows x64 console and desktop builds at `853189d` passed static checks.

### Restoring a panel’s own draft

At `a205dad`, a live Lua panel can capture and restore its own unsent text and cursor position in graphemes. Reopening the panel can restore a draft into an unused composer. Newer edits, clearing the text or submitting the draft take precedence. Layout events carry no draft text.

The [ownership checks](../tests/panel-drafts.k1) covered malformed drafts, replacement workers with the same name and 24 deferred restores with temporary storage reset and released. The focused run passed 88 sanitizer checks.

The final development build passed 39 comparison groups. The 85 [transcript workflows](../tests/parity/lua_transcript.py) matched 432 styled screens, 146 events and all 32 owner drafts. Draft checks now run by default and with `--strict`. All 95 panel records, 224 panel screens and 26 shutdown records matched. Another 22 groups covered Lua state and scrolling.

The frozen Apple Silicon archive at `a205dad` passed 524 tests per runtime configuration and 63 terminal replays. The process suite took 137.428 seconds, with 432 passes and two skips. Benchmarks and the signed AppKit build passed. Hidden-window checks covered Save All, independent undo, two-caret insertion, a rejected cut, late paste into a draft, accessibility, directory listing and frame capture.

### Moving after a Vim half-page scroll

At `df24310`, Ctrl-D and Ctrl-U keep the cursor’s screen row during the scroll. The next action restores the usual margin. The [undo record](../tests/scroll.k1) keeps the previous viewport.

Initially 39 of 54 key states matched. The expanded check matched all 121 across 32 histories. An intermediate build still differed on nine short screens. The final [scrolling comparison](../tests/parity/scrolling.py) matched 466 styled screens and 22 saves. The [Lua state comparison](../tests/parity/lua_state.py) matched 104 replies, 102 screens and eight saves.

All 1,263 original key states matched. The expanded [movement comparison](../tests/parity/movement.py) matched 3,520 of 3,523 states across 936 histories. The three [CRLF cases](https://github.com/codersauce/red/issues/549) remained open at this revision. The focused run passed 88 sanitizer checks.

### Protecting the file when a picker is unavailable

At `f082b91`, if the theme or buffer picker cannot open, K1 blocks input until the user presses Escape. A stopped plugin’s error stays visible until the next input, when K1 shows `Esc to resume`. The editor leaves the settings unchanged.

The [#547 comparison](../tests/parity/unavailable_picker.py) reproduced unintended edits, saves and undo in four Rust cases. Twelve K1 workflows checked disabled plugins, malformed settings, Vim, Helix, remapped keys and paste. Each verified the saved bytes before and after Escape, the first intentional edit and undo. A [separate check](../tests/buffer-picker.k1) confirmed that Escape from a macro or repeated key cannot resume editing.

The first run passed 34 of 35 groups and exposed a hidden plugin error. After the fix, all 38 groups passed, including 293 theme screens and configuration states with 18 updates, 379 buffer screens with 69 histories and eight saves, and 12 Document Symbols histories. The focused run passed 26 sanitizer checks.

**Archive checks.** Both Windows x64 builds at `f082b91` passed static checks. The frozen Apple Silicon run stopped at 518 of 519 ordinary tests. A [scrollback test](../tests/agent-activity.k1) expected a selection without giving the panel focus. At `6ab8526`, the test checks both focused and unfocused states.

The next Mac run passed all 519 ordinary and optimized tests and 63 replays. The process suite took 136.801 seconds, with 430 passes, two skips and one failure. A [plugin test](../tests/plugin_test.py) still expected an unknown command. At `952aac6`, it checks the Escape prompt, sends `dd`, verifies the document stays unmodified and presses Escape before quitting. The updated test passed in isolation on the same binary.

Both changes affected tests only. The frozen Apple Silicon archive at `952aac6` passed 519 tests per runtime configuration and 63 terminal replays. The process suite took 117.982 seconds, with 431 passes and two skips. The desktop build and benchmarks passed.

The Debian run at `f082b91` stopped at 517 of 518 ordinary tests on the same unfocused scrollback assertion. In the first Wine 8 run, file and plugin checks passed before the console helper exited with status 1 in console mode 152. The same binaries and test driver passed on retry, including console I/O, private state, Lua file operations, session ownership, desktop input and capture. The initial console failure remains unexplained.

At `952aac6`, the Debian guest (binary digest prefix `1c4f1a33`) passed 518 ordinary tests, 518 optimized tests and 63 terminal replays. The first process run took 592.886 seconds. Of 433 tests, 412 passed, one was skipped, 19 timed out waiting for assertions and one hit a subprocess timeout. The cause was undetermined.

The 20 timed-out tests passed together in 44.978 seconds on the same Debian binary. The first full retry took 369.400 seconds, with 431 passes, one skip and one timeout. Both full runs timed out at the first `:Report` in the reload test with `Starting old` visible.

At `7bb611d`, the [reload test](../tests/plugin_process_test.py) waits for the plugin’s activation message in place of a fixed 300 ms delay. Only that test file changed in the guest. The original `952aac6` binary’s digest matched before and after the run. Six reload repeats and all 20 focused tests passed. The full process suite then took 503.617 seconds, with 432 passes and one skip.

All 518 sanitizer checks, the package checksum, the installed self-check and all 63 replays before and after installation passed. The activation wait addresses the recurring reload timeout. The other initial timeouts remain unexplained.

### Undoing prompt input and updating Lua text panels

Typing `abc`, then pressing Escape, `u`, `x` and Enter used to submit `a` in K1 and `ab` in Rust. At `70ed8a3`, [prompt history](../tests/conversation.k1) restores the insertion point after the last character. Both editors now submit `ab`. Ten isolated runs matched 82 screens and the submitted text.

At `56996ff`, the [Lua panel comparison](../tests/parity/lua_transcript.py) expanded from 14 matching workflows out of 40 to 85 histories. All 432 styled screens matched. The driver checked 146 reference events and exact local pastes while streaming text, replacing actions, hiding panels and restoring focus. These tests used no live provider or system clipboard.

At `56996ff`, K1 still omitted the panel’s own composer from 32 snapshots. The [later owner checks](#restoring-a-panels-own-draft) cover all 32 drafts.

During development, five Agent shortcut checks failed. After those fixes, one of 53 lifecycle screens still differed until global shortcuts cleared a stale notice. The final focused run passed 15 Agent comparison groups, including 88 prompt and 53 lifecycle screens. It also passed 88 sanitizer checks, including [48 replacements](../tests/plugin-panels.k1) and a rejected action update. An earlier build passed 64 process tests and 69 RPC panel histories, excluding the five oversized layouts.

### Navigating and editing code by syntax in Vim

At `cbade0f`, `]f` jumps to the next function, `dif` deletes its body and `vaf` selects the whole function. Press Space followed by `]a` to swap a parameter with the next one. These commands depend on the active grammar and its queries. They stop above 2 MiB and have time and capture limits. Verification covered 27 [query files and their licenses](../runtime/queries/textobjects/README.md). Queries compiled for 16 language IDs.

The [live comparison](../tests/parity/vim_structure.py) improved from four matching workflows out of 76 to all 76. The expanded run matched 544 screens and 188 saves in 94 workflows. The [per-key comparison](../tests/parity/structure_state.py) matched 540 states across 89 histories with default bindings. The four custom query cases and one remapping ran only in the live editors. Both drivers now open each fixture with its specified filename.

The earlier run passed 113 focused checks before two tests were added. The final [structural tests](../tests/structure.k1) passed all seven sanitizer checks. Ten Rust editing tests and 11 Rust structural tests also passed.

**One counted jump.** In a 21,627-byte Rust file with 801 functions, the benchmark sent `300]f` from line 1 and waited for `301:1` and `fn f0300` in terminal output. Searching at each stop took a median of 346.50 ms, querying once took 21.17 ms and Rust Red took 15.39 ms. The test also checked two Ctrl-O jumps followed by Tab.

Each build ran five times in alternating order from fresh launches on a busy Apple Silicon Mac, before the final parser guard. This measures one navigation command and excludes display time.

The final 62 comparison groups at `cbade0f` included the 544 structural screens and 188 saves, 580 syntax screens and 183 paste screens with 54 saves. The 540 default per-key states matched again.

The frozen Apple Silicon archive passed 516 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 112.297 seconds, with 431 passes and two skips. The signed AppKit build passed hidden-window checks for Insert, Save All, menus, double-clicks, undo, two carets, command focus, literal input and capture. Benchmarks and static checks of both Windows x64 builds passed.

The `cbade0f` Debian x86-64 build under QEMU (digest prefix `c708cef9`) passed 515 tests per runtime configuration and 22 keyboard cases. The process suite took 301.227 seconds, with 432 passes and one skip. The package verified and all 63 replays passed before and after installation.

The Windows x64 builds at `cbade0f` passed the Wine 8 checks for files, console input, Lua, workers, session startup and shutdown, desktop input and undo. The desktop capture was visually checked.

### Highlighting files without a final newline

At `d7b9d27`, syntax colors in the editor stop at the last complete line. Tree-sitter still parses the entire document for structural commands. The [syntax comparison](../tests/parity/syntax_views.py) included 29 new frames across six histories in Rust, JSON, Bash and Lua. All 580 frames matched before the final helper extraction. Fourteen focused sanitizer checks passed afterward.

### Matching nested delimiters and pasting in split windows

At `56044ab`, the [Matchit comparison](../tests/parity/matchit.py) checks where a motion lands and which characters an operator consumes. In `(🌊🌊[x)abc]`, the cursor starts on `x` for the selection. With F6 mapped to `MatchitSelectAround`, Visual mode chooses the range by Unicode scalar positions. Deleting it leaves `abc]`.

The earlier `adb77c0` build matched five of the first 62 workflows. The expanded run covered 92 workflows, matching 563 styled screens and 184 saves including undo. Four additional cases checked [the cursor correction](https://github.com/codersauce/red/issues/535) against the actual edit target. The final development build passed 90 focused sanitizer checks. One [scratch space test](../tests/matchit.k1) used 1,120 additional bytes for 65,536 adjacent pairs.

The [Vim paste comparison](../tests/parity/vim_put.py) matched 183 styled screens and 54 saves across 27 histories, including 12 with shared windows. Five cases involving half-page scrolling and switching back to a split had failed before `890665b`. All 43 screens in the rerun matched.

Four more differences came from measuring the gutter before the first draw. Rendering both initial views before sending keys resolved them. The original 1,263 states still matched. The expanded [movement comparison](../tests/parity/movement.py) matched 3,399 of 3,402 states across 904 histories. The same [three CRLF states](#vim-navigation-and-crlf-line-endings) remained open at this revision.

All 158 development comparison groups passed at `56044ab`. These included 239 pane screens, 466 scrolling screens and 22 saves, 187 selection screens and 82 saves, and 87 Insert selection screens and 39 saves. Long lines matched 254 screens and 26 saves, with seven viewport and nine wheel corrections checked separately.

The frozen Apple Silicon archive at `56044ab` passed 508 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 112.180 seconds, with 431 passes and two skips. Desktop signature verification, benchmarks and static checks of both Windows x64 executables passed.

Both Windows binaries at `56044ab` passed under Wine 8. Checks included console input, private files, plugin workers, Lua file operations, session startup and shutdown, desktop input, undo and project tree capture.

### Restoring Bash colors after undo

Undo restored the original Bash text but changed the colors of `else` and `fi`. At `7fe325c`, replaying one replacement gives Tree-sitter both the old and the new positions. Replaying multiple edits still triggers a fresh parse. The [highlight importer](../tools/highlights.py) verified the Bash query and license against Rust Red’s pinned grammar archive.

None of the first 33 Bash screens matched. The [syntax comparison](../tests/parity/syntax_views.py) then matched all 551 screens, including 33 Bash editing screens across three themes and five with an incomplete conditional. A [multiline UTF-8 test](../tests/project.k1) alternated six undos and six redos. The development build included Matchit changes in progress and passed 43 focused sanitizer checks and 47 process tests.

### Vim navigation and CRLF line endings

At `adb77c0`, counted paragraph and sentence motions preserve intermediate jumps. Word edits distinguish an empty line from a single character. The original 1,263 per-key checks still matched. Across [736 additional histories](../tests/parity/movement.py), 2,750 of 2,753 states matched, including recovery, pending keys, marks and the cursor.

Three states differed in the `crlf-word` cases for `$w` and `$3w`. Rust’s line-end column can include the hidden carriage return. K1 puts the cursor on the last visible character. The [later line-ending comparison](#editing-the-last-visible-character) checked these corrections explicitly.

The [terminal comparison](../tests/parity/vim_navigation.py) matched 458 styled screens and 144 exact saves across 72 workflows, including undo. The focused runs passed 147 Rust movement tests and 70 K1 sanitizer checks.

An earlier `76j` test at 54 × 12 differed in three frames. After adjusting the viewport margins, 41 groups passed on a development build before the last register message fix. These included 466 scrolling screens and 22 saves.

The final development build at `adb77c0` passed all 70 regression groups. Scrolling matched 466 screens and 22 saves. The run repeated all 458 navigation screens and 144 saves, plus 452 block selection screens with 102 saves, 365 text object screens with 110 saves and 676 transformation screens with 196 saves.

The frozen Apple Silicon archive passed 500 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 112.125 seconds, with 431 passes and two platform skips for filesystem and freedesktop Trash cases. The desktop build passed strict signature verification. Benchmarks and static checks of both Windows x64 executables passed.

Both Windows binaries passed the Wine 8 smoke test. Checks covered private files and state, self-check, workers, the console, Lua file operations, authenticated session startup and shutdown, desktop input, undo and project tree capture.

GTK at `adb77c0` passed under Xvfb in QEMU. The test covered native typing, directory and project tree input, Save All, independent undo, two carets, draft controls, resize, clipboard, quit and a 1080 × 655 capture. The package checksum matched. The extracted executable was byte-identical to the tested build (digest prefix `ccf3dc17`).

The `adb77c0` terminal build under Debian x86-64 in QEMU (digest prefix `6bd12a17`) passed 499 tests per runtime configuration and 22 keyboard cases. The process suite took 289.699 seconds, with 432 passes and the Finder test skipped. The package verified and all 63 replays passed before and after installation.

### Opening logs and checking language packs

At `0ad50f7`, the [log and language pack comparison](../tests/parity/lua_surfaces.py) exercised Lua’s `ctx.ui.view_logs()` and `ctx.ui.list_plugins()`, F6 mapped to `ViewLogs`, Space P and `:plugins`. An intermediate width calculation failed the duplicate version check. The picker now measures new rows with the loading footer, then uses the final status on the next resize.

The comparison went from seven matching workflows out of 15 to all 37. It matched 193 styled screens with cursor positions and 35 checks of active text and window layout. Editing a copy of a temporary UTF-8 log left the original bytes intact. The run passed 51 process tests, 17 sanitizer checks and 58 comparison groups, including the offline language pack lifecycle.

At `cc18d5c`, the manager explains when a pack requires a different platform or Red API version. It lists missing required and optional tools without running them and warns when an install would replace a custom package.

Five [catalog checks](../tests/package_test.py) failed before the change and passed afterward. The run passed 53 process tests and 14 sanitizer checks. All 37 comparisons and the offline lifecycle passed again. Eight related Rust tests passed across the two changes. The fixtures used a local sample pack, an invalid catalog URL and a stand-in for `curl`. Live downloads remain untested here.

The frozen Apple Silicon archive at `cc18d5c` passed 496 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 113.271 seconds, with 431 passes and two skips. The signed desktop build and benchmarks passed.

The Debian x86-64 guest under QEMU at `cc18d5c` (binary digest prefix `721c2d37`) passed 495 tests per runtime configuration and 22 keyboard cases. The process suite took 287.801 seconds, with 432 passes and one Mac-specific skip. Package and checksum verification passed, along with all 63 terminal replays before and after installation.

### Starting RPC plugins on a command or file event

At `e5d0937`, a native plugin starts on its first declared command or event. Supported events are `editor:ready`, `file:opened` and `file:saved`. The editor starts one worker per manifest and checks that the plugin reports the commands and events it declared.

While the worker starts, the [activation queue](../services/rpc-activation.k1) holds up to 64 events within 16 MiB. A command that started the worker runs before queued file events. The 65th event stops only that worker.

The initial [comparison](../tests/parity/rpc_activation.py) matched two of 32 histories. The final run at `e5d0937` matched 52 of 53 across 135 reference messages. K1 did not advertise `red/ClipboardWrite` at that revision. The [later clipboard comparison](#writing-to-the-clipboard-from-an-rpc-plugin) verified the complete method list at `8bc3061`.

An older [package test](../tests/package_test.py) waited for a startup notice before the first trigger. It now checks the stored count, saves the file and verifies the delivered event. The focused run passed 64 process tests with one skip, 33 sanitizer checks and 55 comparison groups.

The frozen Apple Silicon archive passed 496 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 110.221 seconds, with 429 passes and two skips. The signed desktop build, benchmarks and static Windows x64 checks passed.

The Windows builds at `e5d0937` passed console, authentication, Lua and desktop checks under Wine 8, including a visual check of the capture.

### Shutting down RPC plugins together

At `dfa0efd`, the editor [waits for plugins concurrently](../services/rpc-exit.k1). Each active plugin has two seconds to acknowledge shutdown and another two seconds to exit after acknowledgement. Only a matching acknowledgement triggers the exit request. A retiring worker can no longer change the document or stored values.

The [shutdown comparison](../tests/parity/rpc_lifecycle.py) went from two matches in 12 histories to all 12. It checked a pending command, a stale reply, a late storage write and a rejected shutdown that received no exit request.

Two unresponsive plugins shared each trial. When neither answered, Rust took 2.130 seconds and K1 took 2.111 seconds. When both acknowledged shutdown but stayed alive, Rust took 2.151 seconds and K1 took 2.136 seconds. Each result came from one local run.

The focused run passed 33 comparison groups, 74 process tests and 19 sanitizer checks, including [16 replacements](../tests/rpc-exit.k1). The frozen Apple Silicon archive passed 493 tests per runtime configuration, 22 keyboard cases and 63 replays. The process suite took 109.930 seconds, with 429 passes and two skips. The signed desktop build and benchmarks passed.

The Debian x86-64 guest under QEMU at `dfa0efd` (digest prefix `7401309e`) passed 492 tests per runtime configuration and 22 keyboard cases. The process suite took 294.548 seconds, with 430 passes and one skip. Package and installation checks passed, including 63 terminal replays before and after installation.

### Validating RPC messages and late replies

At `7c06d22`, K1 checks each [RPC message](../services/rpc-wire.k1) before dispatch. The 8 MiB limit includes the final newline. The editor matches pending commands by their exact string IDs and ignores valid replies to retired requests. Internal Lua workers still use numeric IDs.

All 45 [live RPC histories](../tests/parity/rpc_protocol.py) matched, including the [16 unchanged Rust v1 fixtures](../tests/parity/rpc_v1_envelopes.jsonl). They covered unknown methods, invalid messages, late replies, subsequent commands and why a worker stopped. These checks do not guarantee that a departing worker receives a final error response.

The focused run passed 49 process tests and 24 sanitizer checks. In [64 rounds](../tests/rpc-wire.k1), a numeric ID and a previous string ID both left the current call pending. Only the matching string ID completed it.

### Sending a picker choice to the right plugin

At `adeee85`, `PickerOpen` accepts up to 4,096 items. K1 checks the entire request before replacing a list. Enter sends the selection to the connection that opened the picker. Escape and Ctrl-C send a cancellation without the highlighted item. Replacing a picker sends neither event.

None of the first 37 workflows matched completely. The [expanded comparison](../tests/parity/rpc_picker.py) matched all 56, with 64 replies, 192 styled screens and 42 events. Two plugins reused the same local ID. Other cases covered object and array rows, filtering, 4,096 and 4,097 items, replacement, F1 and disconnects.

The run passed 72 process tests and 29 sanitizer checks. The [host tests](../tests/rpc-ui.k1) covered 64 successive replacements, stale shortcuts and reloading a plugin from the same path.

The 50 development comparison groups included RPC edits, macros, 219 Lua picker screens with 4,454 callbacks and 224 Lua panel screens with 95 records. The [five oversized layouts](#docked-text-panels-from-rpc-plugins) remained open at this revision in a separate rerun of 74 RPC text panel histories.

The frozen Apple Silicon archive at `adeee85` passed 488 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 110.583 seconds, with 429 passes and two skips. The signed desktop build and benchmarks passed. Both Windows x64 builds passed static checks and the Wine 8 smoke test, including console input, Lua operations, authenticated sessions, desktop input, undo and capture.

### Finding the reason a plugin stopped

The frozen Apple Silicon run at `82a36e6` passed 485 ordinary and 485 optimized tests, 22 keyboard cases and 63 terminal replays. The 431 process tests included two skips and one failing test. Its exit and invalid-result cases both waited for the old `Stopped rpc-document` notice. The file bytes stayed unchanged in both cases. The run stopped before sanitizer verification.

At `c203077`, `:messages` preserves the plugin name, failure stage, source and reason, even if another notice occupies the last line. A disconnect with a pending command reports that the plugin closed its output. An idle disconnect reports a closed connection.

The [macro comparison](../tests/parity/macro_plugins.py) now checks the recorded reason in both editors. It passed along with 34 process tests and 13 sanitizer checks. K1 still stops macro playback on denial or a busy command.

The frozen Apple Silicon archive at `c203077` passed 485 tests in each of the ordinary, optimized and sanitized builds, 22 keyboard cases and 63 terminal replays. The process suite took 112.977 seconds, with 429 passes and two skips. The signed AppKit build and benchmarks passed.

The hidden AppKit window test checked Save during Insert, Save All, directory double-clicks, Alt-click and multi-caret undo, late paste, committed text, literal input, accessibility bounds, command focus and frame capture.

All 13 shared comparison groups passed under their existing criteria. Status line checks matched 42 replies and 50 lines. Message checks matched 75 replies and 94 screens. The [plugin failure comparison](../tests/parity/plugin_failures.py) still matched 42 of 46 screens exactly, with the same four host traceback differences.

The `c203077` Debian x86-64 build under QEMU (digest prefix `048ef9f0`) passed 484 tests per runtime configuration and 22 keyboard cases. The process suite took 289.234 seconds, with 430 passes and one Mac-only skip. Package and installation checks passed, including 63 replays before and after installation.

### Docked text panels from RPC plugins

At `82a36e6`, two plugins can use the same panel ID without sharing actions. Each connection can own up to 16 panels. Pressing `q` sends the owner a close request. The plugin decides when to dispose of the panel.

The [strict comparison](../tests/parity/rpc_panels.py) passed 69 of 74 histories on the optimized Mac development build. All 362 replies and 80 events matched, along with 559 of 578 styled screens. The cases covered F1, clicks on the footer, syntax colors and tabs in code blocks.

**Oversized panels.** All 19 screen differences came from `overwide`, `overhigh`, `oversize`, `opposite` and `limit`. The [resize test](../tests/panel_layout_test.py) checks the cursor and saved bytes before and after undo. The [later comparison](#keeping-the-edit-target-visible-after-a-resize) verified all 19 corrected layouts against separate Rust runs.

An early run passed 37 of 38 process tests. After removing an experimental layout change, all 82 process tests and 30 targeted sanitizer checks passed. The [panel tests](../tests/rpc-panels.k1) covered 48 replacements, duplicate IDs across owners, stale F1 actions and the panel limit. Hover checks matched 155 screens and six saves, with three cursor corrections checked separately.

The 53 shared comparison groups ran on an earlier development build before the final pointer focus change. The Windows x64 builds at `82a36e6` passed static checks and the Wine 8 smoke test, including console input, Lua, authenticated sessions and desktop capture.

### Applying and undoing edits from RPC plugins

At `6db2fc6`, `DocumentApply` checks the expected revision and the [entire edit list](../services/rpc-edits.k1) before changing text. Up to 10,000 edits form one unsaved transaction. `DocumentUndo` can reverse only the latest transaction, and only for the plugin that made it. Requests with an unknown field or a missing tuple member previously changed text. K1 now rejects them.

If the user switches documents during a request with no explicit target, K1 rejects the request. A plugin can name another open file by path. Targeting a background document by ID also requires `allow_inactive: true`. The current pane keeps focus.

The Mac development build matched 208 replies, 242 styled screens, three saves and three watch events in [36 workflows](../tests/parity/rpc_edits.py), including eight delayed commands. The fixture sent real transaction IDs back to the editor. Only the comparison step checked uniqueness and replaced IDs with the steps that produced them.

The 39 regression groups included the earlier macro safety exception for denied or busy plugin commands. The run passed 127 process tests and 23 sanitizer checks after the stale transaction test was updated to expect the actual error wording.

The frozen Apple Silicon archive at `6db2fc6` passed 482 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite had 429 passes and two skips. The signed desktop build and benchmarks passed.

The Debian x86-64 guest under QEMU at `6db2fc6` (binary digest prefix `bc094cb4`) passed 481 tests per runtime configuration, 22 keyboard cases and 430 process tests, with one Mac-only skip. Package and installation checks passed, including 63 terminal replays before and after installation.

### Creating and watching documents from RPC plugins

At `36f3762`, `DocumentCreate` creates an editable buffer without changing focus. `DocumentShow` opens it. The editor keeps the document, its syntax and the initial undo entry after the creating plugin disconnects. Plugins can request snapshots by ID or path, including selections.

Each connection can watch two documents. Within a 50 ms window, the [watch](../services/rpc-document-editor.k1) keeps the latest revision and the first notification deadline. Closing the document replaces any pending change with a close event. `DocumentUnwatch` ends the subscription.

All 19 initial workflows failed with 166 differences. The [expanded comparison](../tests/parity/rpc_documents.py) used two isolated local packages. Across 33 workflows it matched 238 document replies, 282 styled screens, 13 events and two exact saves. Cases included aliases, CRLF, splits, renames, invalid requests and separate event streams for each plugin.

The 26 sanitizer checks included [tests](../tests/rpc-documents.k1) for 1,024 revisions on one watch and the 8 MiB response limit. At this revision the test counted the encoded request ID and string quotes. A response exactly at the limit succeeded and one extra byte produced an error. The [later framing check](#validating-rpc-messages-and-late-replies) also counts the final newline. Another 73 process tests and 11 pinned Rust tests passed at `36f3762`.

The frozen Apple Silicon archive at `36f3762` passed 480 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite had 429 passes and two skips. The desktop build and benchmarks passed.

Both Windows x64 cross-builds passed static checks and a Wine 8 smoke test. Checks covered console input, Lua file operations, authenticated sessions, desktop editing, undo and a visual check of the capture.

### JSON highlighting and built-in shortcuts

At `791b76e`, JSON and JSONC share a Tree-sitter query verified against Rust Red’s locked dependency by the [highlight importer](../tools/highlights.py). The same seven cases went from zero matches to 87 of 87 styled screens. All 513 screens in the [full syntax comparison](../tests/parity/syntax_views.py) matched.

After correcting an escaped newline in the test input, eight focused sanitizer checks passed. The [replacement test](../tests/source-render.k1) switched between JSON and JSONC 24 times and checked the same highlight ranges for a key, an escape and a Boolean.

The `791b76e` build on Debian x86-64 under QEMU (digest prefix `f38a4d57`) passed 476 tests per runtime configuration, 22 keyboard cases and 429 process tests, with one Mac-only skip. Package and installation checks passed, including all 63 replays before and after installation.

Installing a package without key bindings had also broken built-in key sequences. The [regression test](../tests/package_test.py) timed out switching to the first pane. At `fa4e4b8`, all 14 package tests passed. The new case switched panes with Ctrl-W h and Ctrl-W l, checked `G` and `gg`, and confirmed that only the intended file changed after saving. The development build included other RPC changes in progress.

### Saving all modified files before quitting

At `b129ec7`, `:wa` and `:wa!` both format modified files when formatting is enabled. The same holds for `:wall` and `:wall!`. Use `:wqa!` to force the writes and skip formatting. Ordinary `:wqa` waits for outstanding saves. A failed write or a new unsaved edit keeps the editor open.

The first [two-file comparison](../tests/parity/write_all.py) matched ten of 11 workflows. A conflict preserved the file bytes but sent `didChange` out of order. After the fix, all 11 matched across 104 document messages. The tests checked both files before releasing the first reply and again after completion. Forced writes were checked only after completion.

All 24 comparison groups passed on the optimized build. Six [external formatter workflows](../tests/parity/write_external.py) checked ten process calls. The 29 Save As workflows matched all 211 messages again. The 124 process tests included [editing the second document](../tests/formatter_test.py) while the first formatter waited. The second file stayed unchanged on disk until the user explicitly saved it. Twenty sanitizer checks included 64 rounds of releasing pending quit requests.

A signed Mac development build exercised the menu handlers in a hidden window. It saved during Insert mode, tested undo and ran Save All after the test placed the cursor in column one before `x`. This check did not exercise native file dialogs.

The frozen Apple Silicon archive at `b129ec7` passed 476 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite had 428 passes and two skips. Benchmarks and the signed hidden-window test passed, including Save and undo.

The Windows x64 builds passed static checks, but the first Wine 8 desktop run failed when recovery rejected the temporary directory. At `f25fd61`, only the [Save test](../desktop/bridge.k1) changed. It lets recovery create a private subdirectory. AppKit and the rebuilt Windows app under Wine then passed. The Windows run included a visual check of the capture.

The frozen `f25fd61` GTK build passed under Xvfb on Debian x86-64 in QEMU. Two menu tests covered saving during Insert, independent undo and Save All. Native resize, clipboard, save, undo, redo and quit also passed. Verification included a 1080 × 655 capture, the package checksum and the extracted executable (digest prefix `ef3339e9`).

### Formatting a file under its new name

At `be522be`, Save As uses the destination’s language server and indentation settings. Each document can have one [pending save](../services/format-save.k1). Editing the text again cancels that write. A server error saves unformatted text with a warning. A malformed reply cancels Save As. External formatter behavior stayed unchanged.

The first [comparison](../tests/parity/format_save.py) matched five of 23 workflows. The final development build matched all 29, including `:enew`, `:saveas`, ordinary saves, `:wq` and undo. The driver compared 211 `textDocument` messages across local Rust and Python server fixtures, checking versions, paths, edits and formatting options. When another process created the destination first, its bytes stayed intact. A subsequent `:w!` confirmed that the buffer still pointed to the original file.

The servers share a one-second shutdown window. Both replied after a 350 ms delay without receiving an early exit. The [lifetime test](../tests/lsp-save.k1) repeated rejection and cancellation across 48 rounds after resetting temporary storage. The first assertion counted retained warnings, so the test now releases message history before checking the pending saves and checks full teardown separately.

The focused run passed 18 sanitizer checks, 103 process tests and 20 pinned Rust tests. The frozen Apple Silicon archive at `be522be` passed 474 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite had 427 passes and two skips. The signed app build and benchmarks passed.

### Separating workspace history and sharing checkout filters

At `c83b5c8`, Agent transcripts and prompt histories follow both the workspace and the provider. K1 leaves older unscoped Agent files untouched and does not load them. Session restore checks the saved working directory before applying an older snapshot.

Eight of 15 stored values initially differed. The [expanded comparison](../tests/parity/storage_scope.py) matched all 26 across launches, including malformed preferences and a symlink whose target stayed unchanged. The test used a local script with both provider executables disabled.

Find Files and Find in Files keep separate filters. Subdirectories share the checkout’s filters. A linked worktree has its own settings. The [filter comparison](../tests/parity/file_picker_filters.py) covered 14 launches and four settings files. All 20 screens with at most one result matched exactly.

**Result order varied.** All six multi-file searches returned the same paths and details. Five listed them in a different order in the final run, up from four earlier. Repeating one query produced four orders in five Rust runs and one order in three K1 runs. Each editor’s preview matched its selected row. Saved bytes confirmed the edit and undo in the selected file.

The first Find Files run matched 376 of 377 screens. Five repeats of the Helix `main:2` case matched all 20 screens. The optimized Mac build passed 57 comparison groups, including 377 Find Files screens, 304 Find in Files screens with nine saves, 121 RPC replies outside the purge case and 38 storage histories. Eight focused sanitizer checks, 77 process tests and 11 pinned Rust tests passed.

The frozen Apple Silicon archive at `c83b5c8` passed 473 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite had 427 passes and two skips. The desktop build and benchmarks passed. Windows x64 verification at this revision covered static checks only.

Under Debian x86-64 in QEMU, `c83b5c8` passed 472 tests per runtime configuration, 22 keyboard cases and 428 process tests, with one Mac-only skip. Package verification and all 63 replays before and after installation passed. The verified export had SHA-256 prefix `a80e8bcf`.

### Which writes survive a failed Lua command

K1 used to save pending plugin writes even when the command failed before Rust would have processed them. At `07320fb`, reads can see pending updates. Each reply commits writes up to that request’s sequence number. Successful completion commits the rest. Failure or cancellation discards writes still pending. Each [batch](../services/plugin-writes.k1) holds up to 4,096 writes and 8 MiB of keys and values.

Initially seven of 24 histories matched. The [expanded comparison](../tests/parity/storage_order.py) matched all 38, including nested callbacks, delayed reads and cancelled searches. Every case began with an existing value so the comparison could distinguish a discarded write from deletion.

Before cleanup, 113 comparison groups passed. The final optimized build passed 43 focused groups, including the 38 histories and 121 RPC replies outside the purge case. Six sanitizer checks included 32 cycles of 64 pending writes. The plugin process suite had 54 passes and two skips.

The frozen Apple Silicon archive passed 471 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. Of 429 process tests, 427 passed and two were skipped. The signed desktop build passed. One benchmark completed 100,000 moves and redraws in 1,965 ms, with 70,336 bytes of peak sampled scratch space and a 3,641-byte retained frame. A guest and other comparisons ran concurrently, so this single result cannot establish a performance trend.

### Plugin settings and storage across restarts

At `130f479`, each RPC plugin reads its own configuration and stored values. Keys that differ only in case or Unicode spelling stay distinct. The [Lua comparison](../tests/parity/lua_storage.py) recovered all 16 keys after restart, including an empty string, path separators and embedded NULs. Four malformed calls were rejected both live and offline.

The initial [RPC comparison](../tests/parity/rpc_storage.py) matched 37 of 122 replies. After adding rejected writes and testing purge separately, all 121 replies outside the purge case matched. The run passed 36 comparison groups outside that case. A [unit test](../tests/plugin-storage.k1) now expects a read with an extra value to be rejected.

**Initial purge comparison.** Five of six replies matched when removing and reinstalling a plugin. Rust reported a successful purge and removed the plugin data directory, but after reinstall the plugin could still read its old value from preferences. K1 returned `null`. Two repeats with the key `count` reproduced the difference. The other plugin retained its value of `72`. The [expanded checks](#purging-one-plugins-saved-data) verified both owners’ files and values.

The frozen Apple Silicon archive at `130f479` passed 469 tests per runtime configuration and 63 terminal replays. The process suite had 427 passes and two skips. The AppKit build, benchmarks and Windows x64 cross-build passed.

Wine 8 exercised the same `130f479` Windows terminal and desktop binaries after their hashes were verified. Console, file and state checks passed, along with Lua file operations, authenticated session ownership, desktop input, undo and project tree capture.

### Protecting active messages and keeping plugin issues separate

Publishing a 1,025th Lua issue used to displace an active one. At `59adcff`, all 1,024 active entries survive. A new plugin issue appears briefly when history is full. Dismissing an entry frees its slot. The editor keeps its own latest error separately.

The [message comparison](../tests/parity/messages.py) matched 381 screens and three exact saves across 49 histories, including 27 screens with a full history. A [K1 test](../tests/messages.k1) kept a job running alongside 1,023 issues while replacing the editor’s latest error 32 times. The run passed 23 comparison groups, 12 sanitizer checks and 71 process tests.

At `04d118a`, [two installed RPC plugins](../tests/parity/rpc_messages.py) both published an issue named `build`. Each could update or resolve only its own issue. An invalid update preserved the existing remedy. The editor advertises `red/MessageShow`, `red/IssuePublish` and `red/IssueResolve`.

The first comparison found 117 differences, including the advertised methods. The final run matched 75 replies and 94 screens. Status line checks matched another 42 replies and 50 lines. The macro check, 79 sanitizer checks and 63 process tests passed. The [ownership test](../tests/rpc-messages.k1) verified that the issue stayed active through 64 attempts by the other plugin to resolve it.

The frozen Apple Silicon archive at `04d118a` passed 467 tests per runtime configuration and 63 terminal replays. The process suite had 427 passes and two skips. The AppKit build and benchmarks passed. Both Windows builds passed the Wine 8 smoke test, including desktop capture.

### Resizing splits and releasing an interrupted drag

At `60abffe`, losing focus ends a resize gesture. A later drag or release can no longer move the old divider. The [window comparison](../tests/parity/windows.py) went from 144 matching screens out of 231 to all 239 across 22 workflows, including an interrupted drag.

The [theme comparison](../tests/parity/divider_themes.py) checked every cell in the split divider at rest, during keyboard resize and after release. All 438 columns matched across 134 bundled themes and 12 custom themes. Three fixes covered a cursor with only a background color, an invisible foreground and a translucent editor background. This comparison covered split dividers only.

Nine Rust tests, 13 focused K1 sanitizer checks and 87 process tests passed. The frozen Apple Silicon archive passed 465 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite had 427 passes and two skips. The signed AppKit build and benchmarks passed.

Under Debian x86-64 in QEMU, `60abffe` passed 464 tests per runtime configuration, 22 keyboard cases and 428 process tests, with one Mac-only skip. Package and installation checks passed, including 63 replays before and after installation. The verified export had SHA-256 prefix `18ce98cd`.

### Reporting pane divider actions to Lua

At `bf0b650`, Lua receives a named action for each keyboard move of a pane divider and for leaving resize mode. Switching focus between identical views still reports the focus change and skips a duplicate `viewport:changed` event.

Six of ten new histories matched initially. The expanded [file and window comparison](../tests/parity/file_events.py) matched 570 screens, 1,107 events and ten saves. The split reload checks matched another 116 screens and 28 saves, with three cursor corrections checked separately. The focused run passed 94 sanitizer checks and 80 process tests.

### Searching messages and reviewing shell jobs

At `370af60`, open `:messages` or click the notification line to review issues. Use `:jobs` for shell output. In either view, `/` searches summaries and details, `f` cycles filters and `y` copies the details to the default register. On a running job, `d` marks the item read and leaves the job running. Press Ctrl-C to cancel it.

In 31 initial workflows on a development build of `b72ca36`, 184 of 259 screens differed and all three copy checks saved the wrong bytes. The [expanded comparison](../tests/parity/messages.py) matched 354 styled screens across 47 histories. All three files saved after pasting matched exactly, including multiline text, emoji and tabs. The system clipboard was disabled. The driver checked timestamps against each run’s clock, then masked only time digits and the running job’s spinner phase.

The cases covered F1 help, dismissal, cancellation and returning to Insert or Visual mode after a mouse click. The [job tests](../tests/jobs_test.py) changed in three places after comparison with Rust. Ordinary command errors stay out of history. The search test now uses Alt-Backspace in place of Ctrl-W to delete a word. Page Down advances five rows of details.

All 25 comparison groups passed, including concurrent cancellation, a lost session connection and undo after a filter. The run passed 58 Rust tests. The Mac development build passed 117 sanitizer checks and 139 process tests, with one Linux-only skip. The Windows x64 console and desktop executables passed static checks.

Wine 8 also checked the `370af60` Windows terminal and desktop binaries (digest prefixes `520ac627` and `a693beed`). The Lua, session owner, console and desktop checks passed, including a project tree capture.

**Full Mac run.** At `370af60`, the archive stopped at 463 of 464 tests. Rejecting a shortcut after the picker changed added an unwanted history record. At `7b130dd`, warnings about a changed picker or prompt still appear but stay out of `:messages`. The [regression test](../tests/content-search.k1) checks both the visible notice and the empty history.

Eighteen focused sanitizer checks and the paired job tests passed. The message comparison matched 354 screens and three saves again. Search matched 28 screens and 34 replies. The frozen Apple Silicon archive at `7b130dd` then passed 464 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite had 427 passes and two platform skips. The signed AppKit build and benchmarks passed.

The Debian x86-64 guest at `7b130dd` passed 463 tests per runtime configuration. The process suite took 283.734 seconds, with 428 passes and one skip. The export and package verified, and all 63 terminal replays passed before and after installation.

### Ordering Lua requests across workers

At `b72ca36`, the [editor assigns request IDs](../services/plugin-requests.k1) in registration order during activation, then handles `editor:ready` and replies. Only the issuing worker can complete or cancel a request. The bundled symbol listener now starts at launch and reports a missing `lsp_symbols` entry when a replacement `plugin_config` omits it. Other on-demand plugins keep their existing startup behavior.

An intermediate build passed 72 of 73 groups, missing one settings case. Running the listener removed the need to reserve an ID for it. The first configuration request took ID 1 and the test plugin received IDs 2, 3 and 4.

All 88 groups passed on the final development build. The [request comparison](../tests/parity/plugin_requests.py) matched 16 histories and 54 styled screens, including three delayed-reply trials with six language server requests. All 14 settings histories, the offline and restore trials and symbol input checks passed. The focused run passed 92 sanitizer tests, 149 process tests with two skips and four final unit checks.

**Timing with bundled plugins enabled.** Twelve pairs alternated the reservation prototype and the final development build. Each trial used 64 keys in a 1 MiB plain text file at 96 × 26 and checked the saved bytes. Language servers and providers were off. A Debian guest was running. The timer measured terminal output and excluded display time.

| Metric | Prototype median | Final median | Median change within each pair |
| --- | ---: | ---: | ---: |
| Startup | 9.05 ms | 9.765 ms | +0.515 ms |
| Typing p50 | 0.107 ms | 0.119 ms | +0.017 ms |
| Typing p95 | 0.160 ms | 0.196 ms | +0.026 ms |

The frozen Apple Silicon archive at `b72ca36` passed 461 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite had 427 passes and two skips. The AppKit build passed strict signature verification. The benchmark completed 100,000 moves and redraws in 1,972 ms.

The Windows x64 terminal and desktop cross-builds (digest prefixes `ef382944` and `11ea8258`) passed under Wine 8. Checks included writing from a private console, session ownership, desktop input, undo and project tree capture.

The Debian x86-64 guest at `b72ca36` passed 460 tests per runtime configuration and 22 keyboard cases. The process suite had 428 passes and one skip. The export and package verified, and all 63 terminal replays passed before and after installation.

### Checking plugin prerelease versions

At `b7cd4f2`, the [version check](../services/semver.k1) compares the major, minor and patch numbers together. A [small reproducer](../meta/k1_wishlist.md#language-gaps) shows why K1 first binds both arrays to local variables. On Apple Silicon, K1 v2026.12.02 accepted a comparison using spans taken directly from array parameters, then panicked during code generation.

Using local variables worked in both optimized and sanitized builds. Each matched all 10,788 reference results from Rust Red’s `semver` library. All 179 plugin manifest screens and 256 dependency screens also matched.

### Which settings Lua plugins can read

At `c442c48`, [Lua configuration reads](../services/plugin-config.k1) expose the same 14 public fields as Rust Red. A plugin must ask for `file_workspace` by name to get the active file’s workspace. An empty key and private settings such as `plugin_permissions`, `lsp` and `agent` return `null`.

The [configuration comparison](../tests/parity/plugin_config.py) matched replies and styled screens for all 14 histories. Two offline trials, automatic reopen and `--resume` also matched. The driver verified the executable and log paths before comparing the other fields.

Opening another file preserved the launch count. The reply reflected `:set rnu` and `:set nornu`, while previewing a theme left the saved theme unchanged. The tests at `c442c48` disabled the bundled symbol listener to isolate callback order. The [later comparison](#ordering-lua-requests-across-workers) kept it enabled.

Before the final whitespace change, the Mac development run passed 82 sanitizer checks and 94 process tests with two skips. Ten additional checks covered settings inspection. The 26 comparison groups included 256 dependency screens, 48 workspace screens with 12 replies and 26 shutdown records. The final compiler check passed.

The frozen Apple Silicon archive at `c442c48` passed 459 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite had 427 passes and two platform skips. The signed AppKit build and benchmarks passed.

The benchmark completed 100,000 moves and redraws in 2,100 ms, using 70,336 bytes of scratch space and retaining 3,641 bytes. With a guest running, a 64-key sample on a 10 MiB file measured median and 95th percentile times of 0.094 and 0.139 ms at 80 × 24, and 0.143 and 0.203 ms at 160 × 50. These measure time to terminal output and exclude physical display time.

**Debian retry at `c442c48`.** The first guest run passed 458 ordinary and 458 optimized tests and 63 replays. The process suite had 427 passes, one skip and one failure. After accepting a Copilot suggestion, the test read a pending repaint before Escape took effect. It sent `:wq` while still in Insert mode. The screen showed `nextwq` and the original CRLF bytes on disk remained intact.

Holding that repaint reproduced the failure four times on Debian and three times on a Mac development build. At `33c2458`, five [Copilot tests](../tests/copilot_test.py) began waiting for Normal mode before saving. The frozen Mac binary passed eight forced trials and all 14 Copilot tests. The same Debian binary (digest prefix `95bd1362`) passed eight forced and eight ordinary trials with exact file bytes.

The full Debian rerun used that same binary, verified against the export, with only `tests/copilot_test.py` from `33c2458`. The process suite took 278.631 seconds, with 428 passes and one skip. All 458 sanitizer checks, the package checksum and 63 terminal replays both before and after installation passed.

### Saving Lua plugin state on exit

At `a4f0a0c`, active workers run [`before_exit` hooks](../services/plugin-exit.k1) in order by configured plugin name. Each plugin writes to its own storage. K1 checkpoints the session and then deactivates the workers. All workers share a 750 ms deadline for each phase. A [protocol test](../tests/plugin-exit.k1) confirmed that a worker still deactivated after a hook failed and that a late write could not replace the saved value.

The [storage comparison](../tests/parity/plugin_exit.py) matched 26 final results, including 23 standalone runs and three session stop or detach cases. These covered hooks that crashed, blocked or suspended. The driver checked each snapshot timestamp against that run’s clock and compared the remaining fields. Fourteen immediate-quit checks ran before the final cleanup. The Mac development build passed 37 comparison groups, 77 sanitizer checks and 98 process tests, with two skips.

**Initial exit status comparison.** In three trials with `--attach` and `:wq`, both editors saved the same 17 bytes. Rust reported `Broken pipe` and exited with status 1. K1 received a stop acknowledgement and exited with status 0. The [expanded checks](#confirming-a-session-close-after-saving) also covered a dropped connection.

### Keeping split windows on the same text after a reload

All five early Vim split tests scrolled differently. Rewriting 120 rows moved the other pane from line 56 to line 120. At `901c39b`, the focused pane keeps its row and grapheme column when possible. Other panes follow surviving text. For a dense rewrite with the same number of lines, K1 compares the affected rows when a character comparison would exceed its budget.

The [14 split histories](../tests/parity/split_reload.py) matched 116 screens exactly and all 28 saves after deletion and undo. Three additional screens checked [Rust #535](https://github.com/codersauce/red/issues/535) separately. Rust highlighted `e`, `o` and `👩‍💻` in the plain text, tab and emoji cases. K1 highlighted `l`, `g` and `o`, the characters that `x` actually deleted in both editors. The `--strict` comparison reports all three differences.

The expanded file and window tests matched 460 screens, 962 callbacks and ten saves. These totals include 52 new screens, 49 callbacks and six saves. The language server comparison matched 877 screens, 160 requests and 68 saves, with six cursor corrections checked separately.

The frozen Apple Silicon archive passed 457 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite had 427 passes and two skips. The desktop build and benchmarks passed. Both Windows x64 binaries passed cross-build and executable format checks.

The frozen `901c39b` build under Debian x86-64 in QEMU passed 456 tests per runtime configuration and 22 keyboard cases. The process suite had 428 passes and one skip. The guest binary matched the export (SHA-256 prefix `174f5dfd`). The package checksum and all 63 terminal replays before and after installation passed.

Wine 8 tested the original Windows terminal and desktop builds. Checks passed for files, private state, plugin workers, console input, writes and exit, Lua file operations, authenticated session startup and shutdown, desktop editing, undo and project tree capture.

### Reporting window and viewport changes to Lua

At `98c4149`, [window notifications](../services/plugin-events.k1) report which action changed the layout, focus or visible rows. For an Ex command, plugins receive both the inner actions and the enclosing command. The [file and window comparison](../tests/parity/file_events.py) matched 408 screens, 913 ordered event payloads and four saves, including the earlier file cases. The focused run passed 140 sanitizer checks and 100 process tests, with one skip.

The broader run passed 71 of 74 groups. Two invocations passed unsupported arguments to the Helix reload driver. A Rust Find Files check timed out. All 14 focused groups passed on the same revision after running the reload driver as a whole and repeating all Lua navigation groups. No assertions changed. The rerun matched 126 navigation screens, 39 histories, five list replies, 32 reload screens and ten saves.

The frozen Apple Silicon archive passed 456 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite had 427 passes and two skips. Desktop verification and benchmarks passed. GTK under Xvfb passed its smoke test with a 1080 × 655 capture. The extracted application passed SHA-256 verification (digest prefix `ce1f097b`).

### Delivering each edit to Lua and undoing a whole insertion

In a 300-character typing burst, Lua initially received 132 changes. A 256-byte buffer limit split the insertion and undo reached revision 302. At `24b302f`, K1 grows the buffer as needed. Lua saw all 300 changes in order, and one undo restored the original text at revision 301.

Vim now keeps the cursor’s row and grapheme column across a reload and redo when the new text allows it. The [file event comparison](../tests/parity/file_events.py) matched 144 screens, 430 events and four saves. A [queue test](../tests/plugin-changes.k1) held the worker busy while K1 queued 512 edits in eight packets. Every edit retained its revision and cursor column. The run passed 140 sanitizer tests, 78 process tests and 26 lifetime and queue checks.

**Typing with plugins enabled.** Five alternating trials before and after `24b302f` used a 1 MiB text file on Mac with `barbecue`, `indent_guides` and `inlay_hints` enabled. Each trial sent 64 keys and checked the saved bytes. The median of the per-run medians went from 0.110 to 0.106 ms at 80 × 24 and from 0.146 to 0.147 ms at 160 × 50. A Debian guest was running. These times end at terminal output and exclude display time.

The [Helix reload test](../tests/parity/helix_reload.py) initially expected a final LF where Rust had preserved CRLF. At `c372bfd`, the test keeps the original line endings in its final byte check. All 32 screens and ten saves matched.

### Sharing Lua dialog and watch IDs across workers

At `409ab7b`, two live Lua workers shared one sequence for pickers, confirmations and directory watches. Input fields used a separate sequence. All ten IDs matched, including watches `-5` and `-6`, picker `7` and watch `-8`. Closing a watch releases its listener.

The [watch comparison](../tests/parity/plugin_watches.py) matched 85 screens and 26 records, including rejection of an offline subscription. The [process stream comparison](../tests/parity/plugin_streams.py) matched 22 screens, 316 live events and one offline fixture. The run covered 63 comparison groups and passed 120 sanitizer tests and 85 process tests, with two skips. Eleven final checks included reserving an ID during activation.

### Reloading plugins that depend on each other

At `d0ae8a7`, K1 [starts each dependency](../services/plugin-dependencies.k1) before the plugins that need it. When a script changes, the editor uses the last accepted dependencies to decide which plugins to restart. If a replacement fails, it restores the previous declarations.

The [comparison](../tests/parity/plugin_dependencies.py) registered three plugins in reverse order. It checked status, command results and the scripts and package files after each change. Cases included missing dependencies, cycles, incompatible versions and recovery after a broken edit.

Initially 58 of 128 screens matched across 12 histories. Before the cycle handling cleanup, 127 matched. After the driver waited for each command’s reply, all 256 screens matched across 24 histories. The [lifetime test](../tests/plugin-metadata.k1) alternated accepting and rejecting 64 replacements, then released a pending one and verified that the live allocation count returned to its starting value.

The focused run passed 119 sanitizer checks and 109 process tests, with one filesystem skip. The 51 comparison groups included the earlier Lua reload cases. Four wide error previews still differed in the host tracebacks.

The frozen Apple Silicon archive at `d0ae8a7` passed 454 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite had 427 passes and two skips. The desktop build and benchmarks passed.

**Debian filesystem timing.** At `d0ae8a7`, the Debian x86-64 guest stopped at 452 of 453 ordinary tests. In 43 of 48 instrumented trials, the first two metadata writes had the same inode, timestamps and 96-byte length. Vim repeat counts of zero and one both meant one space. The watcher could not distinguish the two writes using that metadata.

At `573863d`, only the test changed to give all 48 replacements distinct lengths. Both focused tests passed in the guest. The editor binaries from the two runs were byte-identical (SHA-256 prefix `809e312e`).

The full Debian retry under QEMU passed 453 tests per runtime configuration, 22 keyboard cases and 428 process tests, with one Mac-specific skip. Package verification passed, along with all 63 terminal replays before and after installation.

### Starting a plugin on its first command or event

At `c2da8ff`, a local Lua plugin can start when a user types a command or an event such as cursor movement occurs. A declared command can start the plugin before the command appears in the palette or Tab completion. The editor watches `red-plugin.toml` and adjacent `package.json` files for changes.

The [manifest comparison](../tests/parity/plugin_manifests.py) went from eight matching checkpoints out of 42 to all 42. The expanded comparison matched 179 styled screens, including 84 in six first-use cases and 11 notice screens. The focused runs passed 115 sanitizer checks and 87 process tests, plus eight checks covering 48 resets. After `34a9394` shared command titles between the palette and shortcut help, five sanitizer checks passed and 42 first-use screens matched again.

At `437a427`, all 10,788 [version comparisons](../tests/plugin-versions.k1) under the sanitizer agreed with Rust Red’s locked `semver` 1.0.28 library. These checked API version ranges, prereleases and malformed input. The focused run passed 53 sanitizer checks and 96 process tests.

Since `4753698`, plugins can supply `:help` and `:h` by default. Set `k1_help_commands = true` to use the K1 guide. The new checks matched 18 screens and two callbacks.

### Reloading Lua plugins and opening errors at their source

At `3990594`, editing a local Lua plugin or one of its imports starts a replacement worker. The [activation code](../services/plugin-activation.k1) keeps the old worker available until the replacement starts and accepts its state. If that fails, the editor discards the replacement’s pending actions. The focused run passed 117 sanitizer checks and 98 process tests, with two platform skips.

After the final changes to cancel stale callbacks and reorganize the files, the integrated run passed all 65 comparison groups with the traceback exception below. The [35 reload histories](../tests/parity/plugin_reload.py) again matched 148 screens and 86 saved snapshots. They checked commands, timers, file creation and picker callbacks after successful and rejected reloads. Another 133 status screens, 68 command screens with four replies, 163 dialog screens with 40 replies, 17 live timer screens and 42 offline timer transcripts matched.

The [failure comparison](../tests/parity/plugin_failures.py) opened the correct source line from `:plugin-status` in all 11 cases. **42 of 46 screens matched exactly.** Four wide previews showed different host stack frames for a command error or a missing module. The plugin source locations and surrounding styled cells matched. The `--strict` comparison still fails.

The frozen Apple Silicon archive at `3990594` passed 449 tests in each runtime configuration, 22 keyboard protocol cases and 63 terminal replays. Of 428 process tests, 426 passed and two were skipped. Desktop verification and benchmarks passed. The Windows x64 terminal and desktop builds passed resource and import checks at this revision.

The Debian x86-64 guest at `3990594` (binary digest prefix `7b489fa9`) passed 448 tests per runtime configuration, 22 keyboard cases and 427 process tests, with one Mac-specific skip. The package verified and all 63 terminal replays passed before and after installation.

Wine 8 exercised the same Windows builds. Checks passed for files, private state, Lua, console input, workers, authenticated session ownership, desktop input, undo and project tree capture.

The [field log](../meta/k1_fieldlog) explains why the loader sends each file stamp as JSON text. K1 reads the fields as integers without passing them through Lua numbers.

**Unicode test data.** In K1 v2026.12.02 the literal `"\u{a0}"` produced six bytes starting with a backslash. Writing the Unicode code point directly produced the intended two-byte nonbreaking space. The [word object test](../tests/editor.k1) checks the length before editing.

### Vim notices during unfinished commands

At `e1b524d`, a Normal-mode notice stays visible while the user enters a count or a key sequence, or presses an unbound key. The next action clears it. This fixed 16 differences in 29 new screens.

The development build also contained Lua changes in progress. It matched all 68 [command screens](../tests/parity/plugin_commands.py) and four stored replies, 22 Vim and Helix notice screens, 1,263 per-key states and 365 Vim text object screens with 110 saves.

### Lua highlighting across themes

At `41fefe6`, the [highlight importer](../tools/highlights.py) uses the query from `tree-sitter-lua` 0.5.0. The renderer resolves nested scope names against the active theme, falls back when styles are missing and supports the query’s `any-of?` conditions.

Initially five of 38 Lua screens matched. The final [source comparison](../tests/parity/syntax_views.py) matched all 426 styled screens, including all 38 Lua screens. They covered calls, keywords, table literals, incomplete code and overlapping captures across three themes. Nineteen focused sanitizer checks passed. The Apple Silicon development build also contained diagnostic changes in progress.

The frozen `41fefe6` archive passed 445 tests in each of the ordinary, optimized and sanitized builds under Debian x86-64 in QEMU. It passed 22 keyboard cases and 426 process tests, with one Mac-only skip. The package verified and all 63 terminal replays passed before and after installation.

GTK under Xvfb passed input, clipboard, save, undo, resize and project tree checks with a 1080 × 655 capture. The package checksum matched and the extracted desktop executable was byte-identical to the tested build.

### Plugin status and startup

At `6517dcf`, `:plugin-status` uses the same registrations as commands, key hints and completion. Persistent window features start immediately. Other workers start when a command or event needs them. An active command can therefore appear before its worker starts.

An experiment that started every bundled worker at launch failed seven of 427 process tests, including rapid file-tree input. All seven passed three times each on the first build that registered commands separately from starting their workers.

The final focused run matched 133 [plugin status screens](../tests/parity/plugin_status.py), 122 configuration screens and 39 plugin command screens with four stored replies. It passed 106 sanitizer checks and 138 process tests.

Before the last cleanup of the plugin state enum, 31 comparison groups passed. They included 379 Buffers screens, 69 histories and eight saves, 289 theme screens and configuration states with 18 updates, 144 command screens and 57 keymap screens including 40 styled popups.

**Full Mac run.** Two palette tests failed at `6517dcf`. An editor with no running workers listed only 109 of 145 commands. At `48e6f6e`, the [shared lookup](../services/plugin-editor.k1) reads the configured catalog even when no plugin is running. Both original tests passed unchanged.

The fresh Apple Silicon archive at `48e6f6e` passed 445 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 104.514 seconds, with 425 passes and two skips. The desktop build, benchmarks and Windows x64 cross-build passed. Wine checked private files and state, workers, console input and saves, Lua file operations, session ownership, desktop editing, undo and project tree capture.

### Lua timers and plugin command names

At `5629d9e`, each plugin worker owns its timers. Cancelling one timer preserves the order of the others. Starting a replacement Git status request stops the previous child process. The [offline comparison](../tests/parity/lua_timers.py) matched 42 `plugin try` transcripts. The [live comparison](../tests/parity/lua_timer_live.py) matched 17 event histories and styled screens, including a burst of 160 callbacks and a case with 80 cancellations.

The [lifetime checks](../tests/plugin-timers.k1) repeated 160 callbacks across 32 cycles. Git status matched 24 screens and 21 replies, and plugin dialogs matched 163 screens and 40 replies. The focused run passed 65 sanitizer checks and 60 process tests with two skips.

At `e2c1727`, Lua plugins can define their own commands named `:Plugins`, `:PluginLoad`, `:PluginUnload` and `:RpcLoad`. Set `k1_plugin_commands = true` to enable K1’s versions. Before the final configuration schema formatting change, the [command comparison](../tests/parity/plugin_commands.py) matched 39 screens and four Lua overrides. Afterward, 81 sanitizer checks and 137 process tests passed, with two skips.

The full Apple Silicon archive at `e2c1727` passed 443 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 113.070 seconds, with 425 passes and two skips. The desktop build and benchmarks passed.

**Debian retry at `e2c1727`.** The first process run had 425 passes, one skip and one plugin reload failure. A forced resize put the next command into the still-open filter as `exampleExampleCommand` in both attempts on Mac and both in the guest. At `7f253b9`, the [test](../tests/plugin_test.py) checks the exact title and waits for the picker to close.

The updated check passed 16 times on the original Mac build and 12 on a newer build. The same Debian binary (digest prefix `d0fe7e1e`) passed 12 forced and eight ordinary retries. The full rerun took 273.590 seconds, with 426 process passes and one skip. All 442 sanitizer checks, package verification, the installed self-check and 63 terminal replays before and after installation passed.

### Rectangular edits and Unicode case changes

At `bae52e8`, Vim block Insert and Change skip short lines that end before the left edge. Append pads those lines. Copy and paste preserve spaces beyond the line ends. The first comparison found differences in 12 of 48 cases. After the fix, all 430 frames and 96 saves matched. The focused run passed 41 sanitizer checks and 23 process tests.

The Mac development build at `baaaaa1` applied case changes and replacements to complete graphemes. The initial transformation check found 30 differences in 56 cases. The expanded runs matched the following results against Rust Red.

| Workflow | Cases | Styled screens | Exact saves including undo |
| --- | ---: | ---: | ---: |
| [Word objects](../tests/parity/vim_objects.py) | 55 | 365 | 110 |
| [Rectangular selections](../tests/parity/vim_blocks.py) | 51 | 452 | 102 |
| [Case changes and replacements](../tests/parity/vim_transform.py), including six Helix cases | 98 | 676 | 196 |
| **Total** | **204** | **1,493** | **408** |

The bundled utf8proc data differed from Rust’s Unicode 17 case tables on 143 mappings. With the [K1 corrections](../services/case-data.k1), uppercase, lowercase and toggle output matched byte for byte for all 1,112,064 Unicode scalars. Rectangles crossing tabs or wide source characters still need separate checks.

**Large selections.** Local edits no longer inherit the language server’s 10,000-edit limit. Changes and undo matched the expected bytes at 9,999, 10,001 and 12,001 rows. The [server limit](../tests/unicode-case.k1) remains in place. The focused run passed 1,263 per-key comparisons, 76 sanitizer checks and 79 process tests. Pointer comparisons matched 274 screens and 121 saves.

The Windows x64 build at `bae52e8` passed under Wine 8. The checks covered private files and state, workers, console input and saving, Lua file operations, authenticated sessions, desktop input, undo and a project tree capture.

**Apple Silicon at `baaaaa1`.** The frozen archive passed 441 tests per build mode, 22 keyboard cases and 63 terminal replays. The process suite took 107.755 seconds, with 422 passes and two skips. The desktop build and benchmarks passed.

**Debian at `bae52e8`.** The first process run had 422 passes, one skip and one guided-tour failure. The [test](../tests/first_run_test.py) accepted `work untouched` while waiting for `untouched`. At `5adf47e`, the driver waits for the exact restored row and checks that the modified marker is gone.

Forcing a resize before undo reproduced the stale frame three times on Mac. The revised test passed 20 repeats and all 11 first-run checks. On the unchanged Debian binary (digest prefix `f855f480`), three failures showed the correct text one frame later. The new driver passed 12 trials including nine forced resizes, then eight more retries.

The full Debian rerun used the same binary with only the `5adf47e` test update. The process suite took 264.778 seconds, with 423 passes and one skip. All 436 sanitizer tests passed. The package checksum matched and the installed self-check passed. The build and installed terminal each passed 63 replays.

### Reading text and selections from Lua

At `66f926e`, `ctx.buffers.text` uses zero-based line numbers, includes the starting line, excludes the ending line and preserves line endings. For example, `ctx.buffers.text(1, 3)` reads the second and third lines. `ctx.editor.selection()` reports inclusive endpoints in grapheme columns or JSON `null` when there is no selection.

The Mac development build combined `66f926e` with `8d53d5e`. Its 38 [Lua read workflows](../tests/parity/lua_reads.py) matched 181 styled screens, 68 live replies and 11 offline fixtures. Eight display differences remained at this revision. Two views contained a bare carriage return or Unicode separator, later covered by the [shared line index](#editing-the-last-visible-character). Six involved Visual Block highlighting.

Two pinned Rust tests and 19 sanitizer checks passed, including 80 edit, undo and redo sequences and a file with 65,536 carriage returns. All 74 regression groups passed, including 588 coordinate replies. The existing control-byte display and cursor exceptions remained separate checks.

The frozen Apple Silicon archive at `66f926e` passed 436 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 103.586 seconds, with 422 passes and two skips. The desktop build and benchmark passed. Under load, 100,000 redraws took 2,718 ms.

### Vim word edits and window-local columns

At `8d53d5e`, counted word edits respect indentation and Unicode word boundaries. Each window remembers its own column after `$` or End. Visual `o` and `O` are unbound by default. Set `vim_visual_swap = true` to enable `o` for swapping the cursor and anchor. Helix returns to Select mode after an Ex command.

Initially 23 of 33 [Vim workflows](../tests/parity/vim_objects.py) differed. All 47 expanded workflows then matched on 316 styled screens and 94 saves, including undo. The rerun matched 441 scrolling screens and 22 saves, 436 Helix views and 254 long-line screens with 26 saves. Seven viewport and nine wheel corrections were checked separately.

After the new test fixtures were corrected to use Unicode scalars, 65 sanitizer checks and 41 process tests passed.

### Lua return values and plugin test memory

At `c575c49`, Lua helpers preserve the number of returned values. The [Mac development comparison](../tests/parity/lua_values.py) went from 12 matches in 17 cases to all 19 expanded cases, checking offline replies, stored values and styled screens. All 406 [plugin author checks](../tests/parity/plugin_author.py) matched, including 24 cases comparing `check`, `test` and `try`.

Each test can yield up to 63 fixtures and use its 64th resume to return. The [limit check](../tests/catalog_test.py) ran two tests with 63 fixtures each and verified that a 64th fixture in one test was rejected. K1 now releases editor scratch storage between fixture runs.

Three runs of each development build on the same Mac measured peak resident memory for 126 small fixtures through `plugin test`. The median fell from 17,694,720 bytes to 7,421,952 bytes. The focused run also passed 51 comparison groups, 28 sanitizer checks and 78 process tests with two skips.

The frozen Apple Silicon archive at `c575c49` passed 427 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 101.798 seconds, with 422 passes and two skips. Desktop signing and benchmarks passed.

The Debian x86-64 guest at `c575c49` (binary digest prefix `a736a4db`) passed 426 tests per configuration and 22 keyboard cases. The process suite took 276.366 seconds, with 423 passes and one skip. The archive checksum and installed self-check passed. Both the build and installed terminal passed all 63 replays.

### Inlay hints and files without a syntax provider

At `608b9b9`, the bundled plugin displays type hints at line ends. To show parameter names, set `parameter_hints = true` under `[plugin_config.inlay_hints]`. Hints stay out of saved text. Rendering a hint never executes a command or applies an edit contained in its metadata.

The Mac development build matched 55 screens, 31 callbacks and 40 language-server requests across 35 [local fixture cases](../tests/parity/inlay_hints.py), including 512 hints and outdated replies. A separate timed case checked the 30-second deadline and matched one additional screen, callback and request.

With [Apple clangd 21.0.0](../tests/parity/clang_inlay.py), both default asynchronous mode and `--sync` matched all 13 screens and four saves each. The test changed a call from two arguments to one and checked formatting and undo. The focused run passed 36 sanitizer checks, 113 process tests and 32 cleanup cycles.

**Files without a syntax provider.** At `ed33c26`, files keep their language services but display plain text by default. Set `k1_lexical_highlighting = true` for K1’s extra keyword and string colors. The first 40 C, header and C++ screens differed from Rust. The integrated development build matched all 388 [syntax screens](../tests/parity/syntax_views.py), including 140 new cases. The checks also covered trusted grammars.

The frozen Apple Silicon archive at `608b9b9` passed 427 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 105.996 seconds, with 420 passes and two skips. Desktop signature verification and benchmarks passed.

The Debian x86-64 guest at `608b9b9` (binary digest prefix `431e8e33`) passed 426 tests per runtime configuration and 22 keyboard cases. The process suite took 282.492 seconds, with 421 passes and one skip. Package checksum verification, the installed self-check and all 63 replays before and after installation passed.

### Lua decorations and inline Markdown

At `007eff4`, plugins can anchor decorations at a column, at the end of a line or against the right edge. The Apple Silicon development comparison moved from 15 to all 71 matching [mark replies](../tests/parity/lua_mark_args.py), including 55 rejections. The first 155 [decoration screens](../tests/parity/lua_decorations.py) improved from 47 matches to 148. The expanded run matched all 173 across 38 workflows, plus 103 gutter screens.

The [inline Markdown check](../tests/parity/markdown_inline.py) improved from zero matches to 42 across six themes. The broader sweep went from 108 to all 134 bundled themes, covering 268 active and inactive views. This comparison covers bold, italics, links and inline code. [Language-server inlay hints](#inlay-hints-and-files-without-a-syntax-provider) have their own comparison.

All 44 final comparison groups passed, including 87 window-bar screens, 248 syntax screens, 42 diagnostic screens, 17 Markdown block screens and 255 Lua theme replies. The [lifetime check](../tests/plugin-gutter.k1) replaced decorations 48 times. The 42 focused sanitizer checks and 98 process tests ran before the final theme styling cleanup.

The frozen Apple Silicon archive at `007eff4` passed 425 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 108.721 seconds, with 418 passes and two skips. Desktop signing and benchmarks passed.

### Gutter signs and jumps to the top of a wrapped file

At `7c0bcfa`, K1 resolves signs by line and priority. When a plugin gives two signs equal priority in the same namespace, the first wins. The [Mac comparison](../tests/parity/lua_gutter.py) improved from 26 to 91 and then all 93 original grids. Ten more screens with two plugins also matched, bringing the total to 103 across 26 cases. The [lifetime test](../tests/plugin-gutter.k1) replaced 400 indexed positions across two buffers 48 times.

The editor keeps the destination visible after `gg` and preserves the grapheme column for a custom `MoveToTop` binding. The four new [jump cases](../tests/parity/scrolling.py) improved from 14 of 18 matching frames and six of eight saves to all 18 frames and eight saves. One mapped `Ctrl-X` to jump from column 43 on a wrapped line.

The integrated run matched 441 scrolling screens and 22 saves, 42 diagnostic screens, and 58 Git hunk screens with their index checks and two saves. Long-line tests matched 254 screens and 26 saves, with seven Vim and nine Helix corrections checked separately. Forty-seven sanitizer checks and 78 process tests passed.

At `7c0bcfa`, Debian x86-64 under QEMU passed 422 tests per runtime configuration and 22 keyboard cases. The process suite took 283.727 seconds, with 419 passes and one skip. The package checksum and self-check passed. The build and the installed terminal each passed all 63 replays.

### Reviewing a generated Git commit message

At `c1a234a`, press `c` in the bundled Git dashboard. **Write message** opens a local draft. **Generate message** sends the branch name, staged diff and up to 20 recent commit messages to the configured Codex provider by default. Review the staged diff for secrets first. Set `history_count = 0` under `[plugin_config.git.commit_generation]` to omit history.

The provider uses a separate read-only thread with tools disabled. Review the returned draft, then use `:w` to commit or `:q` to cancel. The [comparison](../tests/parity/git_generation.py) used disposable local repositories and a simulated provider. Live accounts and third-party plugin access remained outside this trial. The [later Lua comparison](#generating-commit-messages-from-an-enabled-lua-plugin) included a separate plugin.

The first K1 attempt returned an error and a blank draft. A later run matched 95 of 96 screens. Both editors shared the Git plugin’s color state between staged and unstaged changes. Twelve trials controlling the order of the two replies matched.

The final Apple Silicon development run matched 102 styled screens, 162 provider records and three local commit IDs in 23 cases. A separate 45-second timeout trial matched four screens and nine records. The driver fixed Git timestamps, ignored connection-local request IDs and verified each reported client version against its own executable.

The rerun matched 119 manual commit screens and 273 Agent tool replies with 18 final screens. Startup policy, model and lifecycle checks passed, along with 45 sanitizer checks and 67 process tests. The [ownership checks](../tests/agent-commit.k1) exercised 32 concurrent draft cycles and interruption during a plugin reload.

**Snapshot test correction.** On the first Mac archive run at `c1a234a`, 421 of 422 checks passed. The privacy test mistook the word `draft` in the working directory for leaked buffer text. The same executable passed all 422 checks in the primary checkout. At `4ec2ffd`, only the [test](../tests/plugin-state.k1) changed. It checks the directory separately and looks for distinct text from each buffer.

The fresh Apple Silicon archive passed all 422 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 105.471 seconds, with 418 passes and two skips. Desktop signing and benchmarks passed. At `c1a234a`, the Windows x64 executables passed static checks and Wine 8 smoke tests covering private state, files, self-check, plugins, console input, Lua file operations, session startup and shutdown, desktop input, undo and an inspected tree capture.

### Returning Lua prompt replies to the plugin that opened them

At `2d82cf3`, submitting or cancelling a composer sends the reply to the original Lua worker. A second listener did not receive the draft. In the [history check](../tests/parity/lua_composer.py), clearing the reserved picker ID `802` preserved the previous query for `301`. Numeric pickers and composers also matched Rust Red’s rejection behavior outside a live editor.

None of 18 initial workflows matched completely. After the opening, rendering and ownership fixes, 19 matched. Three of six added ID cases then exposed routing differences. The final Mac development build matched all 25 workflows, 109 styled screens, 26 replies and 25 history checks. The [worker test](../tests/plugin-dialog.k1) repeated replacement 32 times.

All 50 paired groups passed, including 219 picker screens with 4,454 callbacks, 163 dialog screens with 40 replies, 88 Agent draft screens and 77 Follow screens. The build check, self-check, 48 focused sanitizer checks and 90 process tests passed.

At `2d82cf3`, the frozen Apple Silicon archive passed 417 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 107.622 seconds, with 418 passes and two skips. Desktop signature verification and the 100,000-event benchmark passed.

### Checking the full source before truncating Agent context

At `3e79ea7`, a local Lua plugin can read filtered context with `ctx.agent.context()`. K1 checks the entire selected source for a NUL byte before applying the 40,000-scalar limit. A NUL beyond the limit still causes omission. In a block selection, only the selected columns count. For omitted content, local plugins retain the filename they can already see. The [provider payload](../services/agent-context.k1) uses a null file label.

The [local comparison](../tests/parity/lua_context.py) started no provider. All 34 Lua replies and 33 of 34 styled screens matched. Rust hid the NUL byte where K1 showed a dot. The [later marker check](#seeing-which-control-byte-an-edit-will-change) verified this row separately. The replies also included two diagnostics that began on lines 5 and 29 but extended into the excerpt on lines 30–110. The run matched 42 diagnostic screens and 12 event histories and passed 84 sanitizer checks and 59 process tests.

**Platform checks at `3e79ea7`.** The Apple Silicon archive passed 416 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 117.087 seconds, with 418 passes and two skips. Desktop signature verification and benchmarks passed.

The GTK app passed under Xvfb before and after package extraction. The screenshot was inspected, the checksum matched and both executables were identical (digest prefix `d7971ac9`). The Windows x64 console and desktop builds passed under Wine 8, including file, Lua, console, session owner, desktop input and capture checks.

**Debian at `3e79ea7`.** The ordinary and optimized builds each passed 415 tests and all 63 terminal replays passed. The first process run had 418 passes, one skip and one timeout on quit after a tree drag. The unchanged guest binary (digest prefix `e677c6d0fe6b`) passed 20 isolated retries. Queuing a resize reproduced the timeout in Visual mode on both Mac and Debian.

At `828e782`, only the [test](../tests/workspace_test.py) changed. It waits for Normal mode before sending `:qa!`. All 20 forced retries passed on each platform, along with 20 additional ordinary retries in the guest.

The full Debian rerun on the unchanged `3e79ea7` binary recorded 419 process passes and one skip in 269.146 seconds. All 415 sanitized tests passed. The package checksum matched, the installed self-check passed and the build and installed terminal each passed 63 replays.

### Keeping the edit target visible on long wrapped lines

At `817d914`, the [long-line comparison](../tests/parity/long_lines.py) expanded from 35 matching screens out of 152 and six of eight saves to 40 cases with 254 identical screens and 26 matching saves. Sixteen additional frames checked deliberate display corrections separately.

- **Seven Vim frames.** After `2G$` on a 36,000-column line, Rust Red could show an earlier row while `x` deleted the final `Z`. K1 showed the target. The driver approached the same byte from below in Rust with `G0kgkg$` and compared the full revealed grid, including the state after undo.
- **Nine Helix frames.** The [wheel correction](#where-helix-edits-after-wheel-scrolling) kept the displayed selection consistent with replacement and insertion at byte offset 92.

The 79 development groups passed, including 423 Vim scrolling screens, 436 Helix screens, 109 drag screens and 119 Git commit screens. The long-line rerun preceded the later diagnostic end-line change.

### Plugin author commands and API examples

The first literal comparison matched 61 of 82 commands. Ten differences came from examples and usage text naming the installed executable. The [driver](../tests/parity/plugin_author.py) now accounts for that name and temporary paths, then compares standard output, standard error, exit status and generated files. Project files must match byte for byte.

The expanded suite went from 77 of 110 matches to 91 at `385a08e`, then 117 of 121. At `d2fd367`, all 124 author commands matched. A separate sweep matched all 258 API symbol and event descriptions. Thirty-five sanitizer checks passed. The process run had 38 passes and one skip.

In a separate Agent rerun, all 52 replies and three of four final screens matched. The plugin command case repeatedly differed on the elapsed-time label (`Worked for 1s` and `Worked for <1s`).

### Timing 17 Agent plugin calls

At `f564f53`, the editor immediately resumes partial provider writes and checks workers while their pipes are active. It waits 1 ms between polls during provider activity or tool startup. The [local fixture](../tests/parity/agent_tools.py) measured from receipt of `turn/start` to sending `turn/completed`. The `--timings` option excludes startup and rendering.

| Optimized build | Median for 17 calls, five interleaved runs per build |
| --- | ---: |
| K1 development build equivalent to `d2fd367` | 1,685.1 ms |
| Rust Red `705bf1bd` | 215.7 ms |
| K1 `f564f53` | 160.0 ms |

An intermediate build measured 139.1 ms and matched all 273 replies and 18 final screens. Five of 57 conversation tests still timed out because very fast turns lost their elapsed-time labels. The final build passed 20 retries, 46 sanitizer checks and 57 process tests. All 273 replies and 18 final screens matched again, including the durations shown to the user.

At `f564f53`, Debian x86-64 under QEMU passed 412 runtime tests per build mode and 22 keyboard cases. The process suite took 272.906 seconds, with 419 passes and one skip. Package checks and export digest verification (prefix `3c22292d`) passed. The build and installed terminal each passed all 63 replays.

### Lua event recorders and command arguments

At `f281c6d`, the [event recorder comparison](../tests/parity/lua_records.py) improved from five matching screens out of 22 to all 22. It checked the messages shown for cursor movement, mode changes and searches. For eight offline rejections, both editors returned the same JSON, standard error and exit code. The run passed 20 comparison groups, 33 sanitizer checks and 36 process tests.

At `385a08e`, K1 validates Lua command arguments before dispatch from the editor, test fixtures or the Agent. The [live comparison](../tests/parity/lua_arguments.py) improved from 13 of 25 matching screens to all 25. It checked duplicate, missing and mistyped arguments and the next valid command after rejection.

All 36 comparison groups and 41 sanitizer checks passed at `385a08e`. Of 54 process tests, 53 passed and one was skipped. The Windows x64 build passed under Wine 8, including file, Lua, private console, authenticated session and desktop capture checks. Both milestones repeated the 13 bundled scenarios and 39 plugin tests in each editor.

### Lua picker selections, previews and callbacks

In the initial 28 cases, 72 of 96 screens and four callback histories matched. At `f43ae11`, the [expanded comparison](../tests/parity/lua_picker.py) matched all 201 styled screens and 143 callbacks across 56 cases. One picker selected row 601 from 610 items. Other cases checked icons, clipped and filtered paths, supplied previews, marks and delivery of numeric events to the plugin that opened the picker.

The focused run passed 22 sanitizer checks, including 32 [preview replacements](../tests/plugin-dialog.k1). Of 48 process tests, 47 passed and one was skipped. All 74 regression groups matched, including Buffers, project search, symbols, Git commits, dialogs, themes and configuration screens.

The frozen Apple Silicon archive passed 411 runtime tests per mode, 22 keyboard cases and 63 terminal replays. Of 420 process tests, 418 passed and two were skipped. Desktop signing and benchmarks passed. GTK passed under Xvfb and the extracted executable matched the tested binary (digest prefix `ab9340e7`). The Windows x64 cross-build passed executable checks. Wine 8 covered console, Lua file operations, session ownership, desktop input, tree, undo and capture.

**Rapid input.** Earlier trials delivered 130 of 192 notifications and 135 of 512. An intermediate build delivered 4,066 of 4,096. At `205d3ef`, K1 shares the common prefixes of queued queries. One long write blocked in the test driver, so it now drains terminal output while sending the remaining input. Three consecutive runs each matched ten screens and 4,308 callbacks.

The expanded 60 workflows matched all 211 screens and 4,451 callbacks. The 47 regression groups included 304 project search screens, 235 symbol screens and 163 dialog screens. All 41 sanitizer checks passed. Of 54 process tests, 52 passed and two were skipped.

At `205d3ef`, Debian x86-64 under QEMU passed 410 tests per runtime configuration and 22 keyboard cases. The process suite took 273.634 seconds, with 419 passes and one skip. The package checksum and exported binary digest (prefix `d6fc27e3`) matched. The build and installed terminal each passed all 63 replays.

**Large menus.** The original Lua encoder opened 10,000 rows but exhausted its instruction budget at 20,000 and 52,000. At `56ea234`, [K1 encodes plain requests](../services/lua-frame.k1) through Lua’s raw API without extra C code or a higher instruction limit. Lua still handles floating-point formatting and malformed or unsupported values.

The three additional cases checked which ID reached the plugin. The initial selection returned `52000` from 52,000 rows. Filtering 21,000 choices returned `20555`. Replacing the list returned `21000`. All 63 cases matched 219 screens and 4,454 callbacks.

The paired rerun passed 90 groups including 75 JSON checks. On Mac, 44 focused sanitizer checks passed, including 32 [JSON fallback cycles](../tests/plugin-json.k1). Of 52 process tests, 50 passed and two were skipped.

The full Apple Silicon archive at `56ea234` passed 412 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 143.95 seconds, with 418 passes and two skips. Desktop signature verification and benchmarks passed.

### Writing and amending a Git commit

At `870b01f`, press `c` in the Git dashboard to open the commit menu. The [local comparison](../tests/parity/git_commit.py) used 19 disposable repositories without remotes. It exercised Unicode messages, an unsaved buffer, unstaged changes, undo and an amend that kept the original message. It did not generate commit messages.

The initial 80 matches in 117 screens rose to 109. The expanded run matched all 119 styled screens and checked the index and working files after every step. Seven commits and two amends matched on tree, parent, subject, body and staged bytes. The driver waited for the dashboard and staged marker before sampling. It checked the final tree afterward because `git write-tree` can trigger another refresh.

Fifty comparison groups passed, including 208 dashboard screens, 58 hunk screens, 379 buffer screens, 255 Lua theme replies, 21 theme screens, 64 overlay screens and 163 dialog screens. Seven sanitizer checks passed.

**Long labels.** The first process run passed 27 of 28 tests. Both editors clipped the right edge of a long path but could still filter on its hidden filename. After the [test](../tests/plugin_test.py) checked both the clipping and the selected result, all 28 passed with the same binary.

**Frozen Apple Silicon archive at `870b01f`.** The ordinary and optimized builds each passed 409 runtime tests. All 22 keyboard cases and 63 terminal replays passed. In the process suite, 417 passed, two were skipped and another picker test expected a filename beyond the clipped edge of the temporary path.

At `d41c612`, only the test changed to size its window for the full path. The unchanged `870b01f` executable (digest prefix `a1575d17`) passed 16 isolated retries, then 418 process tests with two skips in 140.076 seconds. All 409 sanitizer tests, desktop signature verification and benchmarks passed.

### Highlighting changed words

At `0f2a0df`, press `H` in a range diff to toggle Smart Words. The renderer compares words in aligned lines and falls back to line colors for [oversized comparisons](../tests/workspace-words.k1). The first 150 screens improved from 35 matches to 142, then all 150 after a tab fix. Five more cases exposed a tab wrapping error.

The final [range suite](../tests/parity/git_range.py) matched 527 styled screens in 67 repositories. This includes 200 screens in 20 Smart Words cases. Each step checked index and working files, and every case checked `HEAD`. All 1,944 Unicode 17 word-boundary examples and 25 sanitizer checks passed. Fifteen regression groups included the dashboard, hunks, edit history and Agent writes.

**Process retry.** The initial run passed 62 of 63 tests. One test sent undo before Helix left Insert mode. The old check passed 24 isolated repeats. At `5ca750e`, the [driver](../tests/plugin_git_test.py) waits for Insert, then Normal, then a clean buffer after undo. The same development binary passed 32 repeats and all 63 process tests.

**Frozen Apple Silicon archive.** At `0f2a0df`, 409 tests passed per runtime configuration, along with 22 keyboard cases and 63 terminal replays. Of 420 process tests, 418 passed and two were skipped. Desktop signing and benchmarks passed. The Windows x64 build passed under Wine 8, including private state, console, Lua files, session ownership, desktop input, undo, tree and capture.

**Debian x86-64 under QEMU.** At `0f2a0df`, each build passed 408 runtime tests and all 22 keyboard cases passed. The process suite took 272.279 seconds, with 419 passes and one skip. The export digest (prefix `1461e343`), package checksum and self-checks passed. Both the build and the installed terminal passed all 63 replays.

### Reviewing both sides of a Git change

At `27512e9`, run `:GitDiff HEAD`, `:GitDiff staged` or `:GitDiff working`. Press `Tab` to focus the patch, use `h` and `l` to choose a side, then `p` to preview that revision. Mouse selection and keyboard navigation now open the same original line even when rows wrap.

The [local range comparison](../tests/parity/git_range.py) improved from 18 to 215 matches on the first 216 screens. The remaining mismatch was a repeated newline marker. The expanded run initially passed 40 of 47 cases. Pointer and wrapping cases exposed a preview opening on the wrong side. The final Mac development build matched all 327 styled screens in 47 cases, including `old()` and `fresh()` in their respective previews. The driver verified the index and working files after each step and checked that all 47 repositories kept their original `HEAD`.

Eight sanitizer checks, including 48 [model replacements](../tests/workspace-pairs.k1), and 16 regression groups passed. The rerun included 208 dashboard screens and 205 index comparisons, 58 hunk screens and 58 indexes, and 122 history screens plus the two separately checked preview corrections. Seventeen pinned Rust tests passed.

### Refreshing a read-only Lua preview

At `b8134da`, a Lua plugin can open a read-only split and keep focus on either the source or the preview. Refreshing the preview reuses its document. Two workers can use the same preview key independently. Closing the last view returns to the previous workspace.

The first [preview comparison](../tests/parity/lua_buffers.py) matched seven of 21 cases. One screen still differed after expansion. The final Apple Silicon development run matched all 183 styled screens, 83 Lua replies and two source saves across 36 preview cases. The [lifetime checks](../tests/plugin-previews.k1) exercised 48 replacements without retaining earlier text.

The focused run passed 82 sanitizer checks and 90 process tests. All 57 paired regression groups passed, including directory buffers, scrolling, Helix and Lua state.

The Apple Silicon archive at `b8134da` passed 403 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. Of 420 process tests, 418 passed and two were skipped. Desktop signing and benchmarks passed. The Windows x64 build passed under Wine 8, including desktop capture.

Debian x86-64 under QEMU passed 402 tests per runtime configuration, 22 keyboard cases and 419 of 420 process tests with one skip. Package verification and the installed self-check passed. Both the build and the installed terminal passed all 63 replays.

### Submitting and cancelling Lua scratch buffers

At `1cf7888`, a scratch buffer routes its local commands to the plugin instance that opened it. With submit and cancel callbacks configured, `:w` sends the draft to the plugin and `:q` cancels. The [comparison](../tests/parity/lua_buffers.py) exercised six submit and four cancel spellings across 20 workflows. It matched 46 Lua replies and 91 styled screens.

**One cursor correction.** On returning to line 2, column 3, Rust Red placed the block over the `s` in `second`. K1 placed it on the `c` that `x` actually deleted. Both editors saved `seond` and restored `second` on undo. This display difference was checked separately, following the [Rust #535 decision](https://github.com/codersauce/red/issues/535).

The new Git syntax cases improved from zero to 77 matches. The final [syntax suite](../tests/parity/syntax_views.py) included those cases in 248 matching screens. Across 29 comparison groups, the rerun also matched 102 Lua state screens and 126 navigation screens. The focused run passed 70 sanitizer checks, 99 process tests, 32 [ownership cycles](../tests/plugin-buffers.k1) and a [clean restart](../tests/session_test.py) with a plugin draft. The [read-only preview comparison](#refreshing-a-read-only-lua-preview) followed separately.

The Apple Silicon archive at `1cf7888` passed 401 tests per runtime configuration, 22 keyboard protocol cases and 63 terminal replays. Of 420 process tests, 418 passed and two were skipped. Desktop signature verification and benchmarks passed.

## 21 December 2026

**Scope change.** Standalone Husk and legacy Husk plugins are outside the remaining parity work. At `560a4bc`, the [inventory](../tests/parity/README.md) separated 482 dedicated entries from the 6,172 editor entries. The earlier evidence stays in the catalog without counting toward acceptance.

### Waiting for approval choices to appear

At `9716c21`, approval input could become active while a resize hid the choices or terminal output was blocked. In the Mac run, 413 process tests passed, two were skipped and one failed. A local fixture reproduced the problem again after 20 isolated passes. One trace showed a 421 ms terminal write followed by queued input.

At `c7ff8db`, the [approval delay](architecture.md#memory-ownership) starts after the frontend presents a frame with the choices. Acceptance requires 350 ms and then an input check with no keys waiting. Hiding the choices or detaching resets the selection and timer. Escape can still cancel immediately.

The three focused checks passed 24 rounds each. Reattachment passed four times. Eight of 65 process tests had failed while clients blocked output. After the clients resumed reading frames normally, all 15 affected tests passed twice. A separate [blocked-output test](../tests/conversation_test.py) still verifies that queued input cannot grant workspace trust.

Five paired groups passed, including 53 approval screens with 35 styled dialogs and 49 replies. The write checks matched 58 screens, 103 replies and 15 sets of file bytes and permissions. The Windows x64 build completed.

**Platform follow-up at `c7ff8db`.** A fresh Apple Silicon archive passed 399 tests in each runtime configuration, 22 keyboard cases and 63 terminal replays. Of 419 process tests, 417 passed and two were skipped. Desktop signing and benchmarks passed. Under Xvfb on Debian, the GTK 3 smoke and package checks passed. The extracted binary matched the tested build (digest prefix `f10bccbb`).

The Windows build passed file, Lua, private console, worker, session owner and desktop input checks under Wine 8, including undo and an inspected tree capture. Debian x86-64 under QEMU passed 398 tests per runtime configuration, 22 keyboard cases and 418 of 419 process tests with one skip. The checksum and installed self-check passed. Both the build and installed terminal passed all 63 replays.

### Restoring Lua panels after their rows arrive

At `9716c21`, a restored panel can wait for its selected row to appear. The layout keeps hidden panels in order and can reopen a closed tree. Transcript positions use selectable graphemes, including Unicode text and Markdown headings. The [panel comparison](../tests/parity/lua_panels.py) excluded unsent composer drafts.

The initial run matched one of 20 workflows. The focused Mac development build matched all 37 expanded workflows, 95 panel records and 224 styled screens. Two [lifetime tests](../tests/plugin-panels.k1) ran 48 cycles each, covering delayed rows, focus and replacement.

Two of 111 process tests initially expected no cursor in a focused text panel. Adding the [sample panel](../tests/panel.lua) to the paired comparison also exposed heading and title styling differences. The corrected tests wait for the first selectable character. Three affected tests passed seven times each on the preceding development build. The final focused build passed 40 sanitizer checks and 124 process tests.

All 27 comparison groups passed, including 101 tree screens, 100 tree events and 16 dock checks. The Agent runs matched 88 draft, 55 conversation, 54 session, 63 activity, 176 tool and 77 Follow screens. The Lua state comparison matched 102 screens.

### Capturing the editor state from Lua

At `b91a2c3`, `ctx.editor.state()` reports file and window metadata, including cursor positions and the top row of a hidden viewport. The [live comparison](../tests/parity/lua_state.py) improved from 16 mismatches to 16 matching snapshots and 16 matching styled screens. It covered unsaved text, unnamed buffers, splits and the project tree. The checks validated each capture time against the corresponding editor’s clock. The focused run passed 33 sanitizer checks and 72 process tests.

**Restoring a live layout.** At `be85cab`, `ctx.editor.restore()` preserves open drafts and their undo history. It skips missing files and cannot reconstruct a closed draft from disk. Multiple links to the same open file share one buffer. K1 refuses to open an unseen file outside the workspace and rejects a late restore after further input.

All 30 added restore cases failed at `b91a2c3`. During development, 17 mismatched window IDs in restore events were corrected. The final 37 groups matched 104 Lua snapshots, replies and events, 102 styled screens and eight saves. These counts include the 16 original captures.

The rerun matched 126 navigation screens, 39 history checks, five list replies, 12 movement histories and 87 window-bar screens. Forty-seven sanitizer checks and 91 process tests passed, with two skips. The [ownership test](../tests/plugin-state.k1) repeated 48 restores. Two [guard checks](../tests/plugin_test.py) passed five times each.

The Apple Silicon archive at `be85cab` passed 396 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. Of 416 process tests, 414 passed and two were skipped. Desktop signature verification and benchmarks passed. The Windows x64 console and desktop passed under Wine 8, including private state, console input and save, workers, Lua file operations, session ownership, editing, undo and tree capture.

**Debian retry at `be85cab`.** The ordinary and optimized builds each passed 395 runtime tests. All 22 keyboard cases and 63 terminal replays passed. The process suite recorded 414 passes, one skip and one timeout while quitting after a theme change. Six of 16 repeats timed out. Normal mode was visible behind the picker even though it was still open.

At `78d4c36`, only the [session test](../tests/session_test.py) changed. It now waits for the document cursor before quitting. The same Debian binary (digest prefix `d98445b4`) passed 16 isolated retries, then 415 process tests with one skip in 262.663 seconds. All 395 sanitizer tests, package checks and 63 replays before and after installation passed. Mac passed 12 isolated retries.

### Theme previews and saved preferences

At `77ecdbf`, a theme must supply both `colors` and `tokenColors` after inheritance. At `3ccfdcb`, the theme picker and its preferences share the compact layout and error handling. Set `k1_theme_commands = true` to enable `:theme`, `:themes` and `:colorscheme`.

The frozen Apple Silicon development build at `3ccfdcb` passed two sets of comparisons.

| Comparison | Selected cases | All 134 bundled themes |
| --- | --- | --- |
| [Theme browser](../tests/parity/theme_picker.py) | 52 histories, 289 styled grids, 289 configuration states and 18 updates | 268 matching grids and configuration states |
| [Lua theme API](../tests/parity/lua_theme.py) | 255 replies, 21 styled grids and 15 settings and event checks | 3,618 replies, 134 grids and 134 settings and event checks |

**Mac archive retry.** At `3ccfdcb`, 410 process tests passed, two were skipped and two failed. The grammar fixture omitted `tokenColors` and an inspection test expected fixed spacing between aligned columns. At `95aee5d`, only the tests changed. Each passed four times on the unchanged binary (digest prefix `0d6a3fcf`). Reopening diagnostics also matched 13 paired screens in two cases.

The fresh Apple Silicon archive at `95aee5d` passed 393 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. Of 414 process tests, 412 passed and two were skipped. Desktop signature verification and benchmarks passed. The Windows x64 terminal and desktop builds at `3ccfdcb` passed packaging and resource checks.

The same Windows builds at `3ccfdcb` passed under Wine 8. The console and desktop checks covered files and private state, plugin workers, Lua file operations, authenticated session ownership, input, undo and a capture of the project tree. Native Windows remains unverified.

### Lua navigation and diagnostic refresh

At `3ff61fa`, Lua plugins can open Find Files, switch buffers by name and request diagnostics, hover help or a definition. To enable the additional `:find` and `:FilePicker` commands, set `k1_file_picker_commands = true` at the top of the configuration.

Each document tracks [requested diagnostics](../services/lsp-pull.k1) separately from reports the server sends on its own. Edits and saves restart a 250 ms timer. Repeated requests can queue one refresh. K1 checks the server and document version before replacing the results.

The optimized Mac comparison used local fixtures. All 39 [navigation cases](../tests/parity/lua_navigation.py) matched across 126 grids, 39 data and history checks and five buffer-list replies. The 18 [language-server workflows](../tests/parity/lua_language.py) matched 56 styled screens and 51 records of the method, parameters and input step. Two saves checked the edit and undo. The focused run passed 59 sanitizer checks and 120 process tests.

The frozen Apple Silicon build at `3ff61fa` passed 392 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 145.401 seconds, with 410 passes and two skips. Desktop signing and benchmarks passed. The Windows x64 executables passed format checks and Wine smoke tests for the console, Lua, session owner and desktop capture.

On Debian x86-64 under QEMU, `3ff61fa` passed 391 tests per runtime configuration, 22 keyboard cases and 63 replays before and after installation. The package checksums matched. The process suite took 270.526 seconds, with 411 passes and one skip.

### Lua character counts and terminal cells

At `fbfc761`, Lua character indices count Unicode scalars. The editor cursor counts graphemes, and its display column accounts for tab stops and the width of joined emoji. The [width calculation](../document/display-width.k1) uses Unicode 16 data exported offline. Helix now paints the cursor and secondary selections across the cells of a joined emoji.

None of the first 215 new API calls matched. The expanded [comparison](../tests/parity/lua_coordinates.py) matched all 588 direct and callback replies and 35 styled screens. The focused runs covered 37 sanitizer checks, 48 process tests and 36 comparison groups before the last simplification of the width loop.

**Debian retry at `fbfc761`.** On Debian x86-64, the ordinary and optimized builds each passed 390 runtime tests. All 22 keyboard cases and 63 terminal replays passed. The first process run had 409 passes, one skip and one timeout at “Loading agent” before the conversation reset ran. The same test passed eight isolated retries.

The full retry used the original guest and unchanged binary (SHA-256 prefix `735bca41`). All 63 terminal replays passed again. The process suite took 307.521 seconds, with 410 passes and one skip. All 390 sanitizer checks, the package checksum, installed self-check and 63 installed replays passed.

### Switching buffers and reopening a split

At `389ed22`, press `Space b` in Vim or Helix, `Ctrl-J` in Vim, or run `:BufferPicker`. Recent visits come first. Unvisited files keep their argument order. Press `Ctrl-S` or `Ctrl-V` to open a saved file in a horizontal or vertical split at its remembered position. Set `k1_buffer_picker = true` for K1’s original shortcuts.

The initial run matched 40 of 113 screens and 15 of 24 histories. The expanded [Buffers comparison](../tests/parity/buffer_picker.py) matched all 379 styled screens, 69 histories and eight saves. It covered starting with 502 files, the 500-result limit and cursor positions in visible splits with UTF-8 text. After two startup races, the driver waited for Lua readiness while still sending burst keys together.

**Known failure.** Pressing `Ctrl-V` with no matches caused the bundled Lua worker to fail in both editors. Both isolated the failing worker. The [runtime checks](../tests/buffer-picker.k1) also verify that Agent exclusions follow stable buffer IDs as the visible order changes.

The focused run passed 78 sanitizer checks and 133 process tests. The 12 rapid Document Symbols cases repeated 13 K1 saves and four Rust saves.

**Mac development build.** After unifying shortcut dispatch and preallocating editor information, the optimized build for `389ed22` (digest prefix `fbc7387c`) passed all 72 comparison groups. These included 803 NeoTree screens, 436 Helix screens, 216 directory screens and 117 completion screens. An earlier run showed two caret color differences on ignored paths. Ten focused retries on the same code matched 60 screens. The cause remains unknown.

**Frozen Mac export.** The separate `389ed22` build (digest prefix `9716bacc`) passed 388 ordinary tests, 388 optimized tests and 63 terminal replays. The 410 process tests included 407 passes, two skips and one failure. Long labels hid filenames in a plugin picker. At `7055e9d`, [pickers without a preview](../tests/plugin_test.py) use the full list width, keep the filename visible and rank filename matches ahead of shared directory names. The focused run passed 29 sanitizer checks and 54 process tests.

The frozen Apple Silicon build at `7055e9d` passed 388 tests in each runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 163.748 seconds, with 409 passes and two skips. The desktop signature check passed. The benchmark took 3,050 ms for 100,000 movement and redraw events while a Linux guest was running.

**Debian at `389ed22`.** The ordinary and optimized builds each passed 387 runtime tests and all 63 terminal replays passed. Of 410 process tests, 405 passed, one was skipped and four failed. The long-filename case failed here too. Three Agent startup tests timed out or stayed on “Loading agent”. All three passed six isolated retries each on the original guest binary (SHA-256 prefix `c9dc5aa9`). The full run still had four failures.

**Windows at `389ed22`.** Wine 8 passed file, self-check, plugin worker, Lua file operation and authenticated session checks. Console and desktop input, undo and project tree capture also passed. Native Windows remains unverified.

### Reopening large sessions and preserving the last split

K1’s former 256-buffer limit prevented it from reopening a Rust session with 502 buffers and an unsaved edit in the last split. At `6e29536`, the encoded snapshot and the storage for K1 buffer records have separate 256 MiB limits.

The [Mac comparison](../tests/parity/large_session.py) started with a four-buffer control. At both 502 and 1,024 buffers, each editor resumed the other editor’s snapshot. Nine terminal frames matched at each size. The checks covered the active split and cursor, every buffer index and dirty flag, undo and redo, and the exact bytes of all files and original snapshots.

In a separate [260-file test](../tests/session_test.py), both `--session` and `--resume` restored the last file’s draft. An ordinary project reopen after deleting file 125 used saved disk contents and kept both windows. The last file moved from buffer index 259 to 258 and stayed in the right split.

### Vim jumps across tabs and wide characters

At `dfff585`, `G` and `gg` carry the grapheme column across lines containing tabs, emoji and combining marks. The seven added cases went from 29 of 56 matching screens to 56 of 56. Both editors produced the same bytes in 14 saves after replacement and undo.

The integrated Mac rerun passed 22 groups, including all 423 [scrolling screens](../tests/parity/scrolling.py), 109 drag screens and 66 drag saves. Eleven focused sanitizer checks passed. The session and scrolling comparisons used a development build that included other picker work in progress.

### Finding files by name or path

At `1a348ac`, use `Ctrl-P` in Vim or `Space f` in Helix. Add `:42` to a filename to jump to line 42. `Ctrl-E` shows hidden and ignored files, `F6` resets filters and `Ctrl-R` refreshes the list. Helix opens splits with `Ctrl-S` and `Ctrl-V`. To use those keys in Vim, set `vim_file_picker_splits = true`.

On Apple Silicon, optimized builds matched 377 [styled screens](../tests/parity/find_files.py) and 65 preference checks across 65 cases. The [checkout filter comparison](../tests/parity/file_picker_filters.py) matched nine screens and two preference files across six launches. In 12 [rapid Enter trials](../tests/parity/file_picker_race.py), both editors ended on the same file with the same screen and history. Rust needed a second Enter twice. K1 accepted the first Enter in all 12 trials.

**Large folders.** At 2,050, 50,003 and 100,003 files, the [large-project check](../tests/parity/file_picker_large.py) matched six screens per size, including a line jump, reopening and a refresh. The table shows one run at 100,003 files with a Debian guest active. Times are milliseconds to terminal output and include polling. They exclude physical display latency.

| Editor | First complete list | Query | Reopen | Refresh |
| --- | ---: | ---: | ---: | ---: |
| Rust Red `705bf1bd` | 206.8 | 103.2 | 103.5 | 205.0 |
| K1 | 361.4 | 22.0 | 27.0 | 376.9 |

In this sample K1 took longer to build and refresh the list and less time to query and reopen it. The focused run passed 20 sanitizer checks, the build check and self-check. Of 92 process tests, 91 passed and one was skipped. The Rust run passed 41 tests and skipped two manual benchmarks.

**Filtering during refresh.** At `1a348ac`, K1 could not filter the previous list during a refresh. At `a161e47`, the picker keeps the last complete index searchable until its replacement succeeds. The [refresh trial](../tests/parity/file_picker_refresh.py) added 100,001 filler files and a target. Both editors filtered the old list, closed on Escape, reopened during another refresh and jumped to line 3 of the new target. Four settled screens matched. A faster scan can finish before reopening.

Across 16 new rapid input trials, Rust needed a second Enter five times. K1 needed none. Both ended with the same query, selection and history. The focused run passed 48 sanitizer checks and 91 process tests with one skip. The Windows x64 console and desktop builds passed executable checks.

All 47 comparison groups passed at `a161e47`, including nine checkout filter screens and the following reruns.

| Workflow | Matching screens | Other checks that matched |
| --- | ---: | --- |
| Find Files | 377 | 65 preferences |
| Changed files | 346 | 341 Git index snapshots |
| Symbols | 235 | 147 messages and two saves |
| References | 171 | 75 messages |

The frozen Apple Silicon build at `a161e47` passed 383 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite recorded 407 passes and two skips. Desktop signature verification passed. Other workloads were active during the redraw and typing benchmarks.

The frozen Debian x86-64 export at `a161e47` (SHA-256 prefix `0f3c8a8d`) passed 382 tests per runtime configuration and 22 keyboard cases. The process suite took 311.162 seconds, with 408 passes and one skip. Package checksum verification passed, and both the build and the installed terminal passed all 63 replays.

At `a161e47`, the Windows x64 smoke test passed under Wine 8, including desktop undo and an inspected project tree capture.

### Keeping Document Symbols input out of the file

At `5261bb7`, Vim’s `Ctrl-T` and `:LspDocumentSymbols` reserve typed input for the picker while the language server is working. Pressing `Esc` discards the filter and cancels only that request. A late reply cannot reopen the picker.

The [held-response comparison](../tests/parity/symbol_input.py) reproduced [Rust Red #546](https://github.com/codersauce/red/issues/546) with both shortcuts. In Rust, typing `dd` before the response deleted a line. The saved copy shrank from 108 to 91 bytes, then undo restored all 108. K1 displayed `dd` as the filter when the response arrived. It left the file unchanged and sent no document change.

All 12 K1 workflows passed with 13 verified saves. The cancellation test allows Escape to arrive before the request starts. If it has started, the test checks the cancellation ID before releasing the late reply. Fourteen repeats passed.

All 25 paired groups passed, including 235 symbol screens with 147 protocol messages and 171 reference screens with 75 messages. Seven sanitizer checks, including 40 stale reply cycles, and 55 process tests passed.

**Apple Silicon at `5261bb7`.** The ordinary and optimized builds each passed 375 runtime tests. All 22 keyboard cases and 63 terminal replays passed. Of 409 process tests, 406 passed, two were skipped and one assumed the startup diagnostics picker was closed.

At `424d874`, the [theme test](../tests/theme_test.py) dismisses diagnostics before checking recovery. Six paired retries passed. The same terminal binary (SHA-256 prefix `d10ac5ae8f58`) then passed 407 process tests with two skips in 158.536 seconds. All 375 sanitizer tests, desktop signature verification and the benchmark passed. A Linux guest was running during the benchmark. The Windows x64 cross-build also passed at `5261bb7`.

**Debian x86-64 under QEMU.** The verified `424d874` export passed 374 tests per runtime configuration and 22 keyboard cases. The process suite took 296.473 seconds, with 408 passes and one skip. Package checksum verification and the installed self-check passed. The terminal passed 63 replays both before and after installation.

**Wine 8 at `5261bb7`.** The unchanged console and desktop executables passed the updated `424d874` smoke tests in Debian. The checks included private files, plugins, Lua file operations, authenticated session startup and shutdown, console writes, desktop input, undo and a capture showing the tree, Unicode draft and status line. Native Windows remains unverified.

### Following symbolic links in Find in Files

At `529b13f`, **following links is off by default**. Press `Alt-F` to toggle it in the picker, which remembers the choice. Any Lua plugin can request `follow = true` for a search. This can include files outside the workspace. K1 [rechecks the linked target](../services/search-links.k1) before previewing or opening a result.

The [content scanner](../tests/parity/workspace_content.py) now matched all 162 Rust cases, including the 12 external-link cases that differed at `928293e`. The picker matched 304 screens and nine saves. The Lua API matched 28 screens, 34 callbacks and 28 first-match events. Nine sanitizer checks passed. The process suite included 74 tests with two platform skips.

### Configuration warnings and TOML previews

At `f54d102`, opening `:config-diagnostics` cleared the warning in K1. A live comparison showed that Rust Red marks diagnostics as viewed while leaving the notice visible. At `60e60c5`, K1 follows that behavior. A malformed file that requires falling back to the entire default configuration opens the diagnostics picker automatically.

The [configuration comparison](../tests/parity/config_diagnostics.py) improved from 21 of 116 matching screens to all 116. All 171 syntax screens matched, including 42 TOML cases. The [bracket comparison](../tests/parity/bracket_themes.py) matched 268 active and inactive examples across 134 themes. The 64 related process tests and eight focused sanitizer checks ran before the final bracket fallback change.

### Typing into Find in Files

At `44ec59e`, use `Space g` in Vim or `:ProjectSearch` in either mode. In Helix, `Space g` opens changed files. A query sent together with the search shortcut now goes into the picker and leaves the document untouched.

The first [picker comparison](../tests/parity/project_search.py) matched two of 14 screens, both after dismissal. The expanded run matched all 286 styled screens and nine exact saves, including undo. It covered pointer controls, preview paging, badges, export and opening a split. The [keyboard help comparison](../tests/parity/shortcut_help.py) matched 116 screens for the active context and the read-only **All** catalog.

The broad run passed 87 of 90 groups. After adjusting the symbol queue, all 48 focused groups passed. Alongside the picker and help cases, these checks covered 235 symbol screens, 147 messages and two saves, 171 reference screens and 75 messages, and the content API cases below. The 25 sanitizer checks and 107 process tests ran before the queue adjustment.

The separate [Document Symbols check](#keeping-document-symbols-input-out-of-the-file) at `5261bb7` covers typing immediately after `Ctrl-T` while the server is still working.

At `201a8df`, the [rapid query check](../tests/parity/project_search.py) records searches still running at the original sample time and waits for the current query’s results before comparing the screen.

The Apple Silicon archive at `44ec59e` passed 373 runtime tests per configuration, 22 keyboard cases and 63 terminal replays. The process suite took 157.952 seconds, with 407 passes and two skips. Desktop signature verification passed. The benchmark recorded 100,000 moves and redraws in 2,134 ms. Both Windows x64 binaries passed resource and DLL checks.

**Wine 8 retry at `44ec59e`.** The guest initially failed to start. Once it started, the first console probe exited with status 1 and no output. At `424d874`, the [test driver](../tests/windows_smoke.py) retained more diagnostic output. The unchanged Windows executables passed all checks on retry, including desktop capture. The original exit remains unexplained.

### Find in Files backend

At `928293e`, a worker searches file contents and sends the first match before the full result. Both messages carry the same request ID. The earlier [workspace path index](#searching-workspace-paths-from-lua) ranks filenames. These checks covered the content scanner and Lua API. The [picker comparison](#typing-into-find-in-files) followed separately.

On Apple Silicon at `928293e`, the [scanner comparison](../tests/parity/workspace_content.py) matched **150 of 162 cases** against Rust Red’s search engine. All 12 differences involved symlinks outside the workspace. K1 kept the search inside the project until the [explicit link-following change](#following-symbolic-links-in-find-in-files).

| Test set | Matches |
| --- | ---: |
| Pinned Rust cases | 63 of 75, up from 24 |
| Additional queries | 76 of 76 |
| Limits | 11 of 11 |

The worker caps results at 500 matching lines, 256 spans per line and 2 MiB of serialized items. At `05254e0`, delivery to Lua also accounts for free memory while retaining the original count. In the dense fixture, both editors delivered 161 rows with previews and 240 without after the test driver released unused objects.

The [live Lua comparison](../tests/parity/content_requests.py) matched 24 styled screens, 28 replies and 25 first-match events. Eleven focused sanitizer checks and 44 plugin, workspace and session process tests passed.

| Revision and platform | Runtime tests per configuration | Process tests | Keyboard | Terminal replays |
| --- | ---: | --- | ---: | ---: |
| `928293e` Apple Silicon | 371 | 407 passed, 2 skipped in 133.800 s | 22 | 63 |
| `928293e` Debian x86-64 under QEMU | 370 | 408 passed, 1 skipped in 273.152 s | 22 | 63 |
| `9750c1f` Debian x86-64 under QEMU | 365 | 408 passed, 1 skipped in 258.859 s | 22 | 63 |

Both Linux runs verified the package checksum, passed the installed self-check and repeated all 63 replays after installation. The frozen Mac build passed strict signature checks. Its benchmark took 1,971 ms for 100,000 movement and redraw events while a QEMU guest was running.

### Filtering files for content searches

At `9750c1f`, content search and the project tree share directory traversal but apply different ignore rules. In the [regression test](../tests/path-search.k1), a root `.rgignore` and a nested `.ignore` disagreed. Content search returned `kept.txt` and the tree still listed `hidden.txt`. Across 32 iterations, including early stops, live arena counts returned to baseline. Fifteen live test groups passed.

### Scrolling a selection beyond a window

At `1a24b0e`, dragging across a divider keeps the selection in its original window. Holding the pointer outside the window scrolls the selection until release. A Visual selection started in Vim Normal mode can include the final newline. A selection started while typing preserves that newline.

The final focused Mac run compared settled frames because the two editors draw intermediate frames on different schedules.

| Comparison | Matching screens | Matching saves |
| --- | ---: | ---: |
| [Drag, release and reconnect](../tests/parity/mouse_scroll.py) | 109 | 66 |
| [Vim mouse selections](../tests/parity/mouse_selection.py) | 187 | 82 |
| [Selections during Insert](../tests/parity/mouse_insert.py) | 87 | 39 |

The focused run also passed 49 sanitizer checks and 90 process tests. The first broader run passed 35 of 36 groups. Wheel scrolling reset on an eight-line file. Limiting the reset to cases where the old top row disappeared fixed that regression. All 41 groups in the broader rerun passed before the final pointer-coordinate cleanup.

Independent Rust checks passed 26 filtered editing tests, 31 detached mouse-selection cases including helpers, and one wrapped-search movement case.

A frozen Apple Silicon archive at `1a24b0e` passed 365 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 138.448 seconds, with 407 passes and two platform skips. The desktop app passed signing checks and the benchmark completed 100,000 redraws in 2,064 ms.

At `3242917`, the [disconnect check](../tests/text-mouse.k1) began constructing the session owner with a live editor. Ten sanitizer checks and 27 session process tests passed without the earlier compiler warning.

### Selecting text with the mouse while typing

At `635f67b`, pressing Escape, yanking or deleting a mouse selection returns to Insert mode. Typing afterward starts a separate undo step. With `c`, the replacement and the change stay together. A drag past the end of the last nonempty line preserves its newline.

The [Insert-mode comparison](../tests/parity/mouse_insert.py) matched 87 styled screens and 39 exact saves, including saves after each undo. The original mouse suite again matched 147 screens and 66 saves. The focused run passed 46 sanitizer checks and 68 process tests.

### Opening a directory and selecting text by mouse

At `ffac9b4`, running `red-k1 .` in a terminal opens a read-only directory buffer. In Vim mode, press `Enter` or double-click a row to open it, `-` to go up and `R` to refresh. A single directory passed to the desktop app sets the workspace root. The original K1 sidebar behavior remains available with `k1_file_tree = true`.

- **Directories.** The first basic run matched none of nine screens. The updated [terminal comparison](../tests/parity/directory_buffers.py) matched 216 styled screens across 35 workflows. A separate case with 50,001 files matched four screens. The [standalone session comparison](../tests/parity/directory_restore.py) matched 67 frames and reopened 16 snapshots across editors.
- **Vim mouse selection.** Double-click a word, triple-click a line or Alt-drag a block. The [mouse comparison](../tests/parity/mouse_selection.py) matched 147 screens and 66 saves after paste and undo. Save-time formatting was disabled to preserve spaces at the selection boundaries.
- **Related checks.** All 29 groups passed, including 107 NeoTree screens and 87 window-bar screens. An earlier AppKit event smoke test and 22 focused sanitizer checks passed. They included 48 directory reloads and 32 interrupted mouse presses. The Windows x64 cross-build passed executable checks. In an offline Linux guest, Wine 8 passed console, Lua file operation, session owner and desktop smoke tests.

### Scrolling in short windows and wrapping a search

At `1e42d3c`, Vim paging handles windows where the top and bottom scroll margins overlap. A clean archive matched all 367 scrolling screens, including 34 new short-window cases, plus 144 command screens and 90 search screens. At `54e5575`, the wrapped-search warning comparison improved from three of six matching screens to all six.

The first Mac archive run at `ffac9b4` stopped at 362 of 363 tests. An older test expected the warning without the `!` marker. At `d7944c9`, only the [test](../tests/editor.k1) changed to check both marker and style. Eight focused sanitizer checks passed.

A fresh Apple Silicon archive at `d7944c9` passed 363 tests per build mode, 22 keyboard cases and 63 terminal replays. The process suite took 144.688 seconds, with 407 passes and two Linux-only skips. The desktop build and benchmarks passed. The native smoke test injected a directory open and two clicks and checked a rejected Save As action.

The GTK build at `d7944c9` passed the injected directory-open, input, menu, clipboard and undo checks under Xvfb. The extracted package executable matched the tested binary byte for byte and by SHA-256 (prefix `33dff1b1e5ca`).

**Debian terminal retry.** The first `d7944c9` process run passed 407 of 409 tests, with one platform skip and one timeout saving after a late shell filter. The unchanged binary (SHA-256 prefix `6e15feb1ac6a`) passed 25 isolated retries. At `924da5a`, only the [test](../tests/workspace_test.py) changed. It now waits for Jobs to close and Normal mode to return and checks the file bytes before and after saving.

The updated check passed 25 times on Mac and 25 times on the same Debian binary. The full Debian retry took 267.565 seconds for 408 process passes and one skip. It also passed 362 sanitizer tests, 63 terminal replays, package checksum verification, the installed self-check and 63 installed replays.

### Restoring NeoTree across editors

At `53edb4b`, NeoTree keeps expanded workspace folders when a filter is active and includes any changes to marked paths in the next checkpoint. The [restore code](../sessions/tree.k1) holds the selected row while directory replies arrive. New input cancels a pending focus change.

On Mac, the [schema 2 comparison](../tests/parity/neotree_restore.py) matched 107 screens, cursor positions and saved panel data across 21 workspaces. Sixteen snapshots opened directly in the other editor. A fresh filter and legacy-state pair passed 16 repeats. These runs preceded the final private field renames. At `53edb4b`, eight tree sanitizer checks passed, including 48 state replacements.

**Which workspace opens.** At `2bef61f`, Lua and NeoTree use the nearest Git checkout or a containing language root. The [workspace comparison](../tests/parity/file_workspace.py) matched 12 Lua replies and 48 styled screens, including a checkout with a `.git` file. To check Git badges reliably, the fixture now tracks a descendant and waits for the untracked sibling’s marker. At `e4d6c69`, automatic Pyright selection requires an available executable and respects an explicitly configured Python server.

**Other focused checks before the renames.** The Mac run matched 258 settings cases, 192 Agent language replies, 20 screens, 43 rename messages and 19 inline restores. Language reload, both directions of the session protocol and undo and redo of unsaved text passed. The process suite ran 113 tests with one Linux-only skip. Twelve focused sanitizer checks and seven Rust tests passed.

**Frozen Apple Silicon archive at `53edb4b`.** All 360 runtime tests passed in each build mode, along with 22 keyboard cases and 63 terminal replays. The process suite took 131.920 seconds, with 403 passes and two Linux-only skips. The desktop build, benchmarks and hidden AppKit checks for input, undo, selection, commands, tree and frame capture passed.

**Debian x86-64 at `53edb4b`.** Under QEMU, each build mode passed 359 runtime tests. The process suite took 287.342 seconds, with 404 passes and one Mac-only skip. All 22 keyboard cases, package verification and 63 terminal replays before and after installation passed.

**Timing in the combined tree comparison.** The initial run passed 65 of 67 groups. K1’s README search result and Rust Red’s deletion badge arrived after their checks. The affected groups passed six and five isolated retries respectively. At `b11cfdd`, the driver waits for the actual [search result](../tests/parity/neotree.py) and [deletion badge](../tests/parity/neotree_files.py) before comparing screens.

The updated driver passed all 31 groups from those two suites against the frozen `53edb4b` Mac archive. It matched 803 styled tree screens, 117 unchanged Git indexes and 159 file operation screens with disk snapshots across 33 workspaces. At `7e0b897`, the [shared standalone driver](../tests/parity/standalone.py) also matched all 107 recovery screens.

### Commands typed while a panel is opening

At `3b7f623`, NeoTree keeps the rest of a command typed during opening, navigation or filter submission. The initial comparison matched six of 15 screens. The expanded [panel run](../tests/parity/neotree.py) matched all 28 styled screens across five cases. The [command suite](../tests/parity/command_views.py) matched 138 screens. All 101 prompt drafts and both command and search histories matched. Seven sanitizer checks passed, including integer limit cases.

At `18c1635`, the [theme comparison](../tests/parity/themes.py) used two custom themes with the `tokenColors` field required by Rust Red. Both command rows and carets matched, as did light and dark switching and three TOML saves. K1 still accepted a theme missing that field until the [inheritance check](#theme-previews-and-saved-preferences) at `77ecdbf`. These focused checks used a build with session changes in progress.

### Moving files to the system Trash

At `f0bd7d1`, **`T` requests the system Trash and `d` requests permanent deletion** in NeoTree. Both default to Cancel. For files moved to Trash, use Finder’s Put Back on macOS. On Linux and Windows, `u` requests restoration of the last batch. The restore operation refuses to overwrite a new file at the original path.

- **Apple Silicon.** The [file comparison](../tests/parity/file_operations.py) matched 47 styled screens and 92 replies in 41 private workspaces, including the unsupported restore response. Nine focused sanitizer checks passed, including [isolated freedesktop Trash tests](../tests/file-trash.k1). The Finder script passed a syntax check only. No live Finder action ran.
- **Windows under Wine 8.** After correcting the test plugin directory, the console, authenticated owner and desktop checks passed. The Lua fixture created, copied, renamed, inspected and permanently removed test files. A separate Recycle Bin probe failed on unsupported shell operations and left the original file intact. Recycling and restoration remain unverified on native Windows.
- **Debian x86-64 under QEMU.** A [private freedesktop Trash test](../tests/plugin_files_test.py) verified that a restore collision preserved both files. Each runtime configuration passed 354 tests. The process suite took 269.557 seconds, with 402 passes and one Mac-only skip. The run passed 22 keyboard cases, package verification, the installed self-check and 63 terminal replays both before and after installation.

### Confirming file operations in NeoTree

At `69d8195`, plugin confirmations default to **Cancel**. Pressing Enter without changing the selection left the file intact. So did pasting `y` into the confirmation and pressing Enter. The [dialog comparison](../tests/parity/plugin_dialogs.py) matched 163 styled screens and 40 complete replies across 40 cases. Replies stay tied to the plugin instance that opened the dialog.

The [NeoTree file comparison](../tests/parity/neotree_files.py) matched 159 screens and disk snapshots across 33 temporary workspaces. It exercised creation, renaming, copying, moving, cancellation and deliberate deletion. The only system trash case cancelled the request. The run also checked 100 tree events, 24 focused sanitizer cases, 13 plugin scenarios with 39 bundled tests, and 44 process tests.

The first full Mac run passed 351 of 352 tests. The symbol picker lost its branch guides after callback ownership changed. At `50cfe32`, the [picker](../services/picker-symbols.k1) tracks the list type separately from the callback owner. All 30 integrated comparison groups then passed.

| Rerun at `50cfe32` | Matching screens | Other checks that matched |
| --- | ---: | --- |
| Symbols | 231 | 142 messages and two saves |
| Find References | 167 | 73 messages |
| Plugin dialogs | 163 | 40 replies |
| Custom trees | 101 | 100 events |
| Symbol rename | 122 | 10 requests and 16 saves |

**Language pack picker timing.** At `50cfe32`, both ordinary and optimized builds passed 352 runtime tests each and all 63 terminal replays passed. One process test timed out when the picker received `qa!` before it closed. The failure recurred on the 15th repeat. At `c5b60a6`, only the [test](../tests/package_test.py) changed. It now waits for the picker to close and Normal mode to return before sending `:qa!`.

The same `50cfe32` binary passed 40 consecutive repeats and three runs of all 13 package tests. A frozen Apple Silicon export at `c5b60a6` passed 352 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. Of 400 process tests, 399 passed and the invalid filename test was skipped. The desktop build, hidden AppKit smoke test and benchmarks passed.

**Debian at `50cfe32`.** Before the picker test changed, Debian x86-64 under QEMU passed 352 tests per runtime configuration, 22 keyboard cases and all 400 process tests in 272.233 seconds. The package checksum and installed self-check passed. The build and installed terminal each passed all 63 replays.

### Creating, inspecting and moving files from Lua

At `b421345` and `9c51c6b`, the Lua file operation API supports nested creation patterns, file metadata and moves. The [comparison](../tests/parity/file_operations.py) matched 60 replies and 27 styled screens across 23 temporary workspaces. It checked file bytes, permissions, timestamps and symlink targets. Two cases moved an edited document, saved at its new path and checked undo. The directory outside the workspace stayed unchanged.

Eight pinned Rust filesystem tests and five focused sanitizer checks passed. Copying and deleting files were outside this run.

**Debian at `9c51c6b`.** Under x86-64 QEMU, each runtime configuration passed 348 tests. The run also passed 22 keyboard cases, 63 terminal replays and all 400 process tests in 276.430 seconds. Package checksum verification, the installed self-check and all 63 installed replays passed.

**Windows test correction.** The x64 binaries passed executable checks. The first Wine run timed out after 60 seconds in `io.exe`, whose test declaration lacked the new metadata argument. At `32245da`, the [test](../tests/windows_io.c) uses the shared header and checks creation time and write permissions. Only `io.exe` was rebuilt against the same `9c51c6b` sources. The terminal, desktop and console helper stayed unchanged. The standard Wine run then passed. It did not exercise the Lua file operations.

### Copying and permanently removing workspace entries

At `73568ae`, a plugin can copy a directory tree or permanently remove selected entries. The [race test](../tests/file-operations.k1) created the destination after the initial check and verified that the competing file survived and no partial copy remained. Removing a file with unsaved edits kept its buffer open. Saving under another name and undoing the edit still worked.

The expanded [Lua comparison](../tests/parity/file_operations.py) matched 46 styled screens and 91 complete replies in 40 workspaces, including the original 23. It checked exact bytes, permissions, a symlink loop, an alias outside the workspace, two hard links, and selecting a parent with its children. The tests covered permanent removal. Confirmation dialogs and system trash were outside this run.

All 35 retest groups passed, including 44 path search screens and replies, 25 directory screens and 26 directory replies. Twelve focused sanitizer checks passed. Both Windows x64 binaries passed executable checks. Under Wine 8, the console, authenticated owner and desktop passed. The separate I/O test covered exclusive copy and move, read-back, rejection of the wrong file type and removal.

### Searching NeoTree without editing the file

At `a0c1b7b`, use `/` to jump to a path, `D` to search directories and `f` to keep a filter visible while navigating. The search field has its own undo history. Cancelling restores the previous selection. Typing the query together with `Ctrl-E` also restores the original root on cancellation.

The [NeoTree comparison](../tests/parity/neotree.py) matched 775 styled screens and both cursor positions across 112 cases. All 112 Git indexes stayed unchanged. [Custom Lua trees](../tests/parity/tree_panel.py) matched 101 screens and 100 complete callback events. The undo case ran directly in both editors because attached clients reserve `Ctrl-Z` for detaching.

The first run captured loading rows. Waiting for the selected file and Git badges fixed the settled views, but two aliases never opened the tree. After correcting the wait, the six cases in the affected groups matched all 37 screens. The totals above include those reruns. The two startup tests still sent keys immediately. Each preserved file bytes across eight repeats.

The run also passed 16 panel checks, 21 focused sanitizer checks, 75 process tests and 38 pinned Rust prompt and panel tests. Desktop input routing was tested in K1 only. A [later comparison](#creating-inspecting-and-moving-files-from-lua) exercised the Lua file operations.

The frozen Apple Silicon build at `a0c1b7b` passed 343 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. Of 400 process tests, 399 passed and one was skipped. The desktop build and benchmarks passed.

### Typing in a 10 MiB text file

The [typing test](../tools/latency.py) ran on an idle Mac with background services disabled, no guests and no other tests running. For each build and terminal size, seven alternating runs typed 64 characters each and checked the exact saved bytes. The values below are the medians of the per-run 50th and 95th percentiles, in milliseconds.

| Build | 80×24 p50 | 80×24 p95 | 160×50 p50 | 160×50 p95 |
| --- | ---: | ---: | ---: | ---: |
| Rust Red `705bf1bd` | 0.567 | 0.715 | 0.567 | 0.818 |
| K1 `00f2044` | 0.122 | 0.175 | 0.166 | 0.331 |
| K1 `2871ec8` | 0.120 | 0.165 | 0.140 | 0.223 |
| K1 `a0c1b7b` | 0.095 | 0.158 | 0.168 | 0.282 |

The timer stopped when the glyph reached the terminal stream. These results exclude startup and physical display time. The earlier timing variation under load did not recur in this sample.

### Undoing text in a new prompt

Typing `x`, then `y`, then `Ctrl-Z` in a fresh prompt used to erase both characters in K1. At `8f0c229`, it leaves `x`, matching Rust Red. Explicit Vim insert and change operations still form a single undo group.

The [offline prompt comparison](../tests/parity/agent_prompt.py) initially tried to remove the temporary home while the editor was still writing its final checkpoint. After the driver waited for the pane process to exit, all 88 draft frames matched, including 11 new undo and redo steps.

Seventeen sanitizer checks passed. The repeat comparisons matched 54 session browser screens, 53 lifecycle screens, 145 inline prompt screens and 12 inline style checks. History matched on 122 screens with the two corrected previews checked separately.

### Searching workspace paths from Lua

At `2871ec8`, Lua plugins share an index of up to 100,000 eligible paths. A worker ranks matches outside the editor loop and returns up to 48 results plus their ancestors. The [API comparison](../tests/parity/workspace_paths.py) covered 35 cases. It matched 44 replies saved and read back by Lua, along with their styled screens. The [later NeoTree comparison](#searching-neotree-without-editing-the-file) exercised the search field.

An intermediate helper build processed 100,001 disposable files, indexed 100,000 and returned 48 results marked as truncated. The first file query took 674 ms and the repeat took 58 ms. This trial also checked resets and empty results. It excluded editor and display time.

- At `4d4b485`, Lua preserved large nested values while [RPC storage](../tests/plugin-storage.k1) enforced a 1 MiB limit on each serialized value.
- At `ccfb603`, files with ignore rules use plain text when no highlighting query is available. This fixed 14 differences. All 129 syntax screens matched.
- The focused run matched 25 directory screens, 26 Lua replies and 13 plugin scenarios with 39 bundled tests. Ten sanitizer checks passed. Of 44 process tests, 43 passed and one was skipped. Eleven pinned Rust workspace path tests and the RPC storage test passed.

**Apple Silicon at `2871ec8`.** The frozen build passed 340 tests per runtime configuration, 22 keyboard cases and 63 terminal replays. The process suite took 161.715 seconds, with 396 passes and one Linux-only skip. The desktop build and benchmarks passed.

A 100,000-event redraw run took 4,814 ms with 68,784 scratch bytes and 3,641 retained frame bytes. Two QEMU guests were running and timing varied considerably. This sample cannot establish a change in performance under idle conditions.

### Opening the bundled NeoTree sidebar

At `00f2044`, Vim’s `Ctrl-E` and `:NeoTree` open the bundled Lua tree. Press `Enter` to open a path, `Esc` to return to the editor or `q` to hide the tree. Set `k1_file_tree = true` to use the original K1 sidebar with `Ctrl-E` and `:tree`.

**Input during startup.** In Vim, `x` deletes a character. In NeoTree, it marks a path. The [startup test](../tests/workspace_test.py) sent `Ctrl-E` and `x` together, returned to the editor and saved. All eight repeats preserved the original file bytes.

**Debian at `00f2044`.** The first process run passed 398 of 399 tests. The startup test saw a root warning where it expected the save notice. Ten isolated repeats on the same binary (SHA-256 prefix `260d5ef0`) all changed the modification time and preserved the exact file bytes. Seven displayed the save notice before the warning. Three displayed only the warning.

At `9c51c6b`, ten isolated repeats on the Debian binary (SHA-256 prefix `484ead05c2e0`) showed the warning when the tree revealed the file, then the save notice after `:w`. Each save changed the modification time and preserved the exact bytes.

All 39 comparison groups passed. The 76 [NeoTree cases](../tests/parity/neotree.py) matched 498 styled screens and checked the Git index and both source files. Seven [custom Lua tree cases](../tests/parity/tree_panel.py) matched 36 screens and 29 complete events. The run also covered 16 panel checks, 75 JSON cases, 25 directory cases with 26 replies, 115 syntax screens and 18 pinned Rust tree tests.

**Limits at this revision.** The bundled help picker failed on `?` in both editors. K1 isolated the failure to the plugin. The [updated NeoTree comparison](#reopening-neotree-help-and-filtering-symbols) verified the later help fix. Tree search and file operations still needed separate checks at this revision.

**Apple Silicon.** A frozen build passed 335 runtime tests per configuration, 22 keyboard cases and 63 terminal replays. Of 399 process tests, 398 passed and the Linux-only invalid filename case was skipped. The AppKit smoke test covered input, undo, accessibility and frame capture. Its tree check used the native toggle. The Lua tree comparisons ran in the terminal.

The CLI benchmark completed 100,000 movement and redraw events in 2,685 ms with 68,784 scratch bytes and 3,641 retained frame bytes. In one 64-key terminal run per viewport on a 10 MiB file, the 95th percentile was 0.164 ms at 80×24 and 0.247 ms at 160×50. These times exclude physical display latency.

**Windows at `00f2044`.** The console and desktop cross-builds passed executable format, subsystem, resource and system DLL checks. Wine 8 passed private state, plugin worker, console write, authenticated session, desktop input, undo and capture checks. Native Windows remains unverified.

**GTK at `00f2044`.** Both the build and the installed app passed under Xvfb. The checks covered Alt-click, menu undo, a late paste, native input and tree, resize, clipboard, save, undo, redo, quit and a 1080×655 capture. The packaged executable matched the build byte for byte and by SHA-256.

### Rust colors during typing and paste

At `61b2ce2`, K1 reuses colors for some edits inside a Rust token. Structural commands still request an up-to-date parse. A [regression check](../tests/project.k1) inserted `界` into a function name, verified the parser returned `de界mo`, then undid the edit and verified `demo`.

The [source comparison](../tests/parity/syntax_views.py) resolved seven differences and matched all 115 styled screens. It tested individual keystrokes, a burst of text and bracketed paste with automatic completion disabled so the popup could not hide the source. Seven pinned Rust tests passed.

### Listing and watching directories in Lua

At `03dc752`, directory listings and nonrecursive watches share filtering, ordering and file types. When a plugin watches a directory through a symlink, callbacks keep the path the plugin used. Each worker starts at most four scans at a time.

On Apple Silicon, 25 [directory cases](../tests/parity/plugin_directory.py) matched Rust Red on 26 Lua replies. One reply summarized 12 simultaneous requests. Thirteen focused sanitizer checks and 57 process tests passed. The [invalid filename test](../tests/plugin_directory_test.py) was skipped on Mac because the APFS volume rejected the invalid UTF-8 name at creation.

The Apple Silicon archive at `03dc752` passed 330 tests per runtime configuration, 22 keyboard cases, 63 terminal replays, the desktop build and benchmarks. Of 397 process tests, 396 passed and the Linux-only test was skipped.

**Debian x86-64 under QEMU.** The invalid filename case passed. Both ordinary and optimized builds passed 330 runtime tests. All 63 terminal replays passed. The first process run passed 395 of 397 tests. Two timed out at “Loading agent” before any provider activity.

Six traced runs of the same binary (SHA-256 prefix `94b0c0c5`) measured startup between 1.216 and 3.217 seconds. At `91dbda4`, only the [activity test](../tests/agent_activity_test.py) changed. It now waits for the first prompt or an explicit worker failure. All three focused tests passed four times each on Mac and Debian.

The full Debian retry used the same binary and passed all 397 process tests in 272.273 seconds, 330 sanitized tests and 63 terminal replays. The package checksum and installed smoke test passed. The installed terminal repeated all 63 replays successfully.

### Git status in Lua plugins

At `dd41f27`, a Lua worker owns each Git status request. A separate helper indexes the result. Cancelling a request or reloading the plugin stops both the helper and Git. After rechecking the checkout and index, K1 can reuse up to 16 successful listings for 250 ms. Large checkouts skip the cache.

On Apple Silicon, 17 [Git status cases](../tests/parity/git_status.py) matched Rust Red on 23 styled screens and 20 Lua results. They covered linked checkouts, ignored paths, cancellation, failures and replies arriving out of order. The 13 plugin scenarios and 39 bundled tests passed. Process runs covered 42 tests and a focused set of 35. Twelve sanitizer checks passed.

**Time to display a 1,200-file summary.** Seven runs per build alternated order while a Debian guest was running. Timing started with `:ChangesSummary` input and stopped at “summary ready” in the terminal stream. The median was 7,903.18 ms on the K1 development build before the pipe change, 249.11 ms afterward and 306.99 ms on Rust Red.

Each run checked the 1,200 file and index key counts, the first and last paths, one middle entry’s status and the use of a single Git process. This measures the local fixture only. Physical display time and the full NeoTree workflow remain outside this comparison.

**Platform checks at `dd41f27`.** Apple Silicon passed 328 tests per runtime configuration, 395 process tests, 22 keyboard cases, 63 terminal replays, the desktop build and benchmarks. The hidden AppKit test checked the caret, draft, undo, accessibility and a 1080×680 frame. The Windows x64 build passed file, worker, private console, authenticated session and desktop checks under Wine 8, including undo, the project tree and a 1072×634 frame. Separately, 31 pinned Rust tests passed for Git status, Lua JSON and location previews.

The packaged GTK app passed under Xvfb in Debian x86-64 under QEMU. The run checked the packaged binary against the build (SHA-256 prefix `c54bdf1d`), then exercised input, clipboard, save, resize, undo, redo and frame capture.

### Preserving JSON values in Lua plugins

At `ae9d285`, K1’s [standard JSON decoder](../services/lua-json.k1) places values directly on the Lua stack without new native C code. Lua plugins can distinguish `null`, an empty array and an empty object. The [comparison](../tests/parity/plugin_json.py) matched Rust Red on 18 round trips, 43 decoder errors and 14 Lua value checks. Cases included large integers, decimal rounding, Unicode escapes, sparse tables and source locations in errors.

Four helper cases, 12 event histories and 87 styled window-bar screens also matched. An Apple Silicon archive at this revision passed 324 tests in each ordinary, optimized and sanitized build, 393 process tests, 22 keyboard cases and 63 terminal replays. The desktop build and benchmarks passed.

### Opening changed files in Helix

At `0cf81d3`, press `Space g` to list tracked changes and untracked files. Type to filter, use `Ctrl-F` and `Ctrl-B` to page the preview, then press `Enter` to open a file. `Ctrl-O` returns to the previous selection. A preview scans up to 8 MiB to locate its starting line.

The [changed-file comparison](../tests/parity/changed_files.py) matched 346 styled screens, 341 Git index snapshots and 346 working-tree checks across 51 cases. It verified two saves through edit and undo, ignored a delayed scan after cancellation and reached entry 549 where navigation had previously stopped at 499.

An earlier run matched 339 of 340 screens. Random parent directory names changed which paths matched the filter. The final run used separate fresh repositories at the same path and normalized only the spinner phase. Eight sanitizer checks and 29 workspace and prompt process tests passed.

The frozen build also matched 42 diagnostic screens, 167 reference screens and 73 messages, 231 symbol screens and 142 messages, and both symbol saves. The language-server suite matched 877 screens, 160 requests and 68 saves, with six cursor corrections checked separately. Git checks repeated 208 dashboard screens, 205 index comparisons, 58 hunk screens and indexes, and two saves.

**Apple Silicon at `0cf81d3`.** The frozen build passed 323 runtime tests per configuration, 393 process tests in 138.433 seconds, 22 keyboard cases and 63 terminal replays. The desktop build passed. The CLI completed 100,000 movement and redraw events in 2,101 ms, with 68,784 peak scratch bytes and 3,641 retained frame bytes.

One [terminal run](testing.md#measure-interactive-work) per viewport typed 64 characters into a 10 MiB file. At 80×24 the median was 0.120 ms and the 95th percentile was 0.191 ms. At 160×50 they were 0.168 ms and 0.207 ms. Timing stopped at terminal output and excluded physical display time.

**Debian at `0cf81d3`.** The first process run passed 392 of 393 tests. One timed out at “Loading agent” before sending events. The same binary (SHA-256 prefix `91f73478`) passed eight unchanged retries on Debian. The case also passed 12 times on Mac.

The Agent check passed on the first full retry. A separate release-notes test read the mock browser’s log before it had written the URL. At `6daae0e`, only the [test](../tests/release_notes_test.py) changed. It now waits for the complete line. Two release checks passed eight times on Mac and four times on Debian.

The second full Debian retry used the same `0cf81d3` binary and only that updated test file. After four repetitions of the two release checks, it passed 63 terminal replays, all 393 process tests in 297.805 seconds and 323 sanitized tests. Package verification and all 63 installed replays passed.

### Waiting for the RPC picker to finish

On Debian under QEMU at `a7b25c8`, the ordinary and optimized builds each passed 318 runtime tests. The process run passed 391 of 392. The test queried `RpcLastEvent` while the picker was still busy.

At `376d5db`, the [test](../tests/plugin_test.py) waits for the [plugin fixture](../tests/rpc-hello/plugin.py) to acknowledge the request and checks the selected Beta item ID before reading storage. Both focused RPC checks passed eight times on Mac and four times in the same Debian guest.

**Full Debian retry.** Both runs used the same `a7b25c8` binary (SHA-256 prefix `a8a1ac8e48ab`). Only those two test files changed. All 392 process tests then passed in 257.9 seconds, along with 318 sanitized runtime tests and 63 terminal replays. The package passed verification and its installed terminal repeated all 63 replays successfully.

### Default options and palette shortcuts

At `ec9f40a`, `:set rnu` and `:set nornu` toggle relative line numbers. Use `:wrap` and `:nowrap` for wrapping. To enable extra forms such as `:set wrap?`, `:set ro` and `:set tabstop=2`, add `k1_set_options = true` at the top of the configuration. The [option comparison](../tests/parity/set_options.py) matched 64 styled screens and four saves. Rejected commands left the editor settings unchanged. The 87 existing Ex checks passed again.

At `fe83d8c`, the Helix palette shows native Helix bindings while keyboard help retains configured shortcuts. The renderer now handles translucent colors and missing theme values. Before the fix, the filtered palette matched Rust Red in two of 134 themes. The [expanded comparison](../tests/parity/command_views.py) matched all 268 full screens across the 134 themes, one with the palette open and one after Escape. A separate run matched 120 styled command, search and shortcut screens.

The focused checks covered 24 palette replacements and 50 previews. Nine sanitizer checks, 51 process tests and 173 pinned Rust tests passed.

### Vim and Helix notices

At `a7b25c8`, the [notice comparison](../tests/parity/helix_views.py) matched 112 additional screens, including empty selections, invalid searches, unbound keys, macro feedback and Escape. All 14 groups in the combined editor and [wheel](../tests/parity/helix_wheel.py) rerun passed. The focused run passed 26 sanitizer checks and 36 process tests.

### Finding references while the language server is busy

At `48a54af`, subscribed Lua workers receive progress grouped by server and token. At `28d432e`, Vim’s `Space k` opens Find References in the bundled Lua picker. The [local comparison](../tests/parity/references.py) matched 167 styled screens and 73 protocol messages against Rust Red. It covered cross-file jumps, filtering, including or omitting declarations, two simultaneous progress tokens, cancellation and retries.

**An intermittent third request.** All 231 [symbol screens](../tests/parity/symbols.py) matched, but after an invalid response Rust sometimes issued three requests where K1 issued two. When the client attached immediately, the first movement could trigger an extra window layout event. At `6073788`, the driver waits for both startup requests before attaching and still compares the complete protocol log.

With that driver and the frozen `28d432e` build, the 28-screen, 13-message group passed five times. All 16 symbol, reference and event groups then matched at `fe83d8c`. The Apple Silicon run at `6073788` passed 320 tests per runtime configuration, 393 process tests, 22 keyboard cases and 63 terminal replays, plus the desktop build and benchmarks.

**Desktop checks.** The frozen `6073788` AppKit build passed native text input, Alt-click with two carets, undo, rejected cut, draft editing, late paste, accessibility bounds, command focus, project tree and a 1080×680 capture.

**Windows under Wine.** The x64 cross-build at `4d3221a` used the editor code from `fe83d8c`. The checks verified DLLs, resources and executable subsystems. Under Wine 8 in the Debian guest, the console and desktop passed private file, input, write, exit, self-check, plugin, authenticated session, undo and 1072×634 capture checks. Native Windows execution remains open.

**Opening the picker.** Two development builds differed only in whether they used the worker-local helpers from `92eeb2e`. The local fixture returned 100 references and 99 after filtering. The trial used 12 opens per build and reversed the order for the second round. The median time to the complete terminal grid with the spinner gone was 168.28 ms before the change, 62.76 ms with local helpers and 103.99 ms in Rust Red. This measures terminal output for this fixture and excludes physical display time.

The frozen Apple Silicon build at `28d432e` passed 318 tests per runtime configuration, 392 process tests, 22 keyboard cases and 63 terminal replays, plus the desktop build and benchmarks.

### Lua text helpers and overlays

At `92eeb2e`, the plugin worker handles text helpers locally. In the [worker test](../tests/catalog_test.py), 512 calls to lowercase text left only three operations for the editor, in order. The plugin read a buffer, moved the cursor and displayed a message. Local calls still count toward the limit. The worker rejected call 4,097. The initial 54 process tests passed, followed by three focused checks including the new limit case and the stale handler guard.

At `ac967f5`, four [Lua text cases](../tests/parity/plugin_helpers.py) matched Rust Red on return values, call histories and four styled terminal screens. They covered trimming Unicode whitespace, context-sensitive lowercase and byte offsets inside a UTF-8 character. Five sanitizer checks and 34 process tests passed.

At `36a9a55`, overlays and window bars share color and text styling. The [overlay comparison](../tests/parity/overlays.py) matched 64 screens across clipping, alignment, resizing, themes and spinner phases. Replacing an overlay kept its drawing order. A late update could not reopen a removed overlay. The shared rendering check also matched 87 window bar screens. The [lifetime test](../tests/plugin-overlays.k1) ran 32 cycles. Twelve sanitizer checks and 57 process tests passed.

### Sharing a language server across subdirectories

At `f8acebc`, a file in an unmarked subdirectory reuses the workspace language server when no project marker matches. External formatters still fall back to the file’s parent directory. The [regression test](../tests/language_test.py) previously started two servers. It now records one initialization and two document opens. Ten sanitizer checks and 27 language and formatter process tests passed.

### Where Helix edits after wheel scrolling

At `970cb6e`, wheel scrolling preserves an existing Helix selection. The cursor and status line identify the text that the next key will edit. When the target scrolls offscreen, K1 hides the cursor.

In the [Rust #536 reproduction](https://github.com/codersauce/red/issues/536), `6j` selected line 7. After two wheel notches, Rust Red displayed a second cursor on line 10. Both editors edited line 7. In a fresh file with no selection, the same wheel input moved the edit target to line 10 in both editors.

The [29 development cases](../tests/parity/helix_wheel.py) matched 193 screens and checked 57 intentional display corrections separately. All 60 saves matched byte for byte, including undo and redo. Twelve sanitizer checks and 37 Python tests passed.

A fresh Apple Silicon build at `970cb6e` repeated the same 193 matches, 57 corrections and 60 saves. It passed 311 tests per runtime configuration, 389 process tests, 22 keyboard cases and 63 terminal replays. The desktop build and benchmarks passed.

**Debian x86-64 under QEMU.** At `970cb6e`, the ordinary and optimized builds each passed 311 runtime tests. The run also passed 389 process tests, 63 terminal replays and 22 keyboard checks. The first sanitizer run passed 310 of 311. The two-window completion test had compared a parsed preview with one that timed out.

The [revised test](../tests/helix-completion.k1) at `092e089` holds parser availability constant within each run. Two, one and zero Markdown indexes yielded 26, 25 and 24 live arenas respectively. With only this test updated on the frozen Linux snapshot, all 311 sanitizer tests passed. Package verification, the installed self-check and all 63 installed replays passed.

**Gutter width.** At `9f615f2`, eight lines with a final newline and nine lines without one reserve the same width for line numbers. The [gutter test](../tests/scroll.k1) checks when adding a digit widens the gutter and how undo restores it. Two extra cases matched 16 Vim and 16 Helix screens, with four separate Helix cursor corrections and four matching saves. The focused run passed 21 sanitizer checks including Felix and 49 process tests.

### Vim scrolling in split windows

At `6a2a677`, all 317 [styled Vim screens](../tests/parity/scrolling.py) matched Rust Red across 36 cases. The comparison covered line and page counts, margins, wrapping, wide characters, jump history and mouse-wheel input. It also checked that pressing an unbound Page key leaves a pending count intact.

Four focused sanitizer checks, 62 process tests, all 1,263 per-key states and version 5 session checks passed. A frozen Apple Silicon export passed 308 runtime tests per build mode, 389 process tests, 22 keyboard cases and 63 terminal replays, plus the desktop build and benchmarks.

**Detached sessions.** At `e26c0e6`, the [reconnect check](../tests/parity/ssh_loss.py) waits for the provider’s reply and child process exit before attaching again. A [draft check](../tests/agent_prompt_test.py) waits for the complete prompt and draft in the same frame. Three focused tests passed six times each on Mac against `728b7c7`.

**Debian retry at `728b7c7`.** After two stalls and nine Agent timeouts, the retry used the same guest binary and three updated test files from `e26c0e6`. All nine cases passed twice in isolation. With the original timeouts, the final run passed four repetitions of the early prompt and disconnect pair, 63 terminal replays, 389 process tests and 302 sanitized runtime tests. Package verification passed and the installed terminal passed all 63 replays.

### Cursor positions in queued Lua callbacks

At `c70e391`, a Lua callback sees the cursor position for its own movement even when several keys arrive together. In `é🌊wave`, the accent is a separate code point. Just before the `w`, the editor counts two graphemes, the language server counts four UTF-16 units and the buffer counts seven UTF-8 bytes.

On Apple Silicon, the [plugin comparison](../tests/parity/plugin_events.py) matched 12 movement histories and 24 styled screens. It checked three snapshots during each callback, then queried the live cursor, viewport and windows. Seven sanitizer checks and 57 process tests passed. The editor rerun matched 251 screens and checked two startup frames and five cursor corrections separately. Both directions of the version 5 session protocol passed.

A frozen Apple Silicon export at `c70e391` passed 305 tests per runtime configuration, 389 process tests, 22 keyboard cases and 63 terminal replays. The desktop build and benchmarks passed. The Windows x64 console and desktop cross-builds passed under Wine, including private console input, file writes, worker startup, authenticated session shutdown and undo.

### Navigating symbols from the window bar and pickers

At `aedd6c1`, a [local symbol server](../tests/symbol_lsp_fixture.py) held and reversed replies after an edit. Both editors matched on 98 styled breadcrumb screens and 64 ordered protocol messages after initialization. A jump beyond an emoji used the server’s UTF-16 position. Replacement and undo produced two identical saves across editors.

The focused run passed 20 process tests and five sanitizer checks, including 40 [stale server and revision cycles](../tests/plugin-symbols.k1). An earlier build passed 29 Rust reference tests and 56 service and plugin tests before the final refactor.

At `5507844`, use `Space s` in Helix for document symbols or `Space S` for workspace symbols. The [picker comparison](../tests/parity/symbols.py) matched 133 additional screens and 78 messages across filters, nested guides, split previews and jumps. It accounted for temporary paths and connection-specific request IDs. Another 53 process tests and four sanitizer checks passed.

A frozen Apple Silicon export at `5507844` passed 304 tests per runtime configuration, 389 process tests, 22 keyboard cases and 63 terminal replays. The desktop build and benchmarks passed.

### Breadcrumbs, indent guides and split windows

At `01948f5`, the [editor comparison](../tests/parity/editor_views.py) ran with the bundled Lua breadcrumb and indent guide plugins. Both editors matched on 251 full styled screens and three saves. A replacement after shifting indentation and two successive undos produced identical bytes.

Seven more screens had separate checks. Five verified the [Vim cursor correction](https://github.com/codersauce/red/issues/535) after an indentation shift. In nine launches the last visible guide row varied on first attachment in Rust Red. For those two startup screens, K1 had to match the entire Rust grid at the same position after scrolling away and back.

The focused checks also passed 1,263 per-key states, 117 Vim completion screens, 442 Helix completion screens, 79 requests and 65 saves. The Git hunk comparison repeated all 58 screens and index checks plus two saves. Eight sanitizer checks passed.

**Full Mac run.** Four failures led to `b7dfa5b`, which exposed visual selections to accessibility and removed empty rows when the bar plugin was inactive. Eight focused sanitizer checks and two process tests passed. The full rerun uncovered additional Agent split and draft regressions.

**Window bars at `9a85b20`.** Both editors matched on 87 [styled Lua bar screens](../tests/parity/window_bars.py), including clicks on clipped text and both cells of a wide glyph. The sanitizer run exercised 32 split cycles. The [inline comparison](../tests/parity/inline_prompt.py) matched 145 screens, including a reopened draft, plus 12 style checks. The four earlier regressions passed six consecutive reruns. All 1,263 per-key states, 49 related tests and 31 plugin tests passed.

The [version 5 session checks](../tests/parity/wire.py) passed in both directions. The Rust client Alt-clicked the first source row with and without a breadcrumb bar. After reconnecting, edits reached both carets and left disk bytes unchanged. AppKit input and accessibility checks passed.

**Follow-up at `a6bece0`.** A full run caught a startup message change and a split check that ran before both bars appeared. Restricting quiet startup to Lua sources and waiting for both bars fixed those cases across six reruns. A frozen Apple Silicon build passed 300 tests per runtime configuration, 389 process tests, 22 keyboard cases and 63 terminal replays, plus the desktop build and benchmarks.

**Replay timing.** The Debian run at `9a85b20` stopped at 62 of 63 replays on `tabs-smart`. In all 18 traced attempts, the driver sent input before the first frame finished. At `728b7c7`, the [driver](../tests/replay.py) waits for the startup and input frames to finish. The same guest binary then passed 36 traced replays and the full 63-case terminal suite. This retest covered the build only.

A frozen Apple Silicon export at `728b7c7` passed 302 tests per runtime configuration, 389 process tests, 22 keyboard cases and 63 terminal replays. The desktop build and benchmarks passed.

### Inspecting and staging local Git changes

At `ca1efcf`, open the bundled dashboard with `Space G` or `:GitDashboard`. Press `Tab` to inspect the patch. In the file list, `s` stages a file. In the diff it stages a line. Use `u` to unstage the corresponding change. Set `k1_git_commands = true` to restore the earlier K1 picker and shortcuts.

The [dashboard comparison](../tests/parity/git_dashboard.py) used 32 temporary local repositories. All 208 styled screens and 205 Git index comparisons matched Rust Red. All 208 checks of working files found the original bytes intact. Twelve sanitizer checks, 54 process tests and the Agent history comparison also passed. These trials covered local operations without remotes. The [range comparison](#reviewing-both-sides-of-a-git-change) followed separately.

**Reusing the diff parser.** At `09e19d2`, each workspace keeps one parser for both sides of a patch. The [test](../tests/workspace-rows.k1) refreshed the before and after views 32 times and checked cleanup. In five sanitizer runs on Apple Silicon, the median time for that test fell from 1,139.8 ms at `ca1efcf` to 17.4 ms. All 208 dashboard screens, 205 index comparisons and 208 working file checks still matched.

**Hunks in the editor.** At `83d4a2f`, use `]h` and `[h` to visit changed sections. Use `Space h s` to stage a hunk and `Space h u` to unstage it. Both editors matched on 58 [hunk screens](../tests/parity/git_hunks.py), 58 Git index snapshots and two saves covering deletion and undo. A rejected patch left the draft and index intact.

**Input and redraw regressions.** Full runs exposed redraws before Escape finished decoding, missing colors in Learn and stalls between small pipe reads. At `ee95191`, the terminal waits for Escape decoding and the practice view receives the frame colors. At `a22d0d0`, the editor drains active plugin pipes without waiting a full idle interval between reads.

On Apple Silicon, an archive of `a22d0d0` passed 294 tests per runtime configuration, 389 process tests, 22 keyboard cases and 63 terminal replays, plus the desktop build and benchmarks. The earlier Debian run at `09e19d2` exposed the Learn color issue.

Debian x86-64 under QEMU passed the same runtime, process and keyboard counts at `a22d0d0`. The first terminal run stopped at 62 of 63 when `tabs-mixed` timed out on exit. After verifying the binary’s checksum, the same case passed 12 repeats. All 63 replays then passed against both the build and the installed package.

### How the Windows build works

[Issue #7](https://github.com/fcoury/red-k1/issues/7) asked how the port builds for Windows when the pinned K1 release lacks a Windows target. The [build notes](testing.md#how-red-targets-windows) at `15da40c` explain the patch to a separate compiler checkout, the MinGW-w64 cross-build and the Win32 adapters. The Wine checks cover GNU binaries. Native Windows execution and the MSVC target remain open.

The [K1 wishlist](../meta/k1_wishlist.md) at `2c6e844` records four requests to replace local workarounds. They cover a Windows x86-64 GNU compiler target, a Win64 runtime, Unicode arguments and paths, and directory notifications through `std/watch`. Each request links to the workaround and gives a check for its replacement.

### Lua processes and directory watches

At `e089c8d`, each plugin worker owns its child processes and directory watches. The [process tests](../tests/plugin_process_test.py) checked that an unconfigured plugin could not reuse another plugin’s grant, raw output preserved NUL bytes and UTF-8, and all 180 records arrived in order before exit.

Debian x86-64 under QEMU passed 291 tests per runtime configuration, 389 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package passed all 63 replays again. A separate Windows build with other changes also passed read-only attribute and watch metadata checks under Wine.

### Status line colors and labels

The first 125 [status line comparisons](../tests/parity/statusline.py) all differed from Rust Red. At `fa13e21`, all 147 matched, including characters, foregrounds, backgrounds and styling on blank cells. Hiding one section now keeps the other sections in their original color slots. The run also checked saving the layout to TOML, cancelling changes and all 42 diagnostic screens.

At `c4e911b`, translucent diagnostic badges blend against their own section’s background. The diagnostic status line then matched in **all 134 bundled themes**, up from 120. The expanded suite matched 198 lines including the earlier 147. It also covered read-only files, language-server and formatter names and nearby declarations.

- **At `fa13e21`**, Apple Silicon passed 287 tests per runtime configuration, 380 process tests, 22 keyboard cases and 63 terminal replays. The desktop build and benchmarks passed.
- **At `c4e911b`**, 55 process tests and four [status line tests](../tests/statusline.k1) under the sanitizer passed. The Windows x64 build passed its Wine checks, including the read-only attribute. Debian x86-64 under QEMU passed 289 tests per runtime configuration, 380 process tests, 22 keyboard cases and 63 terminal replays. The installed package passed all 63 again.

### Editing the layout and showing plugin status

Use `:statusline` to preview the layout. Press `s` to save or `Esc` to cancel. At `fbe2b63`, the [layout comparison](../tests/parity/settings_ui.py) matched 166 full styled screens and eight byte-identical TOML files on Apple Silicon. Cancelling wrote nothing. The checks covered scrolling, resizing, F1 and mouse actions. Both directions of the version 5 session protocol passed.

At `31a462c`, two [local RPC plugins](../tests/parity/rpc_status.py) matched Rust Red on 42 replies and 50 styled status lines. A malformed request removed only the offending plugin’s text. The tests also checked ordering, narrow terminals, repeated clears and disconnects. Apple Silicon passed 54 process tests and five sanitizer checks, including 20,000 status replacements. The macro and layout comparisons passed again.

**Packages at `fbe2b63`.** Apple Silicon passed 289 tests per runtime configuration, 380 process tests, 22 keyboard cases, 63 terminal replays, the desktop build and benchmarks. The CLI, ZIP and DMG passed local signature checks. The mounted app passed input and frame capture. Intel Mac packages were inspected without launching them. On Debian under Xvfb, the packaged GTK app passed its smoke test with a verified binary hash and captured frame.

### Jumping to diagnostics in another file

At `e7e3e3d`, use `]d` and `[d` to move between diagnostics. In Vim, `Space d` opens workspace diagnostics, `Space D` filters to errors and `D` shows details for the current line. The details card is limited to 128 KiB.

On Apple Silicon, 22 [diagnostic scenarios](../tests/parity/helix_language.py) matched Rust Red on 149 shared screens and four saves. Three additional frames checked the [Vim cursor correction](https://github.com/codersauce/red/issues/535) separately. After a jump to an unopened file, `x` deleted the `m` in `main`. Undo restored it, and the original file stayed unchanged.

The repeat runs matched 42 styled diagnostic screens, 324 Helix screens, 100 key hint screens and 1,263 per-key states. Ten sanitizer checks and 30 process tests passed.

At `e7e3e3d`, Apple Silicon and Debian x86-64 under QEMU each passed 285 tests per runtime configuration, 380 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package passed all 63 again. The Mac desktop build and benchmarks passed. The Windows x64 cross-build passed file, private session, console and desktop input checks under Wine, including undo and a project tree capture.

### Applying a code action across two buffers

At `2b0cea1`, open code actions with `Space .` in Vim or `Space a` in Helix. The picker keeps the original server identity and document revisions. If a target changes before selection, K1 rejects the entire edit.

The [two-buffer test](../tests/code-actions.k1) replaced the second buffer’s server 19 times. Each rejection left both texts and undo histories intact. With both targets current, one action changed both buffers. Undo restored each file independently.

The [local server comparison](../tests/parity/helix_language.py) matched 126 screens, 23 requests and 22 saves. The fixture recorded two command requests without executing either command. Five sanitizer checks and 30 process tests passed.

### Formatting a document and renaming a symbol

At `2465078`, press `Space r` to rename a symbol in Vim or Helix. Format the document with `Space f` in Vim or `Space =` in Helix. To enable K1’s extra commands such as `:format`, `:rename` and `:LspStart`, set `k1_lsp_commands = true` at the top level of the configuration.

On Apple Silicon, the new [language-server cases](../tests/parity/helix_language.py) matched Rust Red on 190 screens, 19 requests and 28 saves. They exercised the default bindings with the extra commands disabled, multiline paste into the single-line rename field, cursor movement during delayed formatting, failed requests and undo.

At `2465078`, Apple Silicon and Debian x86-64 under QEMU each passed 280 tests per runtime configuration, 380 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package repeated all 63 successfully. The Mac desktop build and benchmarks passed.

### Hover help and the Vim edit position

At `dc2da51`, use `K` in Vim or `Space k` in Helix to open language-server help. The [hover comparison](../tests/parity/helix_language.py) matched Rust Red on 155 screens, 44 requests and six saves. It covered scrolling, links, delayed replies, narrow windows and splits.

**Three additional frames checked a cursor correction.** After following a type link, [Rust Red could draw the block on the wrong character](https://github.com/codersauce/red/issues/535). In `bar()`, the block appeared over `(`, but `x` deleted `b`. K1 showed the block on `b`. Both editors wrote `ar()` and restored the same original bytes after undo.

The focused run passed 29 process tests, six sanitizer checks and 24 [hover card lifetime cycles](../tests/hover.k1). Repeat comparisons matched 26 release controls, 30 command screens, 144 inline prompt and style checks and 96 annotation screens.

At `dc2da51`, Debian x86-64 under QEMU passed 278 tests per runtime configuration, 380 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package passed all 63 again. The Windows x64 cross-build and private console and desktop checks under Wine passed. Native Windows validation remains open.

### Previewing Helix completions across panes

At `cf2cb7c`, a multiline completion preview moves the Markdown table below it in both panes. Moving between candidates leaves the undo history alone. If a server’s extra edit overlaps a second cursor’s replacement, K1 rejects the conflicting batch. The [preview](../services/completion-preview.k1) limits the visible slice to 1 MiB.

The [comparison against Rust Red](../tests/parity/helix_completion.py) matched 222 screens, 26 requests and 24 saves, including cancellation and undo. The focused run passed 22 process tests and 42 sanitizer checks, including eight Felix suites. The [lifetime check](../tests/helix-completion.k1) repeated 24 preview cycles.

**Linked snippet fields.** At `2d0ff5c`, typing in one field also updates its mirrors at both cursors. A single undo restores the original text. Five additional cases matched 67 screens, 35 requests and ten saves across light and dark themes. Thirteen sanitizer checks and 22 process tests passed.

**Repeat and Tab.** At `2db2118`, `.` repeats the text of an accepted completion locally without requesting it again. In code, `Tab` can jump to the end of a syntax node. Undo restores the selections present when the first edit occurred.

**Removing a cursor.** At `072bfa6`, clicking to remove a secondary cursor invalidates a pending preview even if the primary caret stays put. The [regression test](../tests/helix-completion.k1) pressed Enter and checked that the old suggestion changed neither text nor undo history. Thirteen sanitizer checks and 18 process tests passed.

At each revision the four runs covered 43 completion cases. All 442 styled screens, 79 requests and 65 saves matched Rust Red. The screen count includes the earlier 289.

At `072bfa6`, Apple Silicon and Debian x86-64 under QEMU each passed 276 tests per runtime configuration, 380 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package passed all 63 again.

### Signature help in Vim and Helix

At `a6d5dbf`, Insert mode can show a function’s parameters, emphasize the current argument and cycle through overloads. To request help manually, press `Ctrl-K` in Vim or `Alt-K` in Helix. Separate request IDs keep late signature replies from replacing newer results.

- The expanded [language-server suite](../tests/parity/helix_language.py) matched 257 styled screens, 74 requests and eight saves against Rust Red. Signature cases disabled automatic completion to isolate the popup. A [later comparison](#previewing-helix-completions-across-panes) covered Helix completion previews.
- With an installed [clangd](../tests/parity/clang_completion.py), all 28 screens matched in each of the default asynchronous and `--sync` runs. The active argument changed at the comma in `add(11, 31)`. Undo restored the diagnostic, redo cleared it and each editor saved the same bytes to a second file.
- The [lifetime test](../tests/signature-help.k1) replaced results 64 times. Six focused sanitizer checks and 30 process tests passed.

At `80239e2`, completion and other language-server replies began sharing a check that the target document and window still match. All 33 server completion screens and 152 language screens matched. Ten sanitizer checks and 22 process tests passed.

At `a6d5dbf`, Apple Silicon and Debian x86-64 under QEMU each passed 272 tests per runtime configuration, 380 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package also passed all 63. On Apple Silicon, all 324 Helix screens and four saves matched. AppKit and the Windows x64 cross-build under Wine passed their checks. Debian under Xvfb verified the GTK package hash and ran the hidden-window smoke test on both the build and the extracted app.

### Helix language-server navigation

At `fd0f47a`, Helix ties requests to the window and selection that issued them. The [local server comparison](../tests/parity/helix_language.py) held replies across edits, cursor movement and split replacement. It covered document highlights, range formatting, five jump commands (`gd`, `gD`, `gi`, `gy` and `gr`) and previews when the server returned several destinations.

Both editors matched on 152 styled screens, 33 request payloads and four saves. Undo restored the original bytes. All 1,263 per-key states matched. The focused run passed 42 process tests, seven sanitizer checks and three syntax checks.

Completion comparisons matched 117 word screens, 33 server screens, eight saves and six requests. The Agent language-server comparison matched 192 replies, 20 screens and 43 rename messages.

At `fd0f47a`, Apple Silicon and Debian x86-64 under QEMU each passed 268 tests per runtime configuration, 380 process tests, 22 keyboard cases and 63 terminal replays. Linux verified the package digest and repeated all 63 replays after installation. The Mac desktop build and benchmarks passed.

### Rust highlighting and cursor placement

At `7f36e0d`, Rust highlighting uses the pinned Tree-sitter query. For large files, a temporary parse can color the visible rows without supplying a partial tree to editing commands.

All 75 [source screens](../tests/parity/syntax_views.py) matched Rust Red, including colors, font styles, bracket pairs and cursor cells. One case jumped to line 3,141 of a 6,000-line Rust file, renamed a function and undid the change. The repeat comparisons matched 90 search screens, 33 completion screens, eight saves, six completion requests and 42 diagnostic screens.

**Typing in a 1 MiB Rust file.** Five alternating [terminal trials](../tools/latency.py) typed 64 distinct characters per run and verified the exact saved bytes. The table reports the median of the five per-run medians. Each key was timed until its glyph arrived on the terminal stream. Physical display time is excluded.

| Terminal | K1 before caching | K1 with viewport parsing | Rust Red |
| --- | ---: | ---: | ---: |
| 80×24 | 10.862 ms | 0.729 ms | 0.516 ms |
| 160×50 | 10.936 ms | 1.332 ms | 1.806 ms |

The K1 timings came from development builds before the counted `G` fix. They cover this workload only. A separate build combining `7f36e0d` with initial language-server changes passed AppKit, Wine and packaged GTK smoke checks, including the GTK package hash under Debian Xvfb. The Rust file-type glyph was missing from the status line on macOS.

At `82b5847`, [AppKit](../desktop/window.m) selected a font that contains the missing glyph. Strict signature verification and the hidden-window smoke test passed. Comparing the two 1080×680 captures showed that every changed pixel fell inside the glyph’s 11×15 area.

At `0b1592d`, the [undo regression](../tests/project.k1) also checks that the restored Rust breadcrumb, keyword and function name appear with the expected styling.

### Helix clipboard transfers and prompt history

Use `Space y` to copy all selections, `Space Y` for the primary selection and `Space R` to replace them. At `97c516a`, [session checks](../tests/session_test.py) verified that a rejected, expired or disconnected clipboard request could not complete a cut later. A [lifetime test](../tests/helix-clipboard.k1) repeated 64 cycles of retaining and retiring copied fragments.

At `62822c9`, the prompt comparison matched 59 search and register screens plus 12 paging screens, including navigation through 35 candidates. At `a481dc8`, the editor checked the clipboard again before adding search history. If another application changed the clipboard while the prompt was open, the new contents survived.

| [In-memory comparison](../tests/parity/helix_clipboard.py) | Matching screens | Ordered clipboard operations |
| --- | ---: | ---: |
| `6eb178a` across 38 cases | 315 | 135 |
| `a481dc8` across 28 cases | 268 | 117 |
| `97c516a` | 188 | 65 |

At all three revisions a private terminal matched 15 frames, four decoded OSC 52 clipboard writes and two saves. **No live desktop clipboard was used.** The terminal capture confirms the bytes sent. Delivery to the system clipboard depends on the terminal.

At `6eb178a`, nested macros pause for clipboard replies. A denial stopped playback without changing the document or moving the cursor across 48 cycles. Physical `F12` stays unbound by default. To opt into copying between Helix registers, set `keys.normal.F12 = "FelixCopyBetweenRegisters"`. At `8c651f0`, `Ctrl-R` again performs redo with multiple Vim cursors.

- **At `97c516a`**, 71 process tests and 22 focused sanitizer checks passed. Debian x86-64 under QEMU passed 262 tests per runtime configuration, 379 process tests, 22 keyboard cases and 63 replays, including the installed terminal. AppKit, GTK including the packaged build, and Windows under Wine passed rejected-cut checks before the final change to shared polling.
- **At `8c651f0`**, Apple Silicon and Debian x86-64 under QEMU each passed 264 tests per runtime configuration, 380 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package passed all 63 again. AppKit and Wine smoke tests passed.

### Keeping Helix selections on the right words after a reload

An external edit followed by `:e!` could move two selections onto surrounding text. At `cf45429`, the [reload comparison](../tests/parity/helix_reload.py) selected both occurrences of `foo`, inserted text around them on disk and replaced only those two words with `BAR`. Both editors matched on 32 styled screens and all ten saves, including undo, automatic reloads, separate panes and CRLF files.

**After a large rewrite, check the selection count.** If comparing revisions exceeds the time, memory or edit budget, K1 drops ambiguous ranges before another edit can overwrite unrelated text. The [reload tests](../tests/helix-reload.k1) covered that fallback and 500 randomized replacements.

The focused run passed 104 process tests and 22 sanitizer checks. The Agent language-server comparison matched 192 replies, 20 frames and 43 protocol messages. The write comparison matched 103 replies, 58 screens and 15 file checks.

At `b3a03ac`, opening selected paths and moving panes preserve each pane’s selections and visit history. The expanded [Helix comparison](../tests/parity/helix_views.py) matched 253 screens and four saves. All 1,263 per-key states, 29 window screens and the reload comparison matched again. The focused run passed 34 process tests and 18 sanitizer checks.

Debian x86-64 under QEMU passed 260 tests per runtime configuration, 375 process tests and 22 keyboard cases at `b3a03ac`. The installed terminal passed all 63 replays.

### Key hints and Helix selections

At `4a41a2c`, pausing after the first key of a shortcut shows choices from the active bindings. All 100 [key hint screens](../tests/parity/key_hints.py) matched Rust Red, including 54 styled popups. The tests exercised inherited and custom bindings, pointer movement, cancellation and disabled hints. The [reload test](../tests/key-hints.k1) repeated 48 cycles. Debian x86-64 under QEMU passed 249 tests per runtime configuration, 374 process tests, 22 keyboard cases and 63 terminal replays. The installed package passed all 63 again.

All 101 [Helix screens](../tests/parity/helix_views.py) matched, including source colors, prompts and cursor positions. The separate [Felix suite](../tests/felix.k1) passed 240 model cases, and all 1,263 per-key states matched.

**Editing in splits.** At `6b78ce2`, each window keeps its own selections for a shared document. This fixed edits landing on the wrong ranges after moving in another split. The expanded comparison matched 113 screens and the exact bytes from four saves across both panes, including undo and redo. A [lifetime test](../tests/helix-views.k1) closed and reused panes 64 times.

**Shell filters.** At `be65698`, both editors discarded a late [filter result](../tests/parity/helix_filters.py) after the cursor moved away and back. Closing the original pane or keeping only a different pane stopped the child process. A fresh filter and undo still worked.

**Mouse input.** At `cf9f34e`, the suite added Alt-click, reversed drags and insertion with three carets. All 152 styled Helix screens and four saves matched. The 100 key hint screens, including 54 styled popups, still matched. Both version 5 session clients passed.

AppKit, the Windows console and desktop under Wine, and the Apple Silicon ZIP and mounted DMG passed their checks. Intel Mac coverage was limited to inspecting binaries and packages. On Debian under Xvfb, both the built and unpacked GTK app passed Alt-click editing and undo, keyboard input, resizing, clipboard, save, redo and quit checks.

**Explore double-click.** The full Mac run exposed a regression in how Explore identified the clicked window. At `bf76fe0`, [both clicks](../screen/explore.k1) use the same window identity. All 26 local Explore screens and the project comparison passed. Apple Silicon and Debian x86-64 under QEMU each passed 254 tests per runtime configuration, 375 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package repeated all 63 successfully.

### Reverting one edit from history

At `4d8c1d3`, the editor keeps [previews](../services/edit-preview.k1) for up to 256 recent Agent transactions. Open `:AgentHistory`, select an edit with `j` or `k` and press `Tab` to inspect the diff. Press `r` to revert that edit in memory. The buffer stays unsaved. Use `u` there to undo the revert.

At `bdcd7d6`, all 81 shared [history screens](../tests/parity/agent_history.py) and 33 tool replies matched on Apple Silicon. **Two additional checks verified a deliberate difference.** Switching to an empty list of Agent edits and back left Rust showing an older diff. Both editors selected and reverted the newer edit. K1 showed the newer edit’s diff. The tests verified undo and unchanged bytes on disk.

At `bdcd7d6`, Apple Silicon and Debian x86-64 under QEMU each passed 245 tests per runtime configuration, 374 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package passed all 63 again. AppKit and Wine smoke tests passed.

At `7668b52`, press `?` or `F1` to search history actions. The [menu checks](../tests/workspace-rows.k1) guard against running an old choice after the underlying list changes. Adding keyboard and pointer cases brought the comparison to 122 matching screens and 57 replies, with the two corrected previews checked separately. Six focused sanitizer checks and 19 process tests passed.

Debian x86-64 under QEMU passed 247 tests per runtime configuration, 374 process tests, 22 keyboard cases and 63 terminal replays at `7668b52`. The installed package passed all 63 replays again.

### Following edits and reviewing changed files

At `b4a2587`, press `Alt-F` in the Agent pane to preview edits. Move between changed sections with `Alt-J` and `Alt-K`. **A follow-up still uses the original file and cursor as context.** Click the preview to open the target file. The preview leaves the original selection and draft intact.

The [Follow comparison](../tests/parity/agent_follow.py) made real edits in a disposable project on Apple Silicon. It matched 77 screens, including 56 color checks on nonblank preview cells, 60 tool replies and 16 submitted prompts. The paired runs used reduced motion. [Separate tests](../tests/agent-follow.k1) exercised the animation clock and 64 cycles of replacing preview targets.

**Review navigation.** Click **Review** or run `:AgentChanges`, filter by file or line number and press `Enter` to jump there. At `b4b1fe8`, the picker realigned columns after filtering and centered the destination. At `8cbe14f`, rows sharing a source offset used the first visible row as their anchor. All 30 [review screens](../tests/parity/agent_changes.py) and 28 replies matched on Apple Silicon, including navigation through undo and redo.

**Protecting edits while filtering.** Before `3b61789`, typing `/story` in `:AgentHistory` could trigger Revert on the `r`. The filter now consumes typed and pasted text. Row actions only target visible entries.

Apple Silicon passed 240 runtime tests per configuration and 372 process tests at `b4a2587`, then 243 and 373 respectively at `8cbe14f`. Both runs passed 22 keyboard cases, 63 terminal replays and AppKit and Wine smoke checks. The later run also matched 144 inline prompt and style checks, 19 recovery screens and 90 search screens.

At `8cbe14f`, Debian x86-64 under QEMU matched the Apple Silicon runtime, process, keyboard and replay counts. The installed Linux package passed all 63 replays again.

### Inspecting Agent activity

At `b1f143d`, click **Activity** or use `:AgentActivity` to expand the latest turn. Choose **View all details…** to inspect command status and output. Press `q` to return to the conversation.

On Apple Silicon, all 63 [activity screens and caret positions](../tests/parity/agent_activity.py) matched Rust Red. Fifty of those checks also compared colors and emphasis in the conversation pane, excluding the inspector and elapsed time. The [lifetime tests](../tests/agent-activity.k1) replaced the model 48 times. The approval comparison again matched 53 screens and 49 replies after waiting for the final status.

At `aa34229`, a [local provider fixture](../tests/parity/agent_tool_activity.py) reported outcomes for all 20 advertised editor tools in native and editor-only modes. All 176 grids and caret positions matched on Apple Silicon across 96×26 and 176×45 terminals. **These were activity notifications.** The fixture made no editor calls. Separate checks confirmed that file bytes and undo history stayed unchanged.

| Apple Silicon revision | Runtime per build | Process | Keyboard | Terminal replays |
| --- | ---: | ---: | ---: | ---: |
| `aa34229` | 238 | 369 | 22 | 63 |
| `b1f143d` | 235 | 366 | 22 | 63 |

AppKit and Wine smoke tests passed at both revisions. Debian x86-64 under QEMU matched the `aa34229` counts and the installed Linux package repeated all 63 replays successfully.

### Reviewing a native command or patch

At `3ac8803`, the Agent approval dialog defaults to **Decline**. Use the arrow keys to read the request. To approve just that request, press `Right` to select **Allow once**, then `Enter`. If the patch changes, the editor withdraws the old question. The provider executes approved actions outside editor undo.

At `8109afc`, command reviews use a [shared escape routine](../document/escaped.k1) that shows control characters and hidden formatting marks without changing the source bytes. Two sanitizer checks and six native approval fixtures passed.

On Apple Silicon, the [simulated provider](../tests/parity/agent_native.py) matched 49 replies and 53 terminal screens against Rust Red, including 35 styled dialogs. It executed no commands and applied no patches. The comparison checked that the original bytes stayed intact. [Process tests](../tests/agent_native_test.py) covered queued requests and revoked trust. The [lifetime test](../tests/agent-native.k1) repeated output and cancellation 32 times.

At `3ac8803`, Apple Silicon and Debian x86-64 under QEMU each passed 233 tests per runtime configuration, 363 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package repeated all 63 successfully. The AppKit and Wine smoke tests passed.

### Starting an Agent conversation with explicit grants

At `3350c36`, `[agent]` settings control the conversation process arguments and environment. The `enabled_mcp_servers` list grants access by exact server name. The `enabled_codex_features` list grants individual extensions. Both lists default to empty. Conversation web search follows the provider setting. The separate `:Ask` command keeps web search and external tools disabled.

The [startup comparison](../tests/parity/agent_policy.py) used local fixtures in both native and editor-only modes. Apple Silicon matched Rust Red on ten launch screens, the arguments and test environment value, and eight complete `thread/start` requests after normalizing the project path. In two cases a required extension lacked a grant. Neither editor started a thread or sent a turn in those cases.

The repeat comparisons matched 55 conversation screens, 30 model screens, 54 session browser screens and 53 lifecycle screens. Apple Silicon and Debian x86-64 under QEMU each passed 231 tests per runtime configuration, 357 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package repeated all 63 successfully. AppKit and Windows under Wine passed their smoke checks.

### Previewing a rename across files

At `71b4cae`, the Agent can preview a language-server rename across files. The preview keeps focus in the original window and expires after two minutes, when the turn ends or when a target changes. Applying it checks every target before changing any buffer. **Renames stay unsaved, including in files opened in the background.** Undo works separately in each file.

The expanded [language-server comparison](../tests/parity/agent_language.py) matched 192 replies and 20 final screens, including 61 rename replies. It checked the order and contents of 43 server messages, excluding connection-specific RPC IDs. [Process tests](../tests/agent_language_test.py) checked independent undo and rejection of a whole plan after one file changed on disk. The [lifetime test](../tests/agent-language.k1) repeated 12 preview cycles.

The separate editor tool comparison again matched 273 replies and 18 screens. The write comparison matched 103 replies and 58 screens. These results used local fixtures.

At `71b4cae`, Apple Silicon and Debian x86-64 under QEMU each passed 230 tests per runtime configuration, 355 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package also passed all 63. The AppKit and Windows x64 smoke checks passed, with Windows running under Wine.

### Checking language-server status and diagnostics

At `03c973e`, the Agent can ask `lsp_status` about an existing language server without starting one. It can also request pages of diagnostics through `lsp_diagnostics`. The editor tracks locations across edits, undo and redo, then converts the updated positions to UTF-16 for the reply.

The [local Agent and language-server fixtures](../tests/parity/agent_language.py) matched 128 replies and 13 final screens against Rust Red. They covered reports published by the server, reports requested by the editor, unopened files, private locations and timeouts. The comparison checked that each receipt timestamp fell within the trial before normalizing timestamps and temporary paths. All 42 [styled diagnostic screens](../tests/parity/diagnostics.py) also matched.

At `03c973e`, Apple Silicon and Debian x86-64 under QEMU each passed 229 tests per runtime configuration, 351 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package passed all 63 again.

### Lua help, draft checks and command access

The Agent can look up Lua APIs and check an unsaved draft without activating the plugin. The [local fixtures](../tests/agent_plugins_test.py) compared 21 help replies at `ed03fc3`, then 14 draft-check replies and two final screens at `84c1361`. The comparisons accounted for executable names in guides and temporary worker directories in reports. They kept source names, line numbers, revisions and Lua tracebacks intact. Checking the unsaved revision left the file on disk unchanged. On Apple Silicon, 18 sanitized checks and 35 process tests passed.

At `8d6fc06`, a plugin must declare `agent = true` and a result type for a read-only command. To grant access, list its exact name in `plugin_commands` under `[agent]`. Each call uses the last successfully loaded source and a filtered editor snapshot. Changing the source on disk after loading left the active commands unchanged.

The Apple Silicon [tool comparison](../tests/parity/agent_tools.py) included 17 command replies among 273 total. It checked arguments, typed results, denied UI effects and nested symbols at three UTF-16 positions.

At `8d6fc06`, Apple Silicon and Debian x86-64 under QEMU each passed 226 tests per runtime configuration, 347 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package passed all 63 again. AppKit and Wine smoke tests passed.

### Agent edits and unsaved work

At `9a67adc`, **both native Codex and editor-only mode can edit and save files.** Setting `native_codex = false` restricts Codex to editor tools, which now include `write_file` and `apply_edits`.

Clean files save automatically. K1 rejects edits that would overwrite unsaved work. If the edits do not overlap, the dialog offers three choices.

| Keys in the dialog | Result |
| --- | --- |
| `u` | Apply the edit and keep both sets of changes unsaved. |
| `Right`, then `Enter` | Save both sets of changes. |
| `n` | Decline the edit. |

The choice applies to this file and conversation until a save or rename. Back in the editor, `u` undoes the transaction in the buffer. Use `:w` to save the undo. [Conflict tests](../tests/agent_writes_test.py) changed the file while a decision was pending and checked that a late answer preserved both versions.

On Apple Silicon, the [write comparison](../tests/parity/agent_writes.py) matched 58 screens, 103 replies and 15 sets of file bytes and permissions against Rust Red. It normalized temporary paths, spinner frames and elapsed time. The separate editor tool suite matched 221 replies and 14 final screens. Both used local fixtures.

Apple Silicon and Debian x86-64 under QEMU each passed 224 runtime tests per configuration, 342 process tests, 22 keyboard cases and 63 terminal replays at `9a67adc`. The installed Linux package repeated all 63 successfully. AppKit input checks and the Windows smoke test under Wine also passed.

### Workspace scans, directories and checked saves

At `4992b5d`, workspace scans skip ignored directories before reading any rules inside them. This removed seven extra paths from the [scan fixture](../tests/agent_tools_test.py). An explicitly named read can still use a matching exception inside that directory. Across seven alternating runs listing the same 1,422 files, median time fell from 237.02 ms at `b04f471` to 10.91 ms.

At `b01a2dd`, Agent editor tools can create directories on Unix without changing the active buffer. The [comparison](../tests/parity/agent_tools.py) included 21 directory checks and matched 221 replies and 14 final screens in total. The checks cover existing directories, invalid paths and requests from a previous turn.

At `1b6c155`, the workspace save path checks the file and parent directory before replacing the file atomically. The [save tests](../tests/agent-tools.k1) cover stale snapshots, hard links and a parent replaced by a symlink. These checks exercise the file operation in isolation.

The first Debian run caught a cursor update before the theme picker repainted the editor. At `0d38544`, the [theme test](../tests/plugin_test.py) waits for the editor frame before checking its color. Debian x86-64 under QEMU passed 219 tests per runtime configuration, 335 process tests, 22 keyboard cases and 63 terminal replays. The installed package passed all 63 replays again.

### Agent navigation and inline comments

At `b04f471`, setting `native_codex = false` under `[agent]` restricts Codex to editor tools. These can still read eligible files and unsaved text, open a split, change the selection and annotate source. Comments stay in memory for the current session. Adding or removing one leaves the source and its undo history unchanged.

Use `Space ] c` and `Space [ c` to move between comments, `Space v` to inspect one and `] i` or `[ i` to cycle through overlaps. Redoing an edit above a comment now checks its final range before marking it stale.

On Apple Silicon, the expanded [tool comparison](../tests/parity/agent_tools.py) matched 194 replies and 12 final screens in total. That includes 43 annotation replies. A [separate comparison](../tests/parity/annotations.py) matched 96 screens across navigation, dialogs, edits, undo and redo. The [ownership test](../tests/annotations.k1) ran 270 cycles. Restoring comments after restart and linking them from the transcript remain open.

Apple Silicon passed 213 runtime tests per configuration, 333 process tests, 22 keyboard cases and 63 terminal replays. Benchmarks and AppKit input and frame capture checks also passed. The extracted GTK package and Windows smoke test under Wine passed at `b04f471`.

### Reading the workspace from an Agent conversation

At `12960aa` and `1582f1c`, the first four read tools report editor state, list files, search the workspace and read file contents. Window IDs remain stable across split changes. [Local checks](../tests/agent_tools_test.py) cover unsaved selections, revision checks, line limits and excluded files.

The [tool comparison](../tests/parity/agent_tools.py) matched Rust Red on all 110 replies and seven final screens on Apple Silicon. It included failed requests and checked that reading another file left the active view unchanged. The fixture exercised these four tools only.

At `1582f1c`, Apple Silicon and Debian x86-64 under QEMU each passed 207 runtime tests per build mode, 330 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package passed all 63 again. The Mac benchmarks passed. The Windows smoke test passed under Wine and the Intel Mac cross-build passed signature checks.

### Previewing and continuing an earlier session

At `f6ef991`, open `:AgentSessions` or press `Alt-S` in the pane. Use `Tab` to change scope, `Alt-P` to preview the last exchange and `Esc` to restore your draft. **The preview hides attached editor context. Continuing sends the original message text, including that context, to a new thread.** A failed read or transfer keeps the old thread and draft.

On Apple Silicon, all 54 [session browser screens](../tests/parity/agent_sessions.py) and 53 requests to the local fixture matched Rust Red. The comparison covered five resizes. The [lifetime tests](../tests/agent-sessions.k1) repeated 48 cycles. Directly rejoining the old thread and reading older compressed metadata remained open at this revision.

Apple Silicon and Debian x86-64 under QEMU each passed 202 runtime tests per configuration, 328 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package repeated all 63 successfully. The Windows smoke test passed under Wine.

### Changing the Agent model and starting a new thread

At `0eb40b5`, use `:AgentModel` before a question or `Alt-M` inside the pane to choose a model and reasoning effort. Opening the picker can query provider metadata. Changing models during a response leaves that turn running.

At `3314db4`, closing and reopening the pane preserves the draft. `Alt-C` clears the visible transcript while keeping the current thread and queued input. `Alt-N` starts a new thread and interrupts an active turn on the old one. The next prompt goes to the new thread.

- **Model selection.** On Apple Silicon, all 30 [model screens and cursor positions](../tests/parity/agent_models.py) matched Rust before, during and after a turn. The local fixture received four matching settings updates, including one it rejected.
- **Conversation controls.** All 53 [lifecycle screens](../tests/parity/agent_lifecycle.py) matched, including mouse targets, focus and the Follow toggle. The test checked which prompts and interrupts reached each thread. The [later Follow comparison](#following-edits-and-reviewing-changed-files) exercised the edit previews.
- **Regression checks.** At `3314db4`, 16 conversation tests and 48 [reset cycles](../tests/conversation.k1) passed. The comparison also matched 77 Agent draft frames, 144 inline prompt and style checkpoints, 25 history screens, 19 restored screens and 26 release controls.
- **Platform checks.** At `0eb40b5`, Apple Silicon and Debian x86-64 under QEMU each passed 198 tests per runtime configuration, 321 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package passed all 63 again.

### Agent conversations and workspace trust

At `624b99c`, press `Space A` to draft a Codex question. **Enter submits the prompt and eligible editor context, which can include unsaved text.** Native Codex asks for trust in the current workspace first. It can change files outside Red’s undo history. When native Codex is off, the editor tools still support [navigation and comments](#agent-navigation-and-inline-comments) and, since `9a67adc`, [file edits](#agent-edits-and-unsaved-work).

At `232de54`, trust applies to the canonical workspace path. Declining keeps the draft and sends no turn. `Ctrl-C` stops the current turn and holds queued follow-ups. Use `:AgentSendQueued` to resume them or `:AgentDiscardQueued` to drop them.

On Apple Silicon, the draft tests ran offline and the conversation tests used a local app-server fixture.

- **On screen**, all 77 [draft frames](../tests/parity/agent_prompt.py) and 55 [conversation frames](../tests/parity/conversation.py) matched Rust Red, including cursor positions, trust prompts, refusal and returning to the editor.
- **At the server**, eight `turn/start` requests matched after normalizing the temporary project path. The selection case sent only the selected text as source context. The unsaved case included the edited text.
- **Coverage limits.** Live accounts and the full tool protocol remain unverified.

The run also passed 49 Rust reference tests. At `624b99c`, Apple Silicon and Debian x86-64 under QEMU each passed 195 tests per K1 runtime configuration, 317 process tests, 63 terminal replays and 22 keyboard cases. The installed Linux terminal repeated all 63 replays. The packaged GTK binary matched the build and passed draft isolation, paste and menu checks under Xvfb.

A hidden AppKit window exercised a Japanese draft, menu undo and redo, and a simulated late paste. The Intel Mac cross-build passed signature checks. Wine covered the Windows console, private sessions and desktop capture.

### Completion data and build directories

At `fe3fa21`, K1 began copying decoded completion data [directly into its destination arena](../services/value.k1). Apple Silicon passed 50 focused process tests, 117 completion frames and the status checks. With the pinned compiler, a dot in the checkout directory name could break generated JSON decoders. The [reproduction](../meta/k1_wishlist.md#language-gaps) at `2875a37` compares the same inputs in three directory names.

### Plugin pickers and clipboard warnings

At `ef0d9df`, compact plugin pickers share layout with the command palette and scroll without splitting graphemes. At `8d9f65b`, ordinary local yanks stopped warning when the clipboard was off. [Explicit clipboard writes](../tests/workspace_test.py) still warn.

### Desktop text input and accessibility

At `22999f8`, when an input method commits text, the desktop editor inserts it literally in one undo step. The [desktop tests](testing.md#check-the-desktop-app) inserted and undid an ASCII `i`, Japanese text and a combined emoji. They passed on AppKit, Windows under Wine and both the built and unpacked GTK app.

At `8015e39`, AppKit exposes the visible text, selection and focus through its [accessibility interface](../desktop/accessibility.k1). The checks covered a selection with a combining mark and a wide glyph, its screen bounds and the position returned by a click. The screenshots matched and all 20 Revide tests passed. Live VoiceOver navigation and switching input methods remain untested.

Apple Silicon and Debian x86-64 under QEMU each passed 187 tests per runtime configuration, 304 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package repeated all 63 replays successfully. The Apple Silicon ZIP and DMG passed smoke tests. Intel Mac coverage stopped at cross-building and package inspection. Windows coverage used a cross-build and Wine.

### Stopping a macro when a plugin cannot proceed

At `87a9cc4`, Vim macros and mapped actions wait for the plugin to reply. Both editors stopped recorded keys after a plugin edit and allowed a mapped save. **K1 stops playback on a denied or busy command.** In the pinned Rust version, later keys could still delete text and write the file. K1 kept the original bytes in the [denial comparison](../tests/parity/macro_plugins.py).

[Local tests](../tests/macro_plugin_test.py) also covered nested playback, interruption, resize and reconnect. Apple Silicon matched all 1,263 per-key states. Both Apple Silicon and Debian x86-64 under QEMU passed 184 runtime tests per build mode, 304 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package passed all 63 replays again.

### Saving an inline draft without sending it

At `bafdb34`, open an inline prompt with `Space i`. **Enter sends the nonempty instruction and target text to the configured provider.** To preview the full context first, set `inline_context_preview = true` and send with `Ctrl-S`. Applying a proposed edit still requires a separate decision.

Press `Esc` to edit, discard or save a draft in memory. Reopen it with `Space H` or click its marker. A draft follows its source when earlier lines move. Changing the target itself blocks submission. [Process tests](../tests/assist_test.py) checked the displayed prompt, exactly one submitted instruction and selection, and that unsent drafts stayed out of exports and recovery snapshots.

At `3c342b8`, dialogs began sharing layout rules and selection colors derived from the active theme. On Apple Silicon at `bafdb34`, the [prompt comparison](../tests/parity/inline_prompt.py) matched all 132 screens and caret positions plus 12 style checks across light and dark themes. Opening, saving and discarding drafts never invoked the test provider. A [lifetime check](../tests/inline-history.k1) repeated the draft cycle 48 times. Live provider behavior remains unverified.

The same revision matched 25 history screens, 19 restored history screens, 26 release controls and 117 completion screens. Apple Silicon and Debian x86-64 under QEMU each passed 182 tests per runtime build, 292 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package passed another 63 replays, and the OpenSSH trial passed. The Mac desktop build and benchmarks passed.

### Keeping inline proposals in the right split

At `62667d5`, only the split that started an inline request can apply its proposal, even when another split shows the same buffer. The [regression tests](../tests/assist_test.py) check that switching back allows approval and undo, and that late or reordered replies cannot replace the acknowledged provider turn. All 29 [window screens](../tests/parity/windows.py) and the [link navigation checks](../tests/parity/links.py) passed.

### Reconnecting after a client drops

At `da55da8`, the [filter comparison](../tests/parity/jobs.py) disconnected the terminal client while a shell filter was still running. Both Rust Red and K1 finished the filter, accepted a new client in the same session and showed the filtered draft. Undo and redo worked after reconnection. The saved file stayed unchanged. This check used local session clients.

**Two OpenSSH disconnects.** The [transport trial](testing.md#reconnect-after-losing-a-terminal) used the `da55da8` driver and the `5d28258` K1 binary inside an isolated Debian x86-64 guest. The same session owner survived one disconnect during an offline inline request and another during a filter. Reverting the assisted edit and undoing the revert preserved a later human edit and the original request IDs. Only the explicit save changed the file. Shutdown removed the session socket, PID file and token.

- **Inline edits at `2c9e499`.** The undo transaction now records the originating session and request. All 19 [restored history screens](../tests/parity/inline_recovery.py) matched. Both editors undid the K1-approved edit and retained the transaction, session and request IDs.
- **Lua plugins at `a7872d7`.** Switching buffers cancels a stale handler without unloading the plugin or losing the next command. The [plugin checks](../tests/plugin_test.py) passed 14 paired repetitions.
- **Platform checks at `5d28258`.** Apple Silicon and Debian x86-64 under QEMU each passed 179 tests per runtime configuration, 285 process tests, 22 keyboard cases and 63 terminal replays. The installed Linux package repeated all 63 successfully. Apple Silicon also passed all 1,263 per-key comparisons, both directions of the session protocol, AppKit checks and benchmarks.

### Reading release notes offline

At `6dadd26`, `:whats-new` and `:changelog` open the installed release notes immediately. The panel requests updates for the installed version by default. Set `fetch_release_notes = false` to keep it offline.

Both editors matched all 26 [control checkpoints](../tests/parity/release_notes.py) using their own versions and release text. Four [local tests](../tests/release_notes_test.py) covered a published response, timeout, cancellation and links without contacting a live release service. Apple Silicon passed 177 tests per runtime configuration, 283 process tests, 22 keyboard cases and 63 terminal replays. The AppKit checks and benchmarks passed.

### Guided tour progress

At `e07456e`, the guided tour waits for `:tutorial next` after undoing the first practice edit with `u` and after closing the theme browser. Set `tutorial_auto_advance = true` to advance automatically at both steps.

On Apple Silicon, the [tour comparison](../tests/parity/welcome.py) matched the starter configuration, all 22 guided progress checkpoints and all nine quick-tour checkpoints. These checks compare saved progress. Individual tutorial screens still need comparison.

At `e07456e`, Apple Silicon and Debian x86-64 under QEMU each passed 173 tests per runtime configuration, 279 process tests, 22 keyboard protocol cases and 63 terminal replays. The installed Linux package passed all 63 replays again.

### Diagnostics, wrapping and scrolling

At `bc8a53d`, the editor indexes each new set of diagnostics by line and replaces the old index with the messages. The [shared layout](architecture.md) places the caret, mouse targets and diagnostic text using the same wrapped column. With `breakindent`, continuation rows keep their indentation without adding spaces to the file. With wrapping off, use `zs` and `ze` to bring the cursor column to either edge.

Apple Silicon comparisons against Rust Red matched all three sets of checks.

- **Position and input.** All 105 [terminal screens](../tests/parity/positions.py) matched across mouse clicks, horizontal scrolling, wrapped indentation, tabs and emoji.
- **Diagnostic display.** All 42 [controlled screens](../tests/parity/diagnostics.py) matched, including severity signs, inline notes, colors, italics and status counts.
- **Live completion.** The [clangd comparison](../tests/parity/clang_completion.py) matched all eight settled screens in both default asynchronous and synchronous modes. Both editors completed `value.radius`, updated the diagnostics through undo and redo, and wrote identical C files without modifying the originals.

**Platform checks at `bc8a53d`.** Apple Silicon passed 173 runtime tests per build mode, 277 process tests, 63 terminal replays, 22 keyboard protocol cases and the benchmark suite. After `386e42c` isolated [test preferences](../tests/linux_desktop.py) from recovery data, the GTK app passed both directly and after installation under QEMU. Intel Mac binary checks and a second Wine smoke test passed. Native Intel Mac and Windows sessions remain unverified.

### Typing while completion results arrive

At `839113b`, words from open buffers and language-server suggestions share one menu while Insert mode stays active. K1 computes [matched characters](../services/skim.k1) for visible labels on demand. If you keep typing before a reply arrives, `5a8a8b2` adjusts validated UTF-16 edit ranges for the new prefix.

On Apple Silicon, the comparisons against Rust Red covered the following cases.

- **Word completion.** All 117 [terminal screens](../tests/parity/completion.py) matched, including popup colors, bold matches, selection, undo and redo. This included rapid typing after a search with completion enabled.
- **Delayed replies.** A [local server](../tests/parity/completion_server.py) held replies while the user typed, selected a word or dismissed the menu. All 33 screens matched, including styled popup cells. Both editors saved identical bytes in eight files and sent the same positions and trigger information in six requests.
- **Live language server.** With `clangd`, both editors completed `value.radius`, supported undo and redo, and saved identical bytes. Diagnostic rendering still differed at this revision.

**Typing latency.** Keeping an empty filter available for Backspace reduced the 95th percentile from 4.857 ms to 0.312 ms in one 10 MiB, 80×24 [completion benchmark](testing.md#measure-interactive-work). The slowest sample afterward was 4.345 ms. The timer stops when the typed glyph reaches the terminal stream, before the display draws it.

**Platform checks at `839113b`.** Apple Silicon and Debian x86-64 under QEMU each passed 171 runtime tests per build mode, 277 process tests and 63 terminal replays. Linux verified the package checksums and repeated all 63 replays after installation. Apple Silicon passed 22 keyboard protocol cases and the signed AppKit checks for input, undo, the project tree and frame capture. Four cross-built binaries passed checks for Intel macOS and Windows. Wine covered file and console operations, session ownership, plugins, desktop input and frame capture.

### Cursor positions and attached sessions

At `503aaad`, the status line counts graphemes while mouse targets and the visible cursor use display cells. Apple Silicon matched all 17 [position screens](../tests/parity/positions.py) and 1,263 per-key states. A [project search check](../tests/plugin_test.py) at `f5f09cd` verifies that the byte offset after a wide character lands on the right text and that typing inserts there.

At `8854525`, a K1 client attached to Rust Red asks for background frames every 100 ms. This removes a delay of up to three seconds while idle. K1 session owners already send frames when they change. Both directions of the version 5 protocol and all 20 [session tests](../tests/session_test.py) passed.

### Search highlights and remapped keys

Mapping `zn` to `MoveRight` left stale highlights because the editor reported the final `n` as a repeat search. At `4da03ba`, plugins receive the action that the editor actually ran. The [Lua event test](../tests/plugin_test.py) checks movement, UTF-16 positions, search, clearing and mode changes in order.

On Apple Silicon, [search background colors](../tests/parity/search_views.py) matched Rust on 80 screens at `6439df6` and all 90 at `85edf1c` after adding mapped motions. The checks include the block caret, current and secondary matches, both themes and the search plugin enabled or disabled. The rapid typing case disabled completion to keep the next row visible. Interaction with the completion popup remained open at this revision.

- **At `6439df6`**, all 30 command grids matched. Apple Silicon and Debian x86-64 under QEMU each passed 166 runtime tests per build mode, 273 process tests and 63 terminal replays. The installed Linux package repeated all 63 successfully. Apple Silicon also passed 22 keyboard protocol cases and an AppKit check covering input, undo, the project tree and frame capture.
- **At `85edf1c`**, all 30 command grids matched again, and 49 process tests and focused sanitizer checks passed. The [palette](../screen/palette.k1) now takes its capacity from the renderer’s color roles.

**Memory and redraws.** The [lifetime test](../tests/lifetimes.k1) alternated two searches for 24 scans of 512 hits each. Reserved bytes stayed constant, and the live arena count returned to baseline after teardown. Across four paired [benchmark runs](testing.md#measure-interactive-work) on Apple Silicon with a Debian guest running, the median for 100,000 movement and redraw events was 1,679.5 ms at `5ee1dca` and 1,687.5 ms at `85edf1c`. Both used 68,808 scratch bytes and 4,394 retained frame bytes. Six terminal runs saved all 384 typed glyphs.

### Command palette layout

At `b287d7f`, all 30 [terminal text grids](../tests/parity/command_views.py) matched Rust across four sizes, with the input at the top or bottom. The checks covered plugin categories, search and shortcut help. All 17 [visible choices](../tests/parity/discovery.py) matched and 34 macOS process tests passed. The caret color and active search highlight still differed at this revision.

### Matching Rust Red’s default keys

The port now targets Rust Red’s defaults, with K1 additions available by opt-in. Starting at `12f3bd3`, Vim Normal mode leaves `"` unbound. Typing `"ap` appends a literal `p` in both editors. Set `vim_register_prefix = true` to paste from register `a` with `"ap` or yank to the clipboard with `"+y`.

The previous defaults produced 34 mismatches across [12 quote-key sequences](../tests/parity/register-compat.json). The [per-key comparison](../tests/parity/editor.py) now runs every sequence with the same defaults. All 1,263 states matched. The [opt-in shortcuts](../tests/workspace_test.py) have separate tests. The focused run passed 59 process tests and two sanitizer checks.

On Debian x86-64 under QEMU, `560a4bc` passed 165 runtime tests in each of three configurations and 272 process tests. The package checksum matched and the installed terminal passed all 63 replays.

### Managing language packs from the editor

At `beb3b8f`, open `:plugins` to search the catalog or choose **Add custom source** for a local pack. With the catalog unavailable, [both editors](../tests/parity/language_packs.py) installed, disabled, re-enabled and removed the same local pack. The source manifest stayed unchanged.

Native grammar approval covers the exact bytes shown for review. All 24 package and catalog tests passed. The [manager tests](../tests/package_test.py) include rejecting a changed release or grammar and preserving a command typed during a slow download.

At `beb3b8f`, Apple Silicon and Debian x86-64 under QEMU each passed 164 tests per runtime configuration, 270 process tests and 63 terminal replays. Linux verified the package checksum and repeated all 63 replays against the installed terminal. Apple Silicon also passed 22 keyboard cases. The Windows x64 GNU build passed its smoke test under Wine.

### Ex commands and saved files

At `61ddb9c`, all 87 [Ex command screens](../tests/parity/ex_commands.py) matched Rust Red, including messages and cursor positions for buffer changes, splits, ranges and joins. Both editors passed 12 new [terminal replays](../tests/ex-pty.json) checking saved bytes. For example, a ranged join followed by undo restored the original caret and a file without a final newline kept that property.

The same revision matched 29 window screens and 1,263 per-key states, including 63 with `vim_register_prefix = false`. On Apple Silicon, each runtime build passed 163 tests, alongside 263 process tests and 63 terminal replays.

### Reloading language rules with unsaved edits

At `97d224a`, run `:languages reload` after changing file detection, indentation, comments, grammars or language servers. The [comparison](../tests/parity/languages.py) edited a Buildfile, loaded a rule, tried an invalid replacement and then loaded a valid one. Both editors kept the draft and its undo history. The old comment rule still worked after the failed reload.

Apple Silicon and Debian x86-64 under QEMU each passed 161 runtime tests per build mode and 263 process tests. Linux also passed the archive checksum check and all 51 terminal replays before and after installation.

### What the comparison inventory counts

The [evidence](../tests/parity/evidence.json) below belongs to Rust Red `705bf1bd`. The [updated catalog](#testing-the-updated-rust-editor) has its own counts at `8d4f5bb0`. The entries cover overlapping workflows, commands and tests, so they cannot measure a percentage of the port completed. The four blocked checks cover terminal and desktop builds on Intel Macs and native Windows.

| Revision | Editor entries | Partial | Unverified | Blocked |
| --- | ---: | ---: | ---: | ---: |
| `5547cdb` | 6,172 | 2,709 | 3,459 | 4 |
| `88e19a8` | 6,172 | 2,669 | 3,499 | 4 |
| `199fb22` | 6,172 | 2,480 | 3,688 | 4 |
| `4ab50a2` | 6,172 | 2,448 | 3,720 | 4 |
| `c021333` | 6,172 | 2,415 | 3,753 | 4 |
| `68c5366` | 6,172 | 2,335 | 3,833 | 4 |
| `6597bd8` | 6,172 | 2,287 | 3,881 | 4 |
| `a13ba45` | 6,172 | 2,205 | 3,963 | 4 |
| `5631549` | 6,172 | 2,161 | 4,007 | 4 |
| `8637cbb` | 6,172 | 2,091 | 4,077 | 4 |
| `3dbf9c6` | 6,172 | 2,008 | 4,160 | 4 |
| `6611929` | 6,172 | 1,927 | 4,241 | 4 |
| `fbddd14` | 6,172 | 1,872 | 4,296 | 4 |
| `9e7f385` | 6,172 | 1,814 | 4,354 | 4 |
| `cd936f6` | 6,172 | 1,742 | 4,426 | 4 |
| `5bbf7fc` | 6,172 | 1,706 | 4,462 | 4 |
| `a90ce0f` | 6,172 | 1,626 | 4,542 | 4 |
| `1e8e467` | 6,172 | 1,556 | 4,612 | 4 |
| `af10d69` | 6,172 | 1,535 | 4,633 | 4 |
| `da1f9fd` | 6,172 | 1,502 | 4,666 | 4 |
| `33705c0` | 6,172 | 1,473 | 4,695 | 4 |
| `9ae9b13` | 6,172 | 1,431 | 4,737 | 4 |
| `217883e` | 6,172 | 1,399 | 4,769 | 4 |
| `97fd05f` | 6,172 | 1,338 | 4,830 | 4 |
| `b2f5bef` | 6,172 | 1,301 | 4,867 | 4 |
| `c6b8c2b` | 6,172 | 1,292 | 4,876 | 4 |
| `1852fbf` | 6,172 | 1,285 | 4,883 | 4 |
| `5b9467d` | 6,172 | 1,275 | 4,893 | 4 |
| `07abb8b` | 6,172 | 1,268 | 4,900 | 4 |
| `cdbbee6` | 6,172 | 1,262 | 4,906 | 4 |
| `d7fb0f0` | 6,172 | 1,245 | 4,923 | 4 |
| `0549c23` | 6,172 | 1,240 | 4,928 | 4 |
| `bfb4d50` | 6,172 | 1,211 | 4,957 | 4 |
| `5d8e5a1` | 6,172 | 1,165 | 5,003 | 4 |
| `ad7ad8b` | 6,172 | 1,130 | 5,038 | 4 |
| `f6923b1` | 6,172 | 1,111 | 5,057 | 4 |
| `7898ca6` | 6,172 | 1,061 | 5,107 | 4 |
| `9483b28` | 6,172 | 1,054 | 5,114 | 4 |
| `a78fb14` | 6,172 | 1,024 | 5,144 | 4 |
| `97b5bac` | 6,172 | 998 | 5,170 | 4 |
| `e4c49ee` | 6,172 | 959 | 5,209 | 4 |
| `1960a42` | 6,172 | 918 | 5,250 | 4 |
| `27ed6b6` | 6,172 | 898 | 5,270 | 4 |

At `5547cdb`, the historical inventory added 40 partial records, refreshed `GenerateCommitMessage` and kept 2,218 records unchanged. All 45 distinct test references resolved across 11 revisions. No status carried over to `8d4f5bb0`.

At `88e19a8`, the inventory added 189 partial records for Vim navigation, registers, structural queries, plugin controls and RPC. All 2,030 earlier records stayed unchanged. The 45 distinct test references resolved across seven revisions.

At `199fb22`, 32 new partial records covered RPC documents, text panels and pickers. All 1,998 earlier records stayed unchanged. The 20 distinct test references resolved across four revisions.

At `4ab50a2`, the inventory added 33 partial records and refreshed 12. The other 1,953 records stayed unchanged. The 55 distinct test references in these changes resolved across seven revisions.

At `c021333`, the inventory added 80 partial records, refreshed six and preserved 1,879 unchanged. All 65 distinct test references in the updates resolved across nine revisions.

At `68c5366`, the inventory added 48 partial records for timers, plugin status, reloads and dependencies. All 1,837 earlier records stayed unchanged. The 29 distinct test references resolved across seven revisions.

At `6597bd8`, 82 new partial records and an updated `GetBufferText` record left 1,754 earlier records unchanged. All 29 distinct test references resolved at the cited revisions.

At `a13ba45`, the inventory added 44 partial records and refreshed four test references after the offline Lua helper moved. The other 1,707 records stayed unchanged. All 26 distinct test references resolved at their cited revisions.

At `5631549`, 70 new partial records preserved all 1,641 earlier records. All 26 distinct test references resolved at the cited revisions.

At `8637cbb`, 83 additional partial records preserved all 1,558 prior records. The 39 distinct test references resolved at the cited revisions. At `3dbf9c6`, the inventory added 81 partial records and refreshed seven existing records. All 50 distinct test references in those changes resolved at their cited revisions.

At `9e7f385`, the upstream Rust Red branch still pointed to `705bf1bd`. The update added 72 partial records and preserved the previous 1,292. At `5bbf7fc`, 80 new partial records left all 1,176 earlier records unchanged. One record can cover multiple catalog entries.

The earlier inventory at `809b87c` counted all 6,654 entries before the scope change. It recorded 800 partial, 5,850 unverified and four blocked.

### Reopening an inline conversation

At `52c6ab7`, press `Space H` to search saved inline conversations. Restoring a session marks interrupted requests as cancelled without resending them. Set `persist_inline_history = false` to skip restoring history and omit it from the next snapshot.

Use `:InlineHistoryExport trail.json` to save a private copy. The export refuses to overwrite an existing file or follow a symlink. The [recovery tests](../tests/inline_history_test.py) also check that deleting a conversation requires confirmation.

On Apple Silicon, both editors produced the same 25 [offline history screens](../tests/parity/inline.py) across three terminal sizes. They exported empty histories as identical JSON files with mode `0600` and refused to overwrite them. All 19 [restored history screens](../tests/parity/inline_recovery.py) matched in isolated tmux sessions, including search and cancelling deletion. The exports preserved the resolved state. These tests made no live provider requests.

**Continuing a conversation.** At `ede46ab`, `r` continued a conversation and `R` prepared a recheck. The preview showed the target and up to four earlier turns before `Ctrl-S` sent the request. The [send default changed at `bafdb34`](#saving-an-inline-draft-without-sending-it). [Terminal tests](../tests/assist_test.py) checked both the preview and the submitted text. Disabling persistence kept live history available and left it out of new snapshots. Existing exports and snapshots stay on disk.

**Undo across editors.** A local provider proposed an edit that K1 recorded after approval. Rust Red and K1 each reopened the saved transaction and undid it without contacting the provider again. The exported history retained the transaction ID and marked the edit as undone.

### Following a name across files

With `:explore on`, follow a name to its definition, move between references and retrace your jumps in the active pane. The same sidebar shows headings in Markdown files. At `872eada`, all 26 [Explore screens](../tests/parity/explore.py) matched Rust Red on Apple Silicon, including the drawn and native cursor positions. The cases cover mouse targets, shortcut help, dimming, explicit types and the jump history within a file.

**Project and review scope.** At `a93cec7`, `:explore index` scans the project and `:explore pr HEAD~1` focuses on changes since the parent commit. In [isolated sessions](../tests/parity/explore_project.py), both editors found the same cross-file references and review changes. The 26 local screens still matched. [Additional checks](../tests/explore_test.py) passed for cancellation, navigation through unsaved edits and keeping the previous index after an error.

**Large files.** Explore stalled on a 1.4 MB Rust file when the highlighter ran out of time. Above 48 KiB, Rust Red uses a background thread. At `e680bcf`, K1 [resumes parsing](../services/explore-buffer.k1) between input frames for bundled grammars and drops stale results after an edit or buffer switch.

**Limits.** Explore uses syntax and spelling. Use `gd` for language-server navigation. A project scan considers up to 400 files of at most 512 KiB each.

### Process and platform checks

**Child processes.** On macOS and systems with glibc 2.34 or later, language servers and shell jobs no longer inherit unrelated file descriptors from the launcher. This prevents a child from keeping a pipe open after the editor closes it. The [shell regression](../tests/child_test.py) failed before `3231de8` and passed afterward on Apple Silicon.

Apple Silicon and Debian x86-64 under QEMU passed the checks in each row. Runtime counts apply to each ordinary, optimized and sanitized build.

| Revision | Runtime per build | Process | Terminal replays | Keyboard |
| --- | ---: | ---: | ---: | ---: |
| `ede46ab` | 159 | 258 | 51 | 22 |
| `e680bcf` | 157 | 249 | 51 | 22 |
| `872eada` | 154 | 245 | 51 | 22 |

At `872eada` and `e680bcf`, the Apple Silicon runs built the desktop app and verified its signature. The Linux runs checked the archive and repeated all 51 replays against the installed terminal. At `872eada`, the installed terminal also passed its self-check.

**Windows under Wine.** The [smoke test](../tests/windows_smoke.py) passed at `872eada` and `ede46ab`. The first run checked the GNU terminal and desktop binaries, including input, undo and a capture of the project tree. Native Windows testing remains open.

### Checking and rebuilding after an edit

After a one-line version change, the K1 terminal at `b875916` took **0.19 seconds to check and 0.62 seconds to build**. The [field log](../meta/k1_fieldlog) records the commands, first runs and source counts.

| Terminal revision | Check | Build | Optimized build |
| --- | ---: | ---: | ---: |
| K1 `b875916` | 0.19 s | 0.62 s | 3.54 s |
| K1 `56996ff` | 0.19 s | 0.62 s | 5.21 s |
| K1 `cc18d5c` | 0.18 s | 0.62 s | 3.54 s |
| K1 `b129ec7` | 0.18 s | 0.61 s | 3.35 s |
| K1 `c442c48` | 0.18 s | 0.60 s | 3.31 s |
| K1 `3990594` | 0.31 s | 0.71 s | 3.32 s |
| K1 `608b9b9` | 0.17 s | 0.60 s | 3.12 s |
| K1 `f564f53` | 0.17 s | 0.60 s | 3.23 s |
| K1 `be85cab` | 0.18 s | 0.56 s | 3.04 s |
| K1 `44ec59e` | 0.25 s | 0.69 s | 6.65 s |
| K1 `f0bd7d1` | 0.17 s | 0.57 s | 3.18 s |
| K1 `03dc752` | 0.21 s | 0.59 s | 4.13 s |
| K1 `09e19d2` | 0.16 s | 0.51 s | 2.77 s |
| K1 `2d0ff5c` | 0.16 s | 0.49 s | 2.65 s |
| K1 `8015e39` | 0.13 s | 0.40 s | 1.98 s |
| K1 `85edf1c` | 0.15 s | 0.47 s | 2.10 s |
| K1 `e680bcf` | 0.14 s | 0.40 s | 1.82 s |
| K1 `c85c9c5` | 0.14 s | 0.38 s | 1.99 s |
| K1 `8998cbe` | 0.13 s | 0.38 s | 1.87 s |
| Rust Red `705bf1bd` | 4.30 s | 7.61 s | 64.31 s |

These are medians of three runs on the same Apple M5 Max with normal caching. With no edits at `b875916`, checking took 0.20 seconds, building took 0.60 seconds and an optimized build took 2.09 seconds. The three optimized version edits took 5.43, 3.50 and 3.54 seconds. The edit changed K1’s entry point and Rust’s library. The editors cover different features, so the table measures the time a developer waits in each project.

For `b875916`, the Windows guest was idle and no other builds were running. Each edited build reported the expected new version.

**Paired follow-up.** A separate trial warmed both K1 builds and alternated which ran first in seven pairs of optimized edits. The medians were 4.98 seconds at `f0bd7d1` and 5.88 seconds at `44ec59e`. Subtracting the older time from the newer time within each pair gave a median difference of **+0.23 seconds**. The newer revision was slower in four of seven pairs. Machine load also varied, so these samples cannot isolate the cost of the code changes.

**Full checks used a separate method.** The [uncached K1 checks](../tools/check_time.py) below exclude native setup and test code. Each time is the median of five runs. Physical line counts include tests, comments and blank lines.

With test code included, desktop checks at `b129ec7` took 215, 322, 414, 349 and 316 ms. The 322 ms median came from a wide range of times, making a trend hard to establish.

| Revision | K1 lines | C and Objective-C lines | Terminal check | Desktop check |
| --- | ---: | ---: | ---: | ---: |
| `b875916` | 98,362 | 4,260 | 212 ms | 213 ms |
| `56996ff` | 96,698 | 4,260 | 230 ms | 236 ms |
| `cc18d5c` | 95,180 | 4,260 | 212 ms | 211 ms |
| `b129ec7` | 92,745 | 4,260 | 206 ms | 212 ms |
| `c442c48` | 90,989 | 4,260 | 203 ms | 204 ms |
| `3990594` | 89,646 | 4,260 | 201 ms | 208 ms |
| `608b9b9` | 87,807 | 4,260 | 202 ms | 202 ms |
| `f564f53` | 86,322 | 4,260 | 205 ms | 202 ms |
| `be85cab` | 83,524 | 4,260 | 196 ms | 196 ms |
| `44ec59e` | 80,483 | 4,260 | 220 ms | 255 ms |
| `f0bd7d1` | 77,943 | 4,260 | 230 ms | 237 ms |
| `03dc752` | 74,580 | 4,051 | 202 ms | 202 ms |
| `09e19d2` | 70,510 | 4,051 | 192 ms | 186 ms |
| `2d0ff5c` | 67,468 | 4,017 | 183 ms | 186 ms |
| `8015e39` | 51,495 | 3,888 | 160 ms | 166 ms |
| `85edf1c` | 48,505 | 3,640 | 163 ms | 162 ms |
| `e680bcf` | 45,337 | 3,640 | 161 ms | 162 ms |
| `c85c9c5` | 43,522 | 3,629 | 159 ms | 161 ms |

Rust took a median of 16.64 seconds to recheck all 21 first-party terminal packages with incremental compilation off. Cargo reused external dependencies. This Rust run excluded Revide and tests.

The Rust compiler read 387 first-party files containing 380,756 physical lines. Excluding tests and code disabled by the selected macOS configuration leaves an estimated 249,000 lines. Both counts include comments and blank lines and exclude macro expansion.

### Large Markdown outlines

A file with 2,700 headings exposed slow outline updates on Linux. The [regression test](../tests/markdown_test.py) navigates to the last heading, adds a new one without saving and finds it in the outline. It checks that the file on disk stays unchanged.

## 20 December 2026

### Markdown in split windows

Two panes can show the same Markdown file differently. One can reveal the source while the other aligns a table or displays a formula. Clicking a rendered character takes you back to its position in the source.

- [Tables at `e14cdfd`](https://github.com/fcoury/red-k1/commit/e14cdfd7f2e3b0a7efcb16278d1b815d145f2063) matched Rust across 22 Markdown states and 13 narrow table screens, including caret positions.
- [Frontmatter and formulas](https://github.com/fcoury/red-k1/commit/88dc0cd7b8dd9d5477b9d360c11242a8a8223885) use the same per-pane controls. Tests check that changing the display leaves the file intact.
- [Block rendering at `c85c9c5`](https://github.com/fcoury/red-k1/commit/c85c9c5c96e13ea78a0ba6ca30a9afad050858a2) matched 17 full screens at different widths. These covered frontmatter, math, display toggles and sample Mermaid diagrams. Graphs with cycles or edges that skip a level show their source.

These [comparisons](../tests/parity/evidence.json) ran on Apple Silicon. Image protocols, additional diagrams and some styling still need work.

### Why the first K1 check took 7.87 seconds

[Issue #5](https://github.com/fcoury/red-k1/issues/5) asked how much time K1 spent checking the source. The first run included native setup. In a separate fresh build, setup alone took **6.75 seconds**.

At [`8998cbe`](https://github.com/fcoury/red-k1/commit/8998cbeade2df6cef171ddf4974ef8eb19ac9689), the project had 41,121 lines of K1 and 3,636 lines of C and Objective-C, including tests, comments and blank lines. On an Apple M5 Max with K1 v2026.12.02, five uncached runs per command gave these median times **after setup**.

| Target | Full check | Check including test code, skipping runtime tests |
| --- | ---: | ---: |
| Terminal | 200 ms | 161 ms |
| Desktop | 190 ms | 183 ms |

**Keep embedded assets in the app.** Moving them into a submodule changed the median after a one-line edit from 140 ms to 136 ms across seven pairs. The ranges overlapped. More importantly, a cached check missed an invalid asset manifest. The [wishlist](../meta/k1_wishlist.md#language-gaps) describes how to reproduce the cache miss.

### What changed in the K1 code

| Issue | Decision | Example |
| --- | --- | --- |
| [#1 · Wishlist](https://github.com/fcoury/red-k1/issues/1) | Keep [concrete requests](../meta/k1_wishlist.md) for the language, standard library and third-party packages. | Track files read at compile time so editing a listed asset invalidates the cache. |
| [#2 · K1 features](https://github.com/fcoury/red-k1/issues/2) | Review compile-time values, generated code, expression macros and abilities at each milestone. | The [palette](../screen/palette.k1) computes all 256 sRGB channel values at compile time. |
| [#3 · Field log](https://github.com/fcoury/red-k1/issues/3) and [#6 · Language focus](https://github.com/fcoury/red-k1/issues/6) | Record K1 language wins and losses, line counts and timings in the [field log](../meta/k1_fieldlog). Keep editor comparisons here. | Explore's record update preserves two fields, but the old owner still needs to clear the copied arena handle. |
| [#4 · Native code](https://github.com/fcoury/red-k1/issues/4) | [Call C directly from K1](architecture.md#where-k1-calls-native-code) when the types and lifetimes are clear. | K1 passes Lua strings with explicit lengths and closes the VM. C still handles callbacks, allocation and protected calls. |

### What matched Rust and where K1 differed on 20 December

- **Editing.** At [`5637fac`](https://github.com/fcoury/red-k1/commit/5637facd5cebd49a8c0ae33ff353543358cfc217), 1,200 default per-key states matched Rust. Another 63 matched with `vim_register_prefix = false`. All 29 split-window grids matched, including cursor positions. A separate [panel comparison](../tests/parity/panels.py) matched all 16 NeoTree positions and preference snapshots.
- **Helix and plugins.** All 240 Helix scenarios matched across 5,556 key events. The [plugin comparison](testing.md#compare-plugin-runs) ran 39 bundled tests and compared scripted sessions for all 13 packages. The full plugin API remains open.
- **Vim registers at `5637fac`.** K1 enabled register prefixes by default. Typing `"ap` pasted from register `a`. With `vim_register_prefix = false`, K1 instead appended a literal `p`, matching [Rust Red at `705bf1bd`](https://github.com/codersauce/red/issues/533).
- **Guided tour.** The original comparison matched 18 of 20 checkpoints. K1 advanced after Undo and after closing the theme picker. Rust stayed on each step. The [later comparison](#guided-tour-progress) checks both transitions explicitly.

### Platforms and services

- **Linux.** At [`5421d01`](https://github.com/fcoury/red-k1/commit/5421d0194a4c6ea07c763e370b6e1156fc28036f), 148 runtime tests passed in each of the ordinary, optimized and sanitized builds. The build and installed package passed 234 process tests and 51 terminal replays.
- **Windows and Intel Macs.** The Windows x64 smoke test passed under Wine. Intel Mac packages passed static checks. Both still need native launch and input tests.
- **Copilot.** Both editors used a local provider to compare saved choices, device confirmation, displayed suggestions and accepted edits. Live sign-in still needs testing.
- **Remaining gaps on 20 December.** Other provider tests also used local fixtures. Built-in SSH transport, the full agent conversation pane and some desktop features remained open.

### Earlier milestones

- **[Style review](style-review.md).** The review covered all 89 original K1 files. Apple Silicon and Linux x86-64 passed the before-and-after checks. The recorded terminal output and caret positions matched.
- **Memory ownership.** The [arena migration](arena-review.md) grouped data by how long the editor needs it and removed 44 manual heap frees. After typing 256 bytes, committing the edit returned pending undo storage from 904 used bytes to zero.
