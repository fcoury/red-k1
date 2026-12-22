# Arena ownership review

**The editor now groups retained K1 data by lifetime.** Direct K1 heap calls fell to zero. The [ownership map](architecture.md#memory-ownership) describes the boundaries. This review compares `91430f8` with `6df672c`, using K1 v2026.12.02 and [the author's brief](https://gist.github.com/kolemannix/f398c73b6f2cf91ed4e46da74bf130ec/147936fc5e0df3be5338e302799d38bf12b51fed). It covers the memory conversion only. The [full port](port-plan.md) still requires behavior and platform comparisons.

## Source audit

Count matches across the tracked `.k1` files in each Git tree, including tests and comments. For the two function counts, use `\bfn destroy\b` and `\bfn destroy\(`. This distinguishes `destroy-item` and `destroy-search` from functions named exactly `destroy`.

| Measure | Before | After |
|---|---:|---:|
| K1 files | 189 | 190 |
| Whole-word `heap` matches | 115 | 1 |
| `free-in(heap)` | 44 | 0 |
| `owned/` | 300 | 0 |
| Functions starting with `destroy` | 24 | 19 |
| Exact `destroy` functions | 21 | 17 |

The only remaining `heap` match is the [Lua worker comment](../services/lua.k1#L1). Lua's [native allocator](../native/lua_vm.c) must resize and free individual blocks when the VM requests it. It caps the VM at 64 MiB. The VM, Tree-sitter, PCRE2, native windows, operating system handles and child processes still need their native cleanup.

The remaining teardown functions close those resources, detach dependents or release independently replaced regions. For example, [document teardown](../document/history.k1) retires the gap, line index, saved text, pending transaction and undo tree. A large paste, a save and a history rollover happen at different times. Each can retire old capacity without closing the document. The former string allocation wrapper has been deleted.

## What changed

- **Stable roots and reusable capacity** — [regions](../document/lifetime.k1) hold stable objects separately from the lists that index them. Copy a replacement before retiring the previous storage if the input may refer to it. Reacquire list entries by index after growth.
- **Edits and undo** — [Pending edits](../document/history.k1) coalesce adjacent typing in a buffer that starts at 256 bytes and grows with the insertion. Commit copies the final changes, selections and metadata once into the undo tree. Restored branches use the same representation.
- **Queries and commands** — pickers retire their result sets, previews and status independently. A Helix window keeps one compactable [jump history](../modal/helix-history.k1). Shrinking a [structural selection](../modal/helix-structure.k1) rewinds the corresponding saved expansion.
- **Async work** — a server, plugin, query or assist request owns its data beyond the current event. A failed activation preserves the previous worker. A consumed packet releases its storage while the worker stays alive.
- **Frames and sessions** — all three frontends share one [encoded row cache](../screen/grid.k1). Row replacement reuses capacity. Compaction includes unchanged rows. Disconnecting a client releases its queued data and frame while the owner retains the documents.
- **Husk** — only accepted REPL submissions enter the replay log. Each open document's index lives through one revision. Retired cancellation IDs are compacted.

## Retention under repeated use

Run `./tools/k1 test . --optimize --show-output -- test-lifetimes open-close-100-buffers`. [The tests](../tests/lifetimes.k1) measure all live chunks in the region under test. These are requested bytes, before the OS rounds mappings to pages. Peak values are sampled after each operation. They exclude temporary overlap while making a replacement.

| Exercise on Apple Silicon | Observation |
|---|---|
| [Open, paint and close 100 buffers](../tests/project.k1) | After every close, 9 tracked owners and 65,536 bytes of registry storage. All returned to the original baseline on shutdown. |
| Insert and remove 16,384 lines 32 times | Gap plus index held at 311,740 bytes after growth. |
| Type 256 adjacent bytes and capture the pending undo state | 904 bytes used in one 4,096-byte region. Commit rewound it to zero used bytes. |
| Restart 12 language servers, publishing 32 diagnostic sets each | No attachment survived shutdown. Owner counts returned to baseline each time. |
| Drain 10 full 128-message plugin queues, cancel timers, replace views and text | Sampled worker text peaked at 16,168 bytes. The inbox released all 128 packet regions on each drain. |
| Alternate an 8 KiB row and a short row 512 times | Cache peaked at 36,890 bytes with the other 23 rows unchanged. |
| Replace 512 Husk revisions and consume cancellation IDs | Registry and cancellation storage peaked at 8,192 bytes, excluding the current document index. |

An independent process check opened a second file with a header and 4,096 lines via `:edit`, then closed it with `:bd` 500 times. It used the real terminal and temporary files, validated the visible buffer after each command and checked terminal restoration on exit. Sampled resident memory stayed at 5,856 KiB before and 4,256 KiB after at every 100-cycle reading. Process memory includes the OS and allocator caches. The owner assertions provide the direct lifetime checks.

## Timing and memory

Four paired optimized runs on the same Apple Silicon Mac alternated which binary ran first. Each ran `--bench` and [the PTY latency check](../tools/latency.py) on temporary documents with services disabled. Every latency sample checked the saved bytes after 64 distinctive UTF-8 keystrokes. The timer ends when the terminal stream contains that glyph. It excludes the terminal emulator's own presentation time.

| 100,000 moves and redraws | Before | After |
|---|---:|---:|
| Median, ms | 2,088.5 | 1,879.5 |
| Range, ms | 1,837–2,450 | 1,775–2,479 |
| Reported scratch maximum, bytes | 67,072 | 67,072 |
| Retained row payload, bytes | 4,394 | 4,394 |
| Median maximum resident bytes | 3,366,912 | 3,342,336 |
| Median peak footprint, bytes | 1,663,288 | 1,687,864 |

The redraw ranges overlap. The converted build had a lower median and one slower run. The two process memory counters moved in opposite directions by about 24 KiB. The table reports both to avoid inferring total memory from the retained row payload or the active scratch chunk.

| Document and terminal | Median launch in ms, before → after | Median p50 input in ms | Median p95 input in ms |
|---|---:|---:|---:|
| 10 KiB, 80 × 24 | 6.61 → 5.89 | 0.090 → 0.085 | 0.163 → 0.136 |
| 10 KiB, 160 × 50 | 6.83 → 6.99 | 0.141 → 0.134 | 0.212 → 0.215 |
| 1 MiB, 80 × 24 | 7.92 → 7.84 | 0.098 → 0.086 | 0.229 → 0.155 |
| 1 MiB, 160 × 50 | 8.21 → 9.57 | 0.146 → 0.140 | 0.237 → 0.227 |
| 10 MiB, 80 × 24 | 18.24 → 18.59 | 0.106 → 0.091 | 0.318 → 0.188 |
| 10 MiB, 160 × 50 | 16.70 → 18.66 | 0.146 → 0.141 | 0.208 → 0.247 |

I repeated the two wider large-file cases in 12 additional pairs per size with the emulators stopped. The host was slower overall. For 10 MiB, the median of the p95 measurements moved from 2.851 ms to 2.008 ms. Three of 12 pairs were slower after conversion. The median paired launch change was +0.64 ms, split evenly between faster and slower runs. For 1 MiB, median p95 moved from 2.728 ms to 2.210 ms. The direction of the large-file tail difference changed across runs. There is no consistent regression or reliable speedup in these measurements.

## Verification

- **Apple Silicon macOS 27.3** — `make check verify sanitize bench` passed. Ordinary, optimized and sanitized runs each passed one static and 87 runtime tests, up from 68 runtime tests. The 22 keyboard cases, 51 PTY cases and 142 process tests passed. The separate benchmark within that run took 2,259 ms and checked saved bytes at all six sizes.
- **Terminal and desktop** — [`--compare-k1`](testing.md#reproduce-the-terminal-checks) matched all 51 original and converted terminal streams at both 80×24 and 160×50, including ANSI colors and cursor controls. A deliberate extra color escape failed at the first differing byte. AppKit handled key input, undo and project navigation. Both builds produced byte-identical 1080×680 captures of the same file. The ARM64 ZIP and mounted DMG passed the same native checks.
- **Memory stress** — a separate optimized sanitizer run of the converted code filled the real 10,000-node undo history twice. Each peak requested 10,325,592 bytes for history. One 64 MiB replacement exceeded the history byte budget including metadata. It survived undo and redo. The next single-character edit retired the oversized history, leaving at most 8 KiB. [The regular tests](../tests/lifetimes.k1) exercise the same rollover paths repeatedly at smaller limits.
- **Reference comparisons** — [Rust Red `705bf1bd`](https://github.com/codersauce/red/commit/705bf1bd203f49d99aeedd9468bad19a1ffa54bd) remained current on 20 December 2026. It regenerated 734 unchanged checkpoints in 138 scenarios, and passed the same 51 PTY cases. The integrated Helix tests passed 240 scenarios and 5,556 keys. All 13 bundled plugin scenarios and 39 plugin tests matched. The runtime check verified all 199 embedded assets.
- **Services and data** — Taplo and clangd formatted, undid, redid and saved correctly. A schema 2 session went from Rust to K1 and back, including unsaved Unicode changes and undo history. Both protocol v5 clients reconnected to the opposite owner. The Husk comparison matched 31 JSON-RPC messages and opened the selected live buffer. All five import preservation groups passed against K1 and the separately fixed Rust server at `3bb77f38`.
- **Linux x86-64** — in an isolated Debian guest under QEMU, `make check verify sanitize` passed all three 87-test runtime configurations, 22 keyboard cases, the 51 PTY replays and 142 process tests. The offline self-check also ran within a 128 MiB address-space limit. Both the GTK build and its unpacked archive passed real keyboard, clipboard, resize, save, undo, redo and quit checks under Xvfb.
- **Windows compatibility probe** — the migration and the separate `c7e96f5` Windows checkpoint were combined in a disposable source export. Under Wine, the terminal self-check and native desktop input test passed. A private console saved `λ💡seed` with CRLF. A desktop window saved `abcseedabc` after paste, undo and redo. The probe covered file locking, checkpoint replacement, two plugins and a session owner. It exposed missing supplementary glyphs in the experimental Windows renderer. Native Windows validation remains open.
- **Intel Mac** — both x86-64 binaries cross-compiled. Architecture, dependencies, local signatures, package checksums, ZIP extraction and DMG mounting passed. The ARM host could not execute them. These results do not establish Intel runtime parity or release signing.

## Issues found during verification

- The baseline's optimized Linux run missed two Markdown selections. One intermediate Mac run also missed a structural selection. Forcing a parser timeout reproduced the same failures at the affected keys. The [fixture runner](../tests/felix.k1) now gives the parser one second during recorded traces. The editor still uses 10 ms. Applying only this test change to the original Linux snapshot restored all 33 structural cases. The expected selections stayed unchanged.
- Randomly generated Helix input could submit a shell redirect and leave an empty file in the working directory. [The random test](../tests/invariants.k1) now cancels that prompt. The dedicated shell suite still executes controlled commands in isolated directories.
