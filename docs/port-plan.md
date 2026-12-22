# Red K1 port plan

**Complete the style review, migrate memory ownership, then match Rust Red and Revide feature by feature.** Keep each milestone in separate commits. [Milestone 1 passed](style-review.md) on macOS ARM64 and Linux x86-64. [Milestone 1.5](arena-review.md) compares the existing port at `91430f8` with the arena migration at `6df672c`.

## Baselines

When a port needs a workaround for a missing language feature, standard library API or package, record a concrete request in the [K1 wishlist](../meta/k1_wishlist.md).

At each milestone, record user-visible changes, differences from Rust Red, test results and remaining gaps in the [port log](port-log.md). Use the [K1 field log](../meta/k1_fieldlog) for language and compiler wins and losses, source size and compile times. Link the code and explain which K1 feature helped or got in the way.

| Purpose | Revision | How to use it |
|---|---|---|
| Style baseline | Red K1 `f99dd493854fd8382b695caa9da582b5e9319bb0` | Compare the cleaned-up editor with this build. |
| Language conventions | [K1 v2026.12.02, Style](https://github.com/kolemannix/k1/blob/v2026.12.02/docs/ai_docs/k1.md#style) | Check ambiguous cases against the bundled tests and libraries. |
| Existing replay fixtures | Rust Red [`9887f406`](https://github.com/codersauce/red/tree/9887f406e619eaad4c4599b5841a01e524690364) | Preserve these expectations through milestone 1. |
| Frozen catalog | [Upstream Red `main` on 2026-12-20](https://github.com/codersauce/red/tree/705bf1bd203f49d99aeedd9468bad19a1ffa54bd) | Build `705bf1bd203f49d99aeedd9468bad19a1ffa54bd` in an isolated checkout with its lockfile. |
| Current editor target | [Upstream Red `main` on 2026-12-22](https://github.com/codersauce/red/tree/8d4f5bb0a05c16494cd1f8001247fc011853cbb8) | Compare new work against `8d4f5bb0a05c16494cd1f8001247fc011853cbb8`. Keep the historical catalog until its evidence has been reviewed. |

[Two commits separate the Rust revisions](https://github.com/codersauce/red/compare/9887f406e619eaad4c4599b5841a01e524690364...705bf1bd203f49d99aeedd9468bad19a1ffa54bd). Include restored NeoTree folders and both Revide Mac DMGs. Record new upstream commits at each milestone boundary. Before final acceptance, pin the latest upstream commit again, list all changes since the target, and verify the affected features and full regression suite. State the exact accepted revision.

### December 22 update

[Ten commits changed upstream](https://github.com/codersauce/red/compare/705bf1bd203f49d99aeedd9468bad19a1ffa54bd...8d4f5bb0a05c16494cd1f8001247fc011853cbb8). Follow the [comparison instructions](../tests/parity/README.md#compare-the-updated-editor) to list additions and removals without treating an unchanged test name as a pass.

| Change | What to verify |
|---|---|
| `8d4f5bb0` | Agent edit preconditions, diagnostics, unchanged files on rejection and undo after success |
| `8b081672`, `493ceeb9`, `a5b8e0e3`, `684227ae`, `cae2e650` | Dialog frames, status colors, selection, pointer and paging behavior, compact footers and help |
| `63053129`, `37901488` | NeoTree help without losing the worker, Git prompts and confirmations through editor dialogs |
| `b50527b7` | Revide typing, cursor movement, completion limits, redraws and allocations |
| `03f2c266` | Respect the locked Wasmtime update in full Rust builds. Standalone Husk remains excluded. |

[Upstream #554](https://github.com/codersauce/red/pull/554) advanced main to [`5da5f2e1`](https://github.com/codersauce/red/commit/5da5f2e1e198b32cf39fd60a1d605699901e8971) with one test-only change. The editor and dependency inputs are identical to `8d4f5bb0`. The [Helix RPC comparison](../tests/parity/rpc_helix.py) waits for the plugin’s command reply after the document edit appears. It checks the next user edit, both saves, undo and a delayed command after switching documents. Pass `--strict` to include the extra cursor at the old column in the comparison.

Keep the package versions and checksums of the full upstream build for acceptance. Record the exact omissions for any smaller comparison build. A terminal run alone cannot verify Revide or complete this update.

## K1 review at each milestone

Review the changed K1 code against the pinned compiler and its examples.

- **Compile-time values.** Can `#static` compute fixed data once? [Palette conversion](../screen/palette.k1) tabulates every 8-bit sRGB channel and checks the result against the runtime formula.
- **Generated code or types.** If two declarations must change together, could one schema generate both? Prefer a direct layout check for a small external structure, as in [syntax nodes](../services/syntax.k1).
- **Expression macros.** Does an expression need the caller's scope or conditional evaluation? Keep ordinary functions when passing values works.
- **Abilities.** Can different types supply the same operation to one algorithm? [Tab policies](../document/tabs.k1) let fixed and variable stops share cursor motion.

Keep changes that remove repeated work or prevent drift. Compare behavior with the previous build and record the results in the port log.

## Milestone 1 · Style and comments

**Success means every first-party file has been reviewed and the preview still behaves the same.** Keep the same compiler, dependencies, test expectations and nine documented differences throughout.

### 1. Capture the starting point

- Run the checks below against the baseline in a disposable checkout. Save revision, OS, compiler, test results and representative terminal and desktop output. Investigate existing failures before editing the affected code.
- Make a per-file checklist from `git ls-files`. Mark each entry reviewed, changed, or excluded with a reason. Record the review commit. Include new files before closing the milestone.
- Apply the K1 guide to **all 89 tracked K1 files** (11,038 lines). Review supporting C, Objective-C, Lua, Python, Rust, shell, build and CI files for clarity and comments using each language’s conventions. Check examples and docs for stale explanations.
- Leave third-party sources, licenses, generated output, binaries, assets and fixture bytes untouched. Review first-party manifests and generators at their source.

### 2. Set the pattern and work in small batches

Start with [editor.k1](../editor.k1) and [build.k1](../build.k1). Give the long records and module configuration room to breathe. Review this sample before repeating the conventions across the remaining files.

| Batch | K1 files | Comments worth adding where the rule is hard to infer |
|---|---:|---|
| Root entrypoints and build | 4 | Who writes editor state, which views share a document, native link requirements |
| `document/` and `files/` | 8 | Byte, scalar and grapheme offsets, undo ownership, save and rollback order |
| `terminal/`, `screen/` and `desktop/` | 16 | Borrowed input, frame lifetime, display cells, hit testing and native layouts |
| `modal/` | 22 | Key precedence, pending operators, selection direction and repeat behavior |
| `services/` and `sessions/` | 33 | Cancellation, revision checks, trust, protocol versions and reconnection |
| `tests/` | 6 | Reference provenance, unusual sequences and the regression each test protects |

### 3. Apply the same review rules everywhere

- Use kebab-case, uppercase constants with underscores, noun names for types and fields, verb names for operations and `-fn` for callback pointers. Prefer field and parameter shorthand when the type supplies the name.
- Break long records, literals and calls across lines. Align assignments in multiline literals. Keep single-use record types anonymous where clear. Prefer `non-empty()`, direct method receivers, and `ns for` for type operations where equivalent.
- Prefer valid zero defaults, `new` for required fields, `as-x` for a view and `to-x` for an owned copy. Check `span` versus growable `list`, `int` for ordinary integers and `#static` for constant tables. Apply an idiom only if it preserves lifetime, layout and behavior. Record structural changes for milestone 2, including pane variants and typed edit errors.
- Preserve externally visible spelling, enum tags, field order, native symbols, wire keys, config names, plugin APIs and literal strings. Check reflection and serialization before renaming a field. Keep allocator calls explicit for retained values.
- Comment **why** a rule exists, when borrowed data expires, or which external behavior demands an unusual branch. For example, explain why undo owns both byte strings before the input arena resets. Remove stale comments. Skip narration of obvious operations.

### 4. Prove behavior stayed the same

- After each batch, run `git diff --check`, `make check` and the affected tests. Review the diff manually. K1 v2026.12.02 has no source formatter.
- At the milestone boundary, run `make verify` and `make sanitize` on Apple Silicon macOS and Linux x86-64. On macOS run `make desktop` and the [desktop smoke test](testing.md#check-the-desktop-app). Exercise [Rust Red’s session client](../tools/wire-check.rs).
- Compare saved bytes, modes, styled output, caret and desktop behavior against the baseline. Confirm the replay fixtures and exception list are byte-identical. Check for new allocations or slower redraws in touched hot paths with `make bench`.
- Close the checklist with **zero unreviewed files, no new failures and no observable changes**. Label the final style commit so changes after it are easy to review.

## Milestone 1.5 · Arena ownership

**Passed on macOS ARM64 and Linux x86-64.** The [migration report](arena-review.md) records the source audit, memory and latency measurements, and platform coverage. Future work follows [Kole’s guidance](https://gist.github.com/kolemannix/f398c73b6f2cf91ed4e46da74bf130ec) and the [lifetime map](architecture.md#memory-ownership). Keep behavior, wire keys, saved data, settings and dependencies unchanged. The migration kept Windows platform changes in a separate checkpoint.

1. Measure the current tests, memory and latency. Add lifetime tests that force growth, scratch resets and repeated replacement. Prove memory levels off during use and returns to baseline after teardown.
2. Finish the picker first. Review query replacement, cancellation and payloads that outlive a picker.
3. Convert the app, buffer and text owners. Keep the document submodule independent. Move pending edits and committed undo trees in a separate change.
4. Convert modal state, services and plugin workers. Test reload failures and late replies. Keep resource shutdown explicit.
5. Bound retained rows, transport buffers, session state and Husk history. Remove redundant per-field cleanup and document each remaining independent allocation.
6. After each batch run `git diff --check`, `make check` and affected tests. At the boundary repeat `make verify`, `make sanitize`, `make bench`, the session comparisons and desktop smoke checks. Compare to the starting build and record the results before resuming parity.

## Milestone 2 · Full parity with Rust Red

**Make Red K1 indistinguishable from Rust Red and Revide in every in-scope workflow.** Compare the same inputs, settings, files and project state on every supported platform. Keep one K1 editor behind the terminal, desktop and session clients. Use Rust Red for comparison only.

**Scope agreed on 21 December 2026**

- Match Rust defaults. Keep K1-specific behavior opt-in. In Vim mode the double quote is unbound unless `vim_register_prefix = true`.
- Stop migrating the Husk toolchain and legacy Husk plugins. Keep earlier implementations and their regression tests, including the import fix that preserves unrelated code. Exclude dedicated Husk work from acceptance. Shared behavior such as opening files, editing Markdown, language packs, Lua and RPC remains in scope.
- Keep the Vim block cursor on the character that a command will edit after following a hover link, choosing a diagnostic, shifting indentation or reloading changed text. [Rust issue #535](https://github.com/codersauce/red/issues/535) tracks the stale display column. Check those frames separately and compare all edits, saved bytes and undo against Rust.
- Preserve Helix selections when the mouse wheel moves the viewport. Keep the cursor and status on the actual edit target, hiding the cursor when the target scrolls out of view. [Rust issue #536](https://github.com/codersauce/red/issues/536) tracks the extra cursor. Before a selection exists, let the wheel move the edit target as Rust does.
- When a theme or buffer picker plugin is disabled or unavailable, leave it disabled. Block filter keystrokes and paste until the user presses Esc. [Rust issue #547](https://github.com/codersauce/red/issues/547) records the edits this prevents.
- Show control bytes as a dot in both editing models. Keep CRLF intact and let Vim `$x` delete the last visible character. Use the same display-cell range for block selection and deletion, including a tab or wide grapheme at either endpoint. See [#548](https://github.com/codersauce/red/issues/548), [#549](https://github.com/codersauce/red/issues/549) and [#550](https://github.com/codersauce/red/issues/550).
- Return success on confirmed session shutdown, purge only the removed plugin’s data, and shrink docks before they obscure the active edit target. See [#551](https://github.com/codersauce/red/issues/551), [#552](https://github.com/codersauce/red/issues/552) and [#553](https://github.com/codersauce/red/issues/553).
- Limit composer read and restore to the owning plugin and preserve newer work. Allow RPC clipboard writes only after a user invokes a command or panel action. With AI enabled, match Rust’s commit-message requests for every enabled plugin, including at startup.
- Queue immediate Document Symbols input for its picker. Escape cancels the request and discards the queued filter. Verify the original bytes and undo history even if the server fails or replies late. [Rust issue #546](https://github.com/codersauce/red/issues/546) tracks the Normal-mode edits this prevents.
- Allow all Lua plugins to search through links outside the workspace when they explicitly request `follow=true`. Keep it off when the option is absent or false. Test both file and directory links.
- Require side-by-side automated comparisons, native platform checks and real workflow trials before sign-off. Record untested hardware or integrations as blocked. A passing Linux run or Windows emulation alone cannot establish native behavior on another platform.
- Integrate tested changes in the primary K1 checkout on `main`. Keep the local issue monitor responsible for issues opened by `kolemannix` and their author’s follow-ups. The fleet delivers patches. Keep Git pushes and pull requests outside this workflow.

### 1. Make missing behavior visible

Create a machine-readable checklist in `tests/parity/`. Each row needs a stable feature ID, Rust source or scenario, mode and platform, expected behavior, K1 owner, test or manual procedure, result and tested revisions. Start unverified. Track missing, partial, blocked and verified items separately.

Generate entries from the CLI, action and command registries, default keymaps, config, bundled assets, plugin schema, grammar queries and release matrix. Supplement them with parser-only commands, Rust integration and inline tests, shipped help, [preview limitations](compatibility.md) and workflows that cross subsystems. Review each in-scope reference test for a K1 equivalent or document why it only exercises Rust internals. Fail CI if a catalog entry has no row or a verified row loses its evidence.

**Resolve platform feasibility early.** The [Red release workflow](https://github.com/codersauce/red/blob/705bf1bd203f49d99aeedd9468bad19a1ffa54bd/.github/workflows/release.yml) ships terminal and desktop builds for macOS ARM64 and x86-64, Linux x86-64 and Windows x86-64. The pinned K1 compiler needs [local patches](testing.md#cross-build-for-intel-macs-and-windows) for Windows and Intel Macs. K1 now cross-builds both. GTK passed in an isolated Linux guest. The Windows GNU binaries passed under Wine, and Intel Mac packages passed static checks. Verify launch and input on both native platforms. If compiler, native libraries or desktop support need porting, track that work explicitly and revalidate any new toolchain. A blocked platform keeps the milestone open.

### 2. Strengthen the comparison tests

- Build both editors with pinned inputs. Give each an isolated home, workspace and copy of the same data. Keep the installed editor, settings, credentials and recovery files untouched.
- Regenerate [per-key expectations](../tools/oracle.rs) from the target, review the changes and retain the original corpus. The driver disables several services and the [current comparison](../tests/reference.k1) checks only a subset of editor state.
- Compare every buffer, directed selections, marks, registers, pending input, undo branches, split tree, focus and viewport. Capture visible caret, styled cells, file bytes, exit status and protocol messages. Normalize only incidental values such as temporary paths and timestamps.
- Resolve the nine differing checkpoints from the [style baseline](style-review.md) in four sequences. Replay CRLF with `o` and Enter, Insert Ctrl-W and Escape after a count through actual terminal input. If the driver disagrees with the running reference, fix the driver and preserve both regression cases. Remove the overrides and the code that merges them into expectations.
- Require raw matches for all **734 checkpoints in 138 sequences**, all **18 terminal replays**, and every new case. Add independent checks for data loss, permission boundaries and stale edits. Escalate unsafe reference behavior for a decision and keep the discrepancy open.

### 3. Port complete workflows in dependency order

For each slice, reproduce a gap in Rust Red, add a failing K1 test, implement it in the shared owner, then compare both builds. Test failure and cancellation as well as success. Apply milestone 1’s style and comment rules to every new file. Paths in the reference column are relative to the pinned Rust repository.

| Order and scope | Reference sources | Evidence required |
|---|---|---|
| 1. Startup, settings and commands | `src/main.rs`, `src/cli.rs`, `src/config*.rs`, `default_config.toml`, `src/command*.rs`, `src/action*` | Flags, in-scope subcommands, aliases, precedence, defaults, errors, completions, help, onboarding, tutorials and updates. Test existing scripts, configuration and runtime paths in an isolated installation. |
| 2. Documents, windows and editing | `src/editor/file_vim*`, `src/editor/felix*`, `scripts/felix/`, `src/buffer*`, `src/undo.rs` | Both editing models, prompts, motions, operators, macros, repeat, multiple selections, clipboard, splits, undo, file conflicts and saves. Run the 240 additional Felix scenarios through Red’s editor integration, including all 5,556 events. Check limits on large files and long lines. |
| 3. Rendering and input | `src/terminal_*.rs`, `src/text_layout.rs`, `src/ui/`, `src/theme/` | Terminal negotiation, keyboard and mouse, Unicode, wrapping, resizing, themes, icons, panels, notifications, Markdown, links, images and diagrams. Compare real input and rendered output at multiple sizes. |
| 4. Languages and services | `crates/red-filetype/`, `src/queries/`, `src/lsp/`, `src/formatter.rs` | Reuse 2,751 filetype fixtures. Check language packs, syntax, indentation, text objects, diagnostics, completions and snippets, navigation, edits, commands, format-on-save, server restarts and timeouts. Use fixtures and real servers. |
| 5. Plugins and project tools | `src/plugin/host_api.json`, `src/plugin_contract/`, `plugins/`, `tools/fff-parity/` | Cover API 0.23.0’s 149 calls, 50 events and 59 Lua helpers, RPC v1, package trust, overrides and reload failure. Run all 13 bundled plugins. Compare shipped search ranking, Git workflows and NeoTree restoration of expanded folders. |
| 6. Agents and inline assistance | `src/agent_backend/`, `src/codex/`, `src/claude/`, `src/copilot.rs`, `src/inline_*` | Conversations, streaming, tool approvals, cancellation, history, reconnect, inline review and sign-in. Use deterministic providers in CI and authorized live smoke tests before sign-off. |
| 7. Recovery and live sessions | `src/session*`, `src/headless/`, `docs/DETACH.md` | Round-trip copied schema 2 snapshots and older supported data. Test both directions of protocol v5, authentication, crash recovery and reconnect after SSH loss on the same host. Verify background jobs, plugins and providers survive detach. |
| 8. Revide and distribution | `crates/revide/`, `packaging/`, `.github/workflows/release.yml` | Native menus, dialogs, associations, IME, accessibility, clipboard, rendering, effects, settings and updates. Install and launch each required package, including Mac ZIPs and DMGs. Verify signatures and checksums where applicable. |

### 4. Accept the port

- Every in-scope feature on each applicable platform has passing evidence against the final Rust revision. No missing, partial, blocked, untested or waived differences remain. Record the counts in the local verification report.
- Re-run the comparison suite on release builds. Exercise installed packages, old user data, real terminal and desktop sessions, and required live integrations. Record any unavailable environment as blocked.
- Measure startup, visible typing, scrolling, search, large-file editing, memory and shutdown on equivalent workloads. Set budgets from repeated reference runs before optimizing. Investigate regressions outside measured variation.
- Test switching to K1 and back with copies of existing projects and state. Document installation, compatibility and rollback. Confirm the shipped editor runs without Rust Red installed.
- Refresh the [compatibility guide](compatibility.md) and [testing instructions](testing.md) from the results. Record both commit IDs, platforms, package hashes, comparisons and manual checks. Keep any unresolved item visible and retain preview status until it passes.

Passing the existing suite is an early checkpoint. Completion requires the full inventory and end-to-end evidence above. A later upstream change opens a new comparison against the recorded revision.
