# red-k1

A standalone rewrite of [Red](https://github.com/codersauce/red) in [K1](https://github.com/kolemannix/k1). The terminal and the AppKit, GTK and Win32 frontends share one editor. They run independently of Rust Red.

**0.1 is a preview.** You can edit projects, use Vim or selection-first Helix controls, and try language servers and approved inline edits. Keep Rust Red available for workflows that need its full plugin host, agent pane, or desktop features. See the [compatibility guide](docs/compatibility.md) for tested behavior and limitations.

The [port log](docs/port-log.md) records milestones, test results and differences from Rust Red. The [port plan](docs/port-plan.md) describes the remaining work for Red and Revide parity. See the [style review](docs/style-review.md), [ownership map](docs/architecture.md#memory-ownership) and [arena measurements](docs/arena-review.md) for the K1 implementation.

## Open a project

In the terminal, `red-k1 .` opens a read-only directory listing. Use **Enter** or double-click to open a row in Vim mode, **-** to go up and **R** to refresh. Press **Ctrl-E** for the project tree. Pass `--root` to change the workspace.

```fish
./bin/red-k1 .
./bin/red-k1 main.k1
./bin/red-k1 -c editing_model=helix main.k1
```

On a fresh installation, press **Esc** to start editing, **Enter** for a guided tour or **i** for the quick tour. The **c** key creates an optional starter config without replacing an existing file. Use `:welcome` to reopen the panel, `:tutorial resume` to pick up a lesson, `:tutorial next` to skip it or `:tutorial quit` to return to the project. `:whats-new` and `:changelog` show the [release notes](CHANGELOG.md). Use Tab to switch views, `[` and `]` to select links, and Enter to open one. Set `fetch_release_notes = false` to use only the installed copy.

In the guided tour, use `:tutorial next` after undoing your first practice edit with `u` and after closing the theme browser. To advance automatically at both steps, set `tutorial_auto_advance = true` at the top level of your K1 config.

Inside a command or search prompt, **Up** and **Down** recall entries starting with the text before the cursor. **Tab** and **Shift-Tab** cycle command and argument choices. Helix accepts `:hsplit 'first file' 'second file'`.

Run `:learn` for four hands-on Essentials lessons. `:learn essentials 2` starts the second lesson. The final lesson saves a temporary `practice.txt` outside your project. `:learn next`, `:learn restart` and `:learn quit` control the current exercise.

Press **i** to insert, **Esc** to leave Insert mode, **u** to undo and **Ctrl-R** to redo. Type **:wq** and press Enter to save and close. **Space ?** opens the command palette. Filter it by title, alias, category, shortcut or a `:` command. **Ctrl-H** and **Ctrl-L** recall confirmed queries in supported pickers.

**F1** or **Alt-/** shows keyboard shortcuts for the current context. Press **Tab** for all bindings, **/** to search and **Enter** to finish searching. Press **Enter** again to run an action from the current context. **Esc** clears the filter or closes help.

## Build from source

Use Apple Silicon macOS 15 or newer, or x86-64 Linux. Install a C compiler and system headers, CMake, Make, Python 3.10+, curl and tar. On macOS, use the Xcode Command Line Tools. Git enables repository-aware file finding and version control. Project search runs in a K1 worker. Set `search.backend = "rg"` to use ripgrep instead.

```fish
make bootstrap
make build
make verify
./bin/red-k1
```

- `make bootstrap` checks the SHA-256 digest of [K1 v2026.12.02](https://github.com/kolemannix/k1/releases/tag/v2026.12.02) and extracts the matching compiler, modules and bindgen into `.toolchain/`. Set `K1_HOME` to reuse an existing installation of that version.
- For a linked worktree, use a directory name like `red-k1-feature`. A dot in the final directory name can break [K1's generated JSON decoders](meta/k1_wishlist.md#language-gaps) with the pinned compiler.
- The first build checksums and compiles the native sources listed in [vendor/sources.json](vendor/sources.json) and [tools/patterns.sh](tools/patterns.sh). Matching Cargo archives can be reused. Native builds use the K1 release compiler. Cross-builds also need Cargo to build a patched compiler.
- `make desktop` builds and locally signs `bin/Red K1.app` on macOS. Double-click the app and use **⌘O** to open files or a directory. The terminal binary also works on its own.
- On Linux, `make desktop` builds `bin/red-k1-desktop` with GTK 3 development files and pkg-config. The [cross-build instructions](docs/testing.md#cross-build-for-intel-macs-and-windows) cover Windows and Intel Mac builds from Apple Silicon.
- `make sanitize` runs the native K1 tests with the compiler's sanitizer option. `make bench` measures redraw memory and terminal output latency.

## Common tasks

Use `red-k1 --help`, `red-k1 help plugin api` or `red-k1 husk help run` to discover commands. `red-k1 --help-k1` lists additional preview switches. [Compatibility](docs/compatibility.md) tracks behavior still being ported.

| Task | Keys or command |
|---|---|
| Files, buffers, project search | **Ctrl-P**, **Space b**, **Space g** |
| Directory buffer in Vim | `:edit .`, **Enter** to open, **-** for the parent, **R** to refresh |
| Select text in Vim | Double-click a word, triple-click a line, or **Alt**-drag a block. Drag beyond the window to scroll. |
| Project tree | **Ctrl-E** in Vim or `:NeoTree`, **j k h l**, **Enter**, **Esc** to return, **q** to hide |
| Split and focus | **Ctrl-W v**, **Ctrl-W s**, **Ctrl-W w**, **Ctrl-W h j k l** |
| Move a pane to an edge | **Ctrl-W H J K L** |
| Zoom, maximize, balance | **Ctrl-W z**, **Ctrl-W _**, **Ctrl-W =** |
| Adjust a divider | **Ctrl-W r**, then arrows or **h j k l**, **Esc** to finish, or drag the divider |
| Find and replace | **/**, **?**, **n**, **N**, `:%s/pattern/replacement/gc` |
| Edit history | **u**, **Ctrl-R**, **g-**, **g+** |
| Markdown headings, task, fenced code | **Space o** or `:MarkdownOutline`, **gT**, `:yank-code-block` |
| Follow a Markdown link | **gx** here or **Ctrl-W x** in a reusable split. **Ctrl-O** goes back. |
| Select, copy, paste | **v**, **V**, **Ctrl-V**, **y**, **p**. Enable `vim_register_prefix = true` for `"ayy`, `"ap`, and `"+y`. |
| Match a pair, tag, or conditional | **%** goes to its partner. **g%** follows branches backward. Use **[%** and **]%** for unmatched groups. |
| Jump through code in Vim | **]f** goes to the next function, **]c** to the next class, and **]m** to the next call. Use **[** to go backward. |
| Edit a syntax object in Vim | **dif** deletes a function body. **vaf** selects the whole function. Use **c**, **m**, or **k** in place of **f** for classes, calls, or comments. |
| Swap adjacent objects in Vim | **Space ]a** and **Space [a** move a parameter. **Space ]m** and **Space [m** move a function. |
| Select more occurrences | **Ctrl-N**, then **c** to edit or **d** to delete |
| Jump back or forward | **Ctrl-O**, **Tab** |
| Comment or change a function | **gcc**, **cif**, **daf** in supported syntax trees |
| Run a shell command or filter | `:!command`, `:%!sort`, `:jobs`, **Ctrl-C** to stop the selected job |
| Find a changed file in Helix | **Space g**, type a filter, **Ctrl-N** or **Ctrl-P** to select, **Enter** to open |
| Inspect Git changes | **Space G** or `:GitDashboard`, **Tab** to focus the diff, **?** for actions |
| Browse themes and set light and dark preferences | **Space t**, then **Ctrl-T** |
| Save a one-time workspace snapshot | `:SessionSave work` |
| Recover the latest interrupted session | `red-k1 --resume` |
| Restore a snapshot | `red-k1 --session work` from the same project |
| List and recover interrupted drafts | `red-k1 --list-recovery`, `red-k1 --recover NAME`, or `:recover` |
| Start and leave a live session | `red-k1 --detach=work main.k1`, **Ctrl-\\** to detach |
| Reconnect or stop | `red-k1 --attach work`, `red-k1 --stop work` |

## Configuration

Red K1 reads `$XDG_CONFIG_HOME/red-k1/config.toml` or `~/.config/red-k1/config.toml`. Runtime state goes under `$XDG_STATE_HOME/red-k1` or `~/.local/state/red-k1`. The editor can read Rust Red's saved sessions. It writes its own checkpoints and workspace data under the K1 state directory.

Use `:set rnu` and `:set nornu` for relative line numbers. The longer spellings are `:set relativenumber` and `:set norelativenumber`. Use `:wrap` and `:nowrap` for wrapping. To keep K1’s additional `:set` options, including `:set wrap?`, `:set ro` and `:set tabstop=2`, add `k1_set_options = true` at the top of your config.

Starting without files restores the last completed workspace for that directory. Named files reopen from disk, while unsaved scratchpads retain their text. Starting with `--resume` prefers a recoverable draft even when a clean snapshot is newer. Use `--import-red PATH` to load an explicit snapshot copy. Checkpoints can contain source text, registers and private plugin data.

`:SessionSave work` writes a Red schema 2 file at `workspace-work.json` in the K1 state directory. Use a separate temporary Red home to [test the return trip](docs/testing.md#check-snapshot-compatibility).

Open `:plugins` to search language packs. It refreshes the catalog in the background. If the catalog is unavailable, select **Add custom source** to use a local checkout. Installed entries offer updates, enable or disable, and removal. Removal preserves saved plugin data. Native grammars require a separate approval tied to the displayed bytes.

Use `red-k1 plugin list` to see installed packages. `red-k1 plugin install --path DIR` links a local checkout. `red-k1 plugin catalog` lists available language packs. Installation can add commands that run with your user permissions. Review packages before enabling them. Use `red-k1 language trust NAME` only after reviewing the native grammar. A different digest requires a fresh approval.

**RPC clipboard access.** When clipboard support is enabled, invoking an RPC command or panel action lets that plugin write once, up to 1 MiB. The terminal can set a lower limit. K1 rejects automatic startup writes, macro playback and multi-action key sequences. A shortcut mapped directly to one command can copy. Disable this access with `clipboard.enabled = false`, which also turns off the editor’s system clipboard. [The permission rules](docs/architecture.md#memory-ownership) describe the timing and ownership checks.

Use `--runtime-files` to see which plugins and themes come from user settings, `RED_RUNTIME` or the bundled catalog. Run `--eject themes/nord.json` to customize a copy. Lua ejection includes the plugin’s modules. Use `plugin api list` to explore the Red 0.23.0 catalog and `plugin api describe editor.info` to inspect a call. The live host is still incomplete.

Run an existing plugin's checks, or try a new package in a disposable editor.

```fish
bin/red-k1 plugin check @buffer_picker
bin/red-k1 plugin test @neotree
bin/red-k1 plugin new demo-picker --template picker
bin/red-k1 plugin test demo-picker
bin/red-k1 plugin try demo-picker DemoPicker --fixture demo-picker/tests/two-buffers.json --json
```

## Husk scripts and extensions

`bin/red-k1 husk new hello` creates a package. Use `husk check hello`, `husk run --locked hello`, `husk test hello` or `husk repl` with the same binary. Opening a `.hk` file starts the embedded language server under the default settings.

With Cargo on the path, `bin/red-k1 husk crate inspect NAME --path DIR --offline --json` resolves a local Rust dependency in a disposable project. It reports features, targets and build requirements without building the crate. Local inspections can use the built-in `serde_json` 1.x interface profile.

With `k1_plugin_commands = true`, use `:PluginLoad path/to/plugin.hk` or `:PluginLoad path/to/Husk.toml` for a trusted legacy extension. The editor also loads configured local scripts from `[plugins]` at startup. Husk commands share the Lua plugin worker’s limits and host permissions. The `plugin check`, `test` and `try` author tools accept Lua entries.

Use `:statusline` to preview the layout. Move between columns with **h/l**, select a field with **j/k**, and move it left or right with **H/L**. **K/J** reorders it, **x** removes it, **s** saves, and **Esc** cancels.

Use `:config-diagnostics` to inspect ignored settings and jump to a reported line. `:plugin-status` shows current plugin activity and rejected reloads. Pick a syntax with `:ft` or restore automatic detection with `:syntax auto`.

Run `:!command` for a shell job or `:%!command` to filter a document. **Esc** returns to editing while the job continues. Use `:jobs` to review captured output or cancel the selected command with **Ctrl-C**. Open `:messages` for issues that need attention. You can also click the notification line.

In either view, **/** searches summaries and details, **f** cycles filters and **j** or **k** selects a row. **Ctrl-D** and **Ctrl-U** scroll details five rows at a time. **y** copies the details to the default register, including the suggested remedy. **Enter** or **d** dismisses the item. On a running job it marks the item read and lets the job continue.

Use `:NeoTreeDocumentDirectory` to start in the current file’s directory or `:NeoTreeFileWorkspace` to show its workspace. **Tab** marks a path. **Ctrl-R** clears the tree clipboard. Set `k1_file_tree = true` to use the original K1 sidebar with **Ctrl-E**, `:tree` and a lone directory argument.

**/** searches for a path, **D** searches directories and **f** keeps a filter after Enter. **Ctrl-X** clears the filter. Use **a** to create a file, **A** for a directory, **r** to rename, **c** to copy and **m** to move. A trailing slash in a new name creates a directory. Brace lists like `src/{one,two}.rs` create several entries.

**d** asks before permanently deleting files. **T** requests the system Trash. Cancel is selected by default. Choose Accept or type **y** to proceed. An open file keeps its text and undo history after removal. Save it under another name with `:w path`. Use Finder’s Put Back on macOS. On Linux and Windows, **u** requests restoration of the last batch sent to Trash.

Panel placement is saved independently for each workspace. Use `:panel-layout-reset neotree` to restore the project tree’s default side and size, or `:panel-layout-reset` to reset all panels in that workspace.

Use `:diffdisk` to compare unsaved text with the current file. **Enter** keeps both versions by default. **Tab** selects Overwrite. K1 checks the file again before writing. Use `:registers` to inspect recorded macros and `:undotree` to inspect changes. For example, `:register a iHi<Esc>` stores a macro you can play with **@a**.

## Reading Markdown

Use `:markdown-conceal`, `:markdown-extended-marks`, `:markdown-tables`, `:markdown-frontmatter`, `:markdown-mermaid` and `:markdown-math` to switch individual features in the current pane. Math starts off. Moving into a rendered block with a line-number command reveals the underlying text. The display does not create edits or undo records.

## Themes and overrides

Press **Space t** or run `:ThemeBrowser` to preview a theme. **Enter** saves the choice and **Esc** restores the original palette. **Ctrl-T** opens light and dark preferences. Enable automatic switching there to follow your terminal. Use **Tab** to switch between preferences and **Ctrl-R** to include all themes.

Put VS Code JSON themes under `~/.config/red-k1/themes/`. A theme needs `colors` and `tokenColors` after inheritance. To try a file for this session with `:theme /path/to/theme.json`, enable `k1_theme_commands = true`. This setting also enables `:themes` and `:colorscheme`.

Start with [examples/config.toml](examples/config.toml). Options load in order from built-in defaults, the user file and repeated `-c key=value` arguments. `--config-file PATH` selects another TOML file for that launch.

```fish
./bin/red-k1 --check-config --config-file examples/config.toml
./bin/red-k1 --print-config -c theme=red-light.json
```

`--print-config` emits the effective TOML and a commented copy of the resolved theme. `--check-config` reports the file, line, column and fallback for each problem. The editor keeps valid fields when another field fails. If the entire file is unreadable or malformed it disables plugins, language servers, AI and format-on-save. Each `-c` override must pass validation before the next one applies.

Use `extensions` and `shebangs` inside `[languages.NAME]`. Language-server document selectors use `file_extensions`.

Helix defaults to no wrapping and five rows of scrolloff. Vim mode leaves `"` unbound by default. Set `vim_register_prefix = true` to enable named-register shortcuts such as `"ap` and `"+y`. Set `vim_visual_swap = true` to let `o` swap the cursor and anchor in Visual mode. Ordinary yanks sync to the clipboard by default. To keep them local, set `clipboard.sync_on_yank = false`.

## Coding tools

- **Unavailable pickers.** If the theme or buffer plugin is unavailable, K1 blocks keyboard edits and paste. Press **Esc** to resume editing. The plugin stays disabled.
- **Buffers.** Press **Space b** in Vim or Helix, **Ctrl-J** in Vim, or run `:BufferPicker`. Enter switches to the selected buffer. **Ctrl-S** and **Ctrl-V** open a saved file in a horizontal or vertical split at its remembered cursor. **Alt-P** or **F4** toggles the preview. Set `k1_buffer_picker = true` for K1’s original shortcut behavior.
- **Find Files.** Press **Ctrl-P** in Vim or **Space f** in Helix. Set `k1_file_picker_commands = true` to also enable `:find` and `:FilePicker`. Type a filename or part of a path, then add `:42` to jump to line 42. **Ctrl-E** shows hidden and ignored files, **F6** resets the filters and **Ctrl-R** refreshes the file list. Filter choices follow the Git checkout. **Ctrl-S** and **Ctrl-V** open splits in Helix. To use those split keys in Vim, set `vim_file_picker_splits = true` at the top of your configuration.
- **Find in Files.** Press **Space g** in Vim, or run `:ProjectSearch` in either editing mode. **Alt-F** toggles following symbolic links. It starts off and the picker remembers your choice. Following links can include files outside the project. **F6** resets the filters. Lua plugins can also request this behavior per search with `red.workspace.search_content({pattern = "word", regex = false, follow = true})`.
- **Document Symbols.** Press **Ctrl-T** in Vim or run `:LspDocumentSymbols`. Type to filter while the server is working. **Esc** cancels a pending request and discards the filter without changing your document.
- **Language settings.** Use `:languages reload` after editing filetype, grammar, comment, indentation, server or formatter rules. Open buffers keep their unsaved text and undo history. To return a manual syntax choice to filetype detection, run `:syntax auto`. Files without a syntax provider keep their filetype and use plain text by default. Set `k1_lexical_highlighting = true` at the top level for K1’s extra keyword and string colors.
- **Language servers.** Installed servers can start when you open a supported document. Configure a trusted command under `[lsp.servers.rust]`, `[lsp.servers.k1]`, or another language. Configured servers can run project code. In Vim mode, try **gd** for definitions, **K** for hover, **Space f** to format and **Space r** to rename. In Helix, use **Space k** for hover and **Space =** to format. Both modes use **Ctrl-Space** for completion in Insert mode.
- **Inlay hints.** The bundled `inlay_hints` plugin shows type hints at the end of a line when the server supplies them. For parameter names too, set `parameter_hints = true` under `[plugin_config.inlay_hints]`. Hints stay out of saved files.
- **Helix changed files.** Press **Space g** to list tracked changes and untracked files. Use **Ctrl-F** and **Ctrl-B** to page the preview, **F4** or **Alt-P** to hide or show it, and **Esc** to cancel. After opening a file, **Ctrl-O** returns to the previous selection.
- **Git dashboard.** Use **j** and **k** to move between files, **/** to filter and **Tab** to inspect a patch. **s** stages a file from the list or a line from the diff. **u** unstages the corresponding item. These commands change the Git index. Set `k1_git_commands = true` to use K1’s original **Space G** picker, **Ctrl-D** preview, `:GitStage`, `:GitUnstage`, `:GitStatus`, `:Git` and current-file `:GitDiff` commands.
- **Git commits.** Press **c** in the dashboard and choose **Write message** to draft locally. When AI is enabled, **Generate message** sends the branch name, staged diff and recent commit messages to the configured Codex provider. The default history limit is 20 messages. Review staged content before choosing it. Set `history_count = 0` under `[plugin_config.git.commit_generation]` to omit history. Edit the draft, use `:w` to commit, or `:q` to cancel.
- **Plugin access to AI.** When AI is enabled, any enabled Lua plugin can send text it chooses to the configured Codex provider through `agent.generate_commit_message`, including at startup. Enable only plugins you trust. Set `disable_ai = true` to block these requests.
- **Extra language commands.** Set `k1_lsp_commands = true` at the top of the config to enable `:format`, `:rename`, `:CodeAction`, `:diagnostics`, `:references`, `:symbols`, `:LspStart`, `:LspStop`, `:LspRestart` and `:LspInfo`.
- **Inline assistance.** Press **Space i** to ask about the selected text, enclosing function or current line. **Enter sends the instruction and target to your configured provider.** Press **Esc** with an unsent prompt to delete, edit or save it. Saved drafts stay in the running editor. Reopen one from **Space H** or click its marker. **Ctrl-P** and **Ctrl-N** recall earlier prompts from this workspace.
- **Review and control.** Set `inline_context_preview = true` to inspect the source before sending with **Ctrl-S**. Use `:Ask question` for a separate read-only request. **Esc** hides its result and `:AgentResult` reopens it. When reviewing a proposal, **a** applies it without saving, **s** applies and saves, and **d** declines.
- **Agent conversations.** Press **Space A** to write a Codex prompt. **Enter** sends the question and eligible editor context, including unsaved text. Native Codex asks for workspace trust first and can change files outside Red undo. Set `native_codex = false` under `[agent]` to restrict Codex to the editor tools. **Editor tools can still edit and save files.** They can read eligible files and unsaved text, navigate, open splits, create workspace directories and annotate source. **Tab** switches between the follow-up field and transcript. **Ctrl-W l** returns to the editor from the default left pane. **Ctrl-C** stops the current turn. Use `:AgentSendQueued` to resume held follow-ups or `:AgentDiscardQueued` to drop them.
- **Codex settings.** Under `[agent]`, `args` and `env` configure the conversation process. `enabled_mcp_servers` grants access by exact name. `enabled_codex_features` enables individual extensions. Both lists default to empty. Conversations inherit the provider’s web search setting. `:Ask` keeps web search and external tools disabled.
- **Native approvals.** When Codex asks about a command or disk patch, use **↑** and **↓** to read it. **Enter** defaults to Decline. To allow it once, select **Allow once** with **Right**, then press **Enter**. If the provider changes the patch, Red withdraws the old question. These changes fall outside editor undo.
- **Agent activity.** Click **Activity** to expand a turn. From the composer, press **Tab**, move to the summary with **j** or **k**, and press **Enter**. Open **View all details…** to inspect command status and output. Press **q** to return to the conversation. `:AgentActivity` toggles the latest activity summary.
- **Follow edits.** In the Agent pane, press **Alt-F** to preview edits over the original file. **Alt-J** and **Alt-K** jump between changed sections. **Alt-Q** starts a question about the marked line if the draft is empty. A follow-up still uses the original document as context. Click the preview to open that file, or press **Alt-F** again to detach. Set `follow_tool_calls = true` under `[agent]` to start with Follow enabled.
- **Agent edits.** Clean files save automatically. Red refuses edits that would overwrite your unsaved work. For other edits to a dirty file, press **u** to keep both sets of changes unsaved, **Right** then **Enter** to save both, or **n** to decline. The choice applies to this file and conversation until you save or rename the file. Use **u** in the editor to undo the Agent’s transaction. Undo changes the buffer. Use `:w` to persist it.
- **Edit history.** Run `:AgentHistory` to inspect edits in open files. Use **j** and **k** to select an edit, **Tab** to inspect the diff and **a** to switch between all edits and Agent edits. Press **?** for actions or **r** to revert the selected transaction in memory. The affected buffer stays unsaved. Press **u** there to undo the revert.
- **Review changed files.** Click **Review** above the edited files, or run `:AgentChanges`. Filter by path or line number, then press **Enter** to open that location. Clicking a file in the conversation opens its first changed line.
- **Agent rename.** A language server can preview a rename across files. Applying it leaves the changes unsaved, even for files Red opened in the background. Undo works separately in each buffer. A two-minute preview expires when its turn ends or a target changes.
- **Agent plugin access.** The Agent can consult Lua API help and check drafts without activating them. To expose a read-only Lua command, the plugin must declare `agent = true` and a result type. Add its exact name under `[agent]` with `plugin_commands = ["sample/CountBuffers"]`. Each call uses the last successfully loaded sources and a filtered editor snapshot.
- **Inline comments.** Use **Space ] c** and **Space [ c** to move between comments, and **] i** or **[ i** to cycle through overlapping comments. **Space v** opens the details. Press **c** there to choose an overlapping item. **Space x** dismisses a comment and **Space X** clears the buffer’s comments. **Space C** adds a sample. Comments stay in memory and leave the source file and undo history alone.
- **Conversation history.** Use `:AgentSessions` or **Alt-S** in the pane. **Tab** changes scope. **Alt-P** previews the last exchange without opening the session. **Esc** restores your draft. **Enter** or a click continues the selected history in a new thread. The provider receives the original message text, including attached context. **Alt-C** clears the view and keeps context. **Alt-W** hides the pane. **Alt-N** starts over and drops queued follow-ups.
- **Conversation model.** Use `:AgentModel` before the first question or **Alt-M** inside the pane. Choose the model, then the reasoning effort if offered. Opening the picker can query provider metadata. Choosing a new model during a response leaves the current turn running.
- **Inline history.** Press **Space H** to search conversations, **v** to cycle through the source and changes, or **Space N** to reopen the last background result. **r** continues a conversation and **R** prepares a recheck. Local recovery snapshots include submitted prompts, replies and target text by default. Set `persist_inline_history = false` to keep history in memory only. `:InlineHistoryExport file.json` writes a new private file. Press **D** then **y** to forget one conversation.
- **Copilot.** Disabled by default. `:Copilot enable` saves your choice. **Existing configurations with `copilot.enabled = true` send eligible files, including unsaved edits, to the configured language server automatically as you type.** Use `:Copilot disable` to stop the server and save that choice. Set `disable_ai = true` to block all requests. Run `:Copilot signin` for device authorization, `:Copilot signout` to end it and `:Copilot status` to check the connection. Signing out preserves the enabled preference. Use `:Copilot complete` or **Alt-\\** for a manual request, **F4** to inspect a suggestion, **Ctrl-L** or **Tab** to accept, and **Esc** to dismiss.
- **Plugins.** Try `:AgentHistory`, `:ProjectSearch`, `:BufferPicker` and `:ThemeBrowser` to run the bundled Lua commands. Use `:plugin-status` to inspect configured plugins. Set `k1_plugin_commands = true` for `:PluginLoad path.lua`, `:PluginUnload name`, `:Plugins` and `:RpcLoad directory`. Lua scripts run in restricted workers. `:RpcLoad` starts a native process with your user permissions. Only load packages you trust.

### Edit red-k1 with its own language server

Run `./tools/edit main.k1` to start the matching K1 language server in this trusted checkout. The equivalent fish commands are below.

```fish
set -l k1home "$PWD/.toolchain/v2026.12.02"
env K1_HOME="$k1home" PATH="$k1home:$PATH" ./bin/red-k1 -c lsp.servers.k1.command=k1lsp main.k1
```

## Project guide

- [Architecture and ownership](docs/architecture.md)
- [Compatibility and limits](docs/compatibility.md)
- [Validation and reference fixtures](docs/testing.md)
- [License](LICENSE) and [dependency notices](THIRD-PARTY.md)
