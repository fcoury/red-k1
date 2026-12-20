# Style review at `4283f85`

The [file checklist](style-files.tsv) records all 180 paths at the end of the review. Of the 89 K1 files in `f99dd49`, 84 changed and five already met the review criteria. The checklist includes this report and excludes 42 files from editing, including the five frozen JSON test fixtures.

The review applied the [pinned style guide](https://github.com/kolemannix/k1/blob/v2026.12.02/docs/ai_docs/k1.md#style) in six batches. Each passed `make check` and `make test`. A comparison of K1 parser tokens across all 89 files identified the changes beyond comments, punctuation and spacing. These were local names, constant names and storage, receiver shorthand, extracted expressions and equivalent non-empty checks. External names such as session `Rgb` and LSP `textDocument` retain their wire spelling. Changes to pane representation, edit results and command behavior belong to the next milestone.

## Validation

The baseline was a separate checkout of `f99dd49`. Both builds used K1 v2026.12.02. No JSON fixtures changed.

| Check | Before | After |
|---|---|---|
| macOS ARM64, `make verify` | 22 keyboard cases, 38 tests in both profiles, 14 terminal replays, 51 process tests | Same |
| macOS ARM64, `make sanitize` | 38 passed | 38 passed |
| Linux x86-64 under QEMU, `make verify` and `make sanitize` | 22 keyboard cases, 38 tests in each of three builds, 14 terminal replays, 51 process tests | Same |
| Terminal comparison | Rust source file, cursor movement, Insert, undo and vertical split | Identical ANSI stream, text and caret positions |
| macOS desktop | AppKit input, undo, project tree, frame capture | Passed. Repeated captures of the same input on both builds matched byte for byte. |
| Rust Red `705bf1bd` client | Input, paste, resize, heartbeat, detach, reconnect, stop | Same |
| 100,000 movement and redraw events | 1,981 ms median | 1,932 ms median |
| Scratch / retained row bytes | 66,584 / 4,320 | 66,584 / 4,320 |

The timing comparison alternated builds on the same host, three runs each. Other builds were active. Treat these numbers as a regression check. An initial desktop capture differed by up to five levels per RGB channel. Recapturing the baseline matched the styled build exactly.

The independent Rust driver regenerated all 734 original states at `705bf1bd`. Real PTYs confirmed all four input sequences responsible for the nine preview exceptions. Those differences remained in the style commit.
