# Testing red-k1

Run `make verify` to build the optimized terminal binary and run both K1 test configurations, the Red replay corpus and Python process tests. `make sanitize` also exercises K1's sanitizer mode. Linux also runs the offline install check with a 128 MiB address space limit. A real model, account or clipboard is unnecessary for the test suite.

## What each check establishes

| Check | Evidence |
|---|---|
| [Settings and startup](../tests/parity/README.md#check-settings-and-recovery) | 89 startup comparisons, 182 help invocations, 258 settings and recovery cases, 620 checks across the 155 shipped settings and 134 resolved themes |
| [Offline self-check](../services/self-check.k1) | Editing, text, regex, TOML, 14 grammars, 134 embedded themes and the activation hooks of all 13 bundled plugins. Tests place broken overrides in both user and runtime paths. |
| [Keyboard protocols](../tests/key_protocol.py) | 22 Red cases for legacy input, Kitty and xterm negotiation, fragmented CSI and OSC, repeats and releases |
| [18 editor replays](../tests/red-k1-pty.json), [21 indentation replays](../tests/indent-pty.json), [12 tab replays](../tests/tabs-pty.json) and [12 command replays](../tests/ex-pty.json) | Real key bytes, process exit, exact saved content and restored terminal modes for Red 0.16.3 and red-k1 |
| [Indentation queries](../tests/indent.json) | 20 fixture decisions using the same Tree-sitter and Python rules as interactive editing |
| [Per-key reference states](../tests/reference.json) | 138 sequences and 734 checkpoints for text, dirty flag, mode, grapheme cursor, windows and selection. Each result must match the Rust trace directly. |
| [Helix conformance](../tests/felix.k1) | 240 Red scenarios and 5,556 keys across eight [unchanged fixture suites](../tests/felix/). Checks directed selections, content, registers, prompts, shell results and undo after each event. |
| [Helix reference](../tests/select-change.json) | Red's 17-step change of two matches, buffer switch, undo and redo, including directed selection ranges |
| [Randomized edits](../tests/text.k1) and [input](../tests/invariants.k1) | 4,000 replacements against flat text and two deterministic runs of mixed keys, Unicode, splits and resizes |
| [Process tests](../tests/) | Crash recovery, storage permissions, stale edits, LSP, providers, plugins, project navigation, Git and live sessions |
| [Filetype detection](../tests/filetypes.k1) | 2,751 cases and 601 supplemental probes from Red. The CLI and interactive editor share one detector. |
| [Husk](../tests/parity/husk.py) | 31 complete language-server messages and Rust Red’s unmodified HuskBuffers example with live buffer selection |
| [Lua scenarios](../tests/parity/plugins.json) | 39 tests in the 13 shipped plugins and 13 scripted 80×24 editor sessions, including every returned row |
| [Two-way session check](../tests/parity/wire.py) | Both version 5 clients attach, edit, paste, resize, detach, reconnect and stop the other editor’s owner. The Rust client also sends an Alt-click and checks both edited positions after reconnecting. |
| [Desktop test](../desktop/bridge.k1) | Native keyboard handling, committed text, Alt-click, two-caret insertion, undo, project tree and a frame capture |

Both native test fixtures and terminal inputs reach the production mutation path. A passing subset does not cover every mapping or every provider response.

## Compare command help

Run `python3 tools/cli_help.py /path/to/red --k1 bin/red-k1` with the pinned Rust release build. It checks the embedded command tree, nested help routes, long and short forms, exit codes and output streams. `--write` refreshes the manual from the reference. Only the executable name on the usage line changes. Use `red-k1 --help-k1` to see the additional preview switches.

## Reproduce the terminal checks

```fish
make build
python3 tests/replay.py --k1 bin/red-k1
python3 tests/replay.py --red red
python3 -m unittest discover -s tests -p '*_test.py' -v
```

To compare two K1 builds, run `python3 tests/replay.py --k1 bin/red-k1 --compare-k1 /path/to/previous-red-k1`. Each case runs in a new temporary directory at both 80×24 and 160×50. The runner checks saved files, exit status and terminal restoration, then compares the raw streams including styled text and cursor controls. On failure it shows the first differing byte.

Use an isolated copy of [Red's pinned source](https://github.com/codersauce/red/tree/705bf1bd203f49d99aeedd9468bad19a1ffa54bd) to regenerate the per-key fixture. Copy [tools/oracle.rs](../tools/oracle.rs) to that copy's `examples/red_k1_oracle.rs`. From that directory, pass the current fixture as input and write to a new path.

```fish
cargo run --locked --example red_k1_oracle -- /path/to/red-k1/tests/reference.json /tmp/red-reference.json
```

The driver uses Red's production test harness and bundled key config with services disabled. It overwrites only its designated test output. Review any changes before updating the reference. The K1 test compares every state and prints the first difference per scenario.

Run the [expanded live comparison](../tests/parity/README.md#compare-every-key-with-recovery-state) to check every buffer, split, viewport, register, mark and undo branch exposed by the session model. The original fixture still runs as part of `make verify` without a Rust build.

## Check both session clients

Copy [tools/wire-check.rs](../tools/wire-check.rs) to `examples/red_k1_wire.rs` in the isolated Red checkout. Build the example with `cargo build --locked --example red_k1_wire` there. From this repository run the following check with the two Rust executables. It creates a temporary home, waits for each owner to publish a private endpoint and checks file contents after disconnect and explicit save.

```fish
python3 tests/parity/wire.py .cache/reference/target/release/red .cache/reference/target/debug/examples/red_k1_wire
```

The Rust client locates the first source row with and without the breadcrumb bar. Both runs check the two-caret edit after reconnect and verify the file on disk is unchanged.

## Reconnect after losing a terminal

Run `python3 tests/parity/ssh_loss.py` to drop two local clients without sending the detach key. The same [test](../tests/parity/ssh_loss.py) runs under `make verify`. It starts an offline provider fixture and a shell filter, then waits for each to finish without a client. On reconnect it checks the owner PID, inline and undo IDs, selective revert, subsequent edits and a final explicit write. Shutdown must remove the session socket, PID and token.

For a transport trial, run the test and a loopback OpenSSH server inside the same disposable VM. Use an empty private directory shared by the driver and the test account. Supply `run(home, command)` with a Python function returning an argument list for each action. Each invocation must allocate a PTY, use the same test home and working directory, and run one of these commands.

| Action | Command on the guest |
|---|---|
| `start` | `red-k1 --detach=ssh-check notes.txt` |
| `attach` | `red-k1 --attach ssh-check` |
| `stop` | `red-k1 --stop ssh-check` |

Set `HOME` to the test directory and `XDG_CONFIG_HOME` and `XDG_STATE_HOME` to its `config` and `state` subdirectories. The Debian trial used a guest without a network adapter, an unprivileged account, temporary keys and a pinned host key. The driver terminated only the OpenSSH clients it started. No external provider account is needed.

## Check snapshot compatibility

`python3 tests/parity/roundtrip.py .cache/reference/target/release/red` creates a Rust owner in a temporary project, types a Unicode draft, then imports the dirty snapshot into K1. K1 undoes and redoes the draft, adds another edit and saves a new named workspace. The test copies the new file into the isolated Red home, runs the Rust terminal with `--resume`, traverses the history and checks the written file bytes.

## Compare Husk programs and editor integration

Use the pinned Rust Red source and release binary in an isolated directory. The script creates separate test homes and compares the complete JSON-RPC replies. It also loads the reference plugin from its original source path into the K1 terminal UI.

```fish
set red .cache/reference/target/release/red
env RED_K1_BINARY="$red" PYTHONPATH=tests python3 -m unittest husk_test
env PYTHONPATH=tests python3 -m unittest husk_test husk_lsp_test husk_plugin_test
python3 tests/parity/husk.py "$red" --source .cache/reference
```

The import regression tests apply the server’s actual edits across function and comment boundaries, blank lines, duplicates, CRLF and files with no final newline. Rust Red `705bf1bd` proposed deleting the intervening function. K1 sorts each contiguous group independently, as requested.

The CLI tests cover exit status, arguments, UTF-8, modules, lockfiles, test attributes, REPL state and recovery from failed input. They exercise a subset of the language and do not require a provider account or a Rust adapter build.

## Compare plugin runs

Use the same input file to check either executable. Each check runs the plugins' own Lua assertions and compares the scripted editor reports, including request IDs, revisions, open dialogs and screen text. The reports do not contain terminal colors. The seven generated packages add nine more tests.

```fish
python3 tests/parity/plugins.py .cache/reference/target/release/red
python3 tests/parity/plugins.py bin/red-k1
```

Use `--update` only with a reviewed reference build after changing a scenario or the pinned Red revision. Inspect the JSON diff before committing it. The authoring worker uses simulated time, process events and service replies. A passing fixture does not establish that a real process or server works.

## Check live language servers

Run `python3 tests/parity/servers.py` with Taplo and clangd on PATH. The script opens temporary TOML and C documents in a real terminal, checks the visible edits and undo steps, and verifies that only the explicit write changes the file. Use `--taplo PATH` and `--clangd PATH` to select specific installations.

Run `python3 tests/parity/clang_completion.py .cache/reference/target/release/red` to drive a real C member completion with both editors. Use `--sync` for clangd's single-threaded test mode or `--clangd PATH` to select a binary. The test verifies eight settled screens, including diagnostics, the styled menu and undo, and checks that the original file stays untouched while a second file receives the expected bytes.

## Measure interactive work

```fish
./bin/red-k1 --bench
python3 tools/latency.py --red red
python3 tools/latency.py --red red --completion
python3 tools/latency.py --red red --rust-source
```

The first command runs 100,000 movement and redraw events and samples scratch and retained frame bytes. The second launches both programs with background services disabled. At two terminal sizes and three file sizes it times each unique glyph until its UTF-8 bytes appear on the terminal stream. It verifies all text after saving. It excludes actual display time. Red's startup time includes terminal negotiation with a synthetic terminal. The last command turns on automatic completion from open buffers so that typing also exercises candidate scanning and filtering.

## Check the desktop app

From an interactive macOS login session, run `make desktop`. Select a new output path for each capture. The test uses a hidden window.

```fish
"./bin/Red K1.app/Contents/MacOS/red-k1-desktop" --desktop-test /tmp/red-k1-view.png document/history.k1
```

The [desktop check](../desktop/bridge.k1) also commits an ASCII `i`, Japanese text and a combined emoji on a separate buffer. It verifies one literal insertion and undo per commit. AppKit exercises the marked text callbacks, cancellation and candidate rectangle. GTK emits composition signals. Windows tests the UTF-16 conversion and queue directly. These checks do not switch the user's keyboard input source or test a live candidate menu.

On macOS the hidden test also queries AppKit's text area for a selection containing a combining mark and a wide glyph. It checks the visible text, selected range, screen rectangle, hit test and focus label. For a live check, use VoiceOver to read a file in Normal mode, select a line, open a split and run a search. Verify the spoken selection and focus follow the visible editor, then compose and cancel text with your usual input method.

## Cross-build for Intel Macs and Windows

On Apple Silicon, run `make bootstrap` first. The [cross compiler](../tools/cross.py) needs Git, Cargo, the Xcode command line tools, CMake and Python. Each target uses a separate copy of K1 at the pinned release. The first build downloads the matching LLVM archive and verifies its SHA-256 digest. The [Windows build](../tools/windows.py) also extracts [checksum-pinned MinGW headers and libraries](../tools/windows_sdk.py) into its own cache.

```fish
make intel-mac
make windows
```

- `bin/intel-macos/` contains a terminal binary and an app bundle. The build checks the x86-64 architecture, system library links and local signatures. Test both on an Intel-compatible Mac before claiming runtime support.
- `bin/windows/` contains two x86-64 programs and two test executables. The build checks the console and GUI subsystems, imported DLLs, manifest, icon and version metadata. It uses the GNU Windows ABI. The programs do not require an installed MinGW toolchain.
- To reuse a verified local LLVM installation, run `python3 tools/windows.py --llvm-root .cache/intel-macos/k1-source` after `make intel-mac`. The driver still checks the pinned archive digest.

### How Red targets Windows

Red carries a [Windows patch](../packaging/k1-windows.patch) for K1 v2026.12.02. Stock K1 at that revision has no Windows target. The [build driver](../tools/windows.py) applies the patch to a separate compiler checkout and runs the compiler and module setup on macOS.

- **Compiler.** `--target intel64-windows` selects LLVM’s `x86_64-w64-windows-gnu` target. Clang and LLD link the application against MinGW-w64 libraries and a separate `libk1rt-windows.a`. [Win32 runtime hooks](../native/windows/runtime.c) supply arena memory, heap allocation and console I/O.
- **Editor.** [`-Dwindows`](../build.k1) selects the Win32 adapters and omits libuv. Adding `-Ddesktop` builds the [native window](../desktop/window-win.c) with the same K1 editor. The patch covers only part of the standard library. For example, `std/watch` is unavailable. [Plugin watches](../services/plugin-watch.k1) poll [Win32 file metadata](../native/windows/files.c) directly.

### Check the Windows programs

The [recorded checks](compatibility.md#decisions-that-matter-when-switching) cover the GNU binaries and installer under Wine. Native Windows execution and the MSVC target remain unverified.

Run `python tests/windows_smoke.py bin/windows` in a Windows desktop login. The [smoke test](../tests/windows_smoke.py) copies all four executables into a fresh temporary directory, checks file operations and worker startup, sends Unicode input to a private console, starts and stops a session, and captures a hidden desktop frame. Use `--capture test.png` to keep the image. With a font covering U+1F4A1, check that each lightbulb occupies one two-cell slot in both the text and the tree. If running the test executables directly, use an empty directory because they create files in their working directory.

The session owner loads a test Lua plugin to create, copy, rename, inspect and remove entries inside the temporary directory. Check the typed replies, original and copied bytes and the missing directory. This test does not use the system Recycle Bin.

For an additional compatibility check, pass `--wine wine64` in an isolated Wine environment with an X display and the standard Z drive mapping. Keep native Windows results separate from Wine results.

### Package for Windows

- After `make windows`, run `make stage-windows` to generate the terminal ZIP and a separate desktop setup source ZIP under `bin/packages`. Each comes with a SHA-256 checksum. Unpack the source ZIP on a build host and run `ISCC.exe windows.iss` with [Inno Setup 7](https://jrsoftware.org/isdl.php).
- With both executables in `bin/windows` and ISCC on PATH, `make package-windows` produces the terminal ZIP and the compiled installer. You can pass a compiler path with `python3 tools/package.py --windows --iscc /path/to/ISCC.exe`.
- The [installer](../packaging/windows.iss) registers **Red K1** under **Open with** for text files in the current user's profile. It leaves the default editor up to the user. The optional desktop shortcut starts unchecked. These local builds are unsigned.
- Test in a disposable profile. Record the existing text association, install to a path with a space, open a document with a space in its name and check the saved bytes. Reinstall before removing the app. Verify the text association and unrelated user files survived, and that the Red K1 shortcuts and registrations are gone.

## Verify an update offline

Use `python3 tests/parity/update.py --minisign /path/to/minisign` on a Mac or Linux build host. The test uses [Minisign 2](https://jedisct1.github.io/minisign/), tar, the local compiler and the native libraries built by `make build`. It builds two versions in a temporary directory and signs a local archive with a disposable test key. A local stand-in for curl records every request. This leaves the installed editor and normal build keys alone.

The test checks the release tag, checksum, archive member type and count, version, self-check, detached session lock and final binary bytes. It builds two more candidates with a broken theme and a failing plugin activation. It checks that failures preserve the old executable and remove the staging directory.

A standalone release needs a public key compiled from [release-keys.txt](../packaging/release-keys.txt) and an installer-created `.red-k1-install.toml` beside the CLI. The receipt identifies schema version 1, the standalone source and the exact build target. The CLI uses curl to fetch the stable release and Minisign to verify `SHA256SUMS.txt.minisig`. The trusted comment binds `SHA256SUMS.txt` to the release tag. Tar extracts only the expected executable from the matching archive. Neither a receipt nor release metadata can add a signing key. The desktop updater only checks availability.

The fixture also runs a real editor with an unsaved document under both `notify` and `auto`. It verifies that notifications leave the binary untouched until `:update`, a background replacement leaves the original process running, and the pending document only changes on disk at `:wq`. Builds with embedded release keys claim one automatic check per executable path per 24 hours. Use `[updates]` with `mode = "off"` to opt out. The ordinary development build skips scheduled checks.
