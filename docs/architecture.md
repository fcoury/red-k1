# How red-k1 works

**One K1 editor owns state.** Input from the terminal, desktop and detached client enters the same dispatch path. Service replies carry the context needed to decide whether an operation still applies.

```mermaid
flowchart TB
    CLI["Terminal · desktop · session owner"] --> E["Editor event loop"]
    E --> M["Modal commands"]
    M --> E
    E --> D["Document and history"]
    E --> W["Window tree and views"]
    D -->|ordered replacements| E
    E --> P["Frame of styled cells"]
    P --> CLI
    E --> S["Language servers, plugins and providers"]
    S -->|revision-checked replies| E
```

## Source map

| Start here | Responsibility |
|---|---|
| [main.k1](../main.k1), [build.k1](../build.k1) | Entrypoints, module boundary, compiler settings and native linking |
| [document/storage.k1](../document/storage.k1) | UTF-8 gap, byte and scalar line starts, lazy updates to the rest of the index |
| [document/history.k1](../document/history.k1) | Saved text, content revision, ordered changes and a branching undo tree |
| [editor.k1](../editor.k1) | Stable buffer IDs, coordinated edits, mark and view updates, active window |
| [modal](../modal/) | Key decoding into actions, Vim operators, macros, Helix selections, prompts |
| [screen](../screen/) | Wrapped rows, colors, hit testing, panes, pickers and overlays |
| [files](../files/) | File identity, guarded save, external changes and private recovery records |
| [services](../services/) | Child processes, protocol framing, result validation and application |
| [terminal](../terminal/), [sessions](../sessions/), [desktop](../desktop/) | Frontend lifetimes and one shared [service loop](../services/loop.k1) |
| [native](../native/) | OS-specific flags and structures, process and socket primitives, Lua and TOML adapters |

## Invariants

- The document is a separate K1 submodule. It cannot import the editor, the renderer or services.
- Every text change crosses `document.replace` in an active transaction. It records absolute byte and scalar offsets and owns the old and new bytes. Undo reverses the changes. Redo traverses the selected branch.
- Content revisions increase even on undo. Dirty state means the current bytes differ from the saved baseline. Several windows can share the same document and history.
- Cursor movement uses graphemes. Terminal geometry uses display cells. Language servers use UTF-16 units. Plugin ranges use scalar positions. Each boundary has a conversion with explicit units.
- Scratch memory lasts through an event or frame. Retained strings, output queues, undo records and previous frame rows have explicit owners. The TOML tree has one arena for the launch.
- Before an existing file is written, the editor checkpoints local state, locks a non-truncating descriptor and compares identity and bytes. A failed write attempts rollback. An in-place write cannot guarantee atomicity against power loss or a competing process ignoring locks.
- A late service result cannot silently edit a more recent document. Provider proposals also require a user decision. Only successful writes publish a new saved baseline.

