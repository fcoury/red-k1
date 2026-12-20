# What 0.1 supports

This preview targets [Rust Red at 705bf1bd](https://github.com/codersauce/red/tree/705bf1bd203f49d99aeedd9468bad19a1ffa54bd). The K1 implementation has its own releases and storage. It covers a useful subset of Red. Passing the reference scenarios does not establish complete parity.

| Area | Available in red-k1 | Limits |
|---|---|---|
| Documents | UTF-8, joined emoji, tabs, CRLF, branching undo, splits, guarded save, disk-change detection | 64 MiB per buffer. History starts a new tree at its size limit. Only regular UTF-8 files are editable. Filesystem locks are advisory. |
| Vim | Motions, counts, operators, text objects, registers, marks, visual blocks, search, substitutions, dot and bounded macro playback | The command grammar, repeat semantics and Ex command set cover part of Vimlet. Regex matching uses PCRE2. |
| Helix | Directed selections, select and split by regex, change, yank, put, multi-cursor insertion and selection history | All 240 pinned editor scenarios pass. Other Helix commands, keymaps and services still need comparison. |
| Projects | Tree, file and buffer pickers, preview, project grep, Git changes and diff, explicit per-file stage and unstage | File enumeration uses local Git or find. Project search has an optional ripgrep backend. Ranking differs from FFF. The built-in tree and Git views cover only part of NeoTree and Git. |
| Presentation | Styled cells, incremental row output, wrap, line numbers, mouse, Red Dark and Light, user-supplied VS Code color roles | A line over 16 KiB scrolls horizontally. Some Unicode widths depend on terminal fonts. No inline images or rendered Markdown diagrams. |
| Syntax | Incremental Tree-sitter and syntax-aware targets in supported grammars. K1 has a lexical highlighter. | Trees are bounded by time and file size. The editor falls back to lexical coloring. It does not run all of Red's grammar queries. |
| Language servers | Full/incremental sync, diagnostics, completion, hover, definitions, references, symbols, formatting, rename and edit-only actions | UTF-16 only. Configured formatters accept stdin and stdout. Server-provided commands still need validation and dispatch. Multi-file edits require open, unchanged documents in this workspace. Numeric snippet stops, mirrors and nested defaults work. Snippet transforms and filesystem edits are unsupported. |
| Extensions | Isolated Lua workers, package validation, interactive commands, timers, editor fixtures and explicit RPC v1 plugins. | The host implements part of Red API 0.23.0. Unsupported methods return errors. Local and downloaded packages support enable, disable and update. The complete live SDK and native companions remain open. |
| Husk | `new`, local modules, empty offline installs, `check`, `run`, `test`, `repl`, editor callbacks and a stdio language server | K1 compiles to the bounded Lua VM. Some type checks and diagnostics differ. Rust crate adapters and portable extension bundles remain open. Organize imports sorts and deduplicates each contiguous group, preserving intervening code, comments and newline style. |
| Assistance | Explicit, ephemeral Codex or Claude requests. Single-target edits require review. Copilot suggestions require opt-in. | No full agent conversation pane, persistent provider threads, automatic completion or built-in Copilot login. Model integration was tested with local fixtures. |
| Recovery | Private checkpoints, schema 2 read/write, normal workspace reopening, `--resume`, branching undo, marks, jumps, registers and NeoTree folders | Recovery detaches paths that diverge from the saved base. Older plugin metadata may survive without an active view. Resuming a provider conversation and every legacy format remain unverified. Abrupt kills can lose input since the last checkpoint. |
| Live sessions | Authenticated Unix socket, v5 handshake, key and mouse input, chunked paste, row deltas, detach, reconnect and stop | One local client. K1 owners keep a private endpoint. If a K1 token is absent, `--attach` and `--stop` also recognize a same-user Rust Red endpoint and verify its owner PID. A shell filter may finish while detached. No SSH transport or server-side clipboard reads. |
| Desktop | AppKit, GTK 3 and Win32 frontends share the editor, keyboard, mouse, clipboard and cell renderer. | The Windows tests ran under Wine. Revide effects and image surfaces are incomplete. IME, accessibility and external displays need hands-on testing. |

## Decisions that matter when switching

- **Line endings.** As in Rust Red, opening a line with `o` or pressing Enter inserts LF. Existing CRLF bytes remain in place. A document can therefore contain mixed line endings.
- **Default keys.** Escape preserves an idle Normal-mode count. An unbound Ctrl-W in Insert mode types a literal `w`. Custom mappings take precedence.
- **Named registers.** By default a double quote in Vim Normal mode leaves the next key unbound to a register, matching Rust Red. Set `vim_register_prefix = true` to retain the earlier K1 shortcuts such as `"ap`, `"0p` and `"+y`.
- **Settings.** The parser accepts TOML and common Red configuration fields. Unsupported keys may have no effect. Named action mappings cover a subset of Red's catalog. Runtime settings such as a theme change apply to the current session.
- **Privacy.** Vim mode enables clipboard sync on yank by default. Set `clipboard.sync_on_yank = false` to keep ordinary yanks local. Normal and Insert mode macros do not trigger assisted submissions. The displayed context may include unsaved text.
- **Shell commands.** `:!` runs an explicit command through your shell. Ranged filters require the source revision to be unchanged. Commands can still change files or other state with your normal OS permissions.
- **Processes.** Configured language servers, provider CLIs and trusted native RPC plugins run with the user's permissions. Only choose executables and workspaces you trust. Native plugin processes are not sandboxed.
- **Distribution.** Local packages ran on Apple Silicon macOS and Debian x86-64 under QEMU. Intel Mac binaries passed architecture and signature checks only. Windows x86-64 builds use MinGW. The terminal ZIP and desktop installer ran in a disposable Wine profile. Native Intel Mac and Windows validation, release signing and notarization remain open. See [builds and checks](testing.md#cross-build-for-intel-macs-and-windows).

## What to test before regular use

Work in a disposable project first. Exercise an external disk edit, recover an interrupted draft and inspect the file bytes after saves. Try your actual mappings, target language and terminal. Keep the Rust editor available until these workflows match your needs.
