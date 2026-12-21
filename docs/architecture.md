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

## Where K1 calls native code

K1 can call C symbols directly. Use a binding when the argument types and lifetimes are clear. For example, [Lua source and results](../services/lua.k1) pass explicit byte lengths, and K1 copies the result before another call clears the stack. A C adapter is useful when it keeps platform headers, callbacks or library layouts in one place.

The [macOS and Linux build](../tools/native.sh) compiles the seven top-level C files. The [Windows build](../tools/windows-native.sh) shares the Lua and TOML adapters and substitutes Win32 operations for the other five.

| K1 owner | Native contract to preserve |
|---|---|
| [Terminal](../terminal/device.k1) | [POSIX](../native/posix.c) signal handlers only set flags. Interrupted reads wake the loop. [Windows](../native/windows/terminal.c) translates console records into the same input stream. |
| [Children](../services/child.k1) | [POSIX](../native/child.c) sets up nonblocking pipes, process groups and signal masks. [Windows](../native/windows/child.c) limits inherited handles and puts the child in a job before resuming it. |
| [Sessions](../sessions/endpoint.k1) | [Unix sockets](../native/endpoint.c) use different peer credential APIs on macOS and Linux. [Windows named pipes](../native/windows/session.c) reject remote clients and expose the server PID. K1 handles the protocol. |
| [Files](../files/disk.k1) | [POSIX](../native/files.c) and [Windows](../native/windows/files.c) expose file identity, non-truncating open, locks and checkpoint replacement. K1 decides whether the current bytes permit a save. |
| [Grammars](../services/grammar-trust.k1) | K1 approves the bytes. The [POSIX loader](../native/grammar.c) publishes without overwriting and opens with local symbol visibility. [Windows](../native/windows/files.c) restricts DLL lookup to the library directory and System32. |
| [Settings](../services/config.k1) | [TOML](../native/config.c) returns a struct by value and uses a tagged union. The adapter exposes borrowed fields until K1 finishes copying the settings and frees the tree. |
| [Plugins and Husk](../services/lua.k1) | [Lua](../native/lua_vm.c) keeps the bounded allocator, instruction hook and protected calls together. K1 controls the source graph and owns returned text. [The plugin decoder](../services/lua-json.k1) copies strings and containers onto the Lua stack before releasing K1 scratch. |

For another migration, check both native implementations and test the failure paths. Replacing a call with an API that retries an interrupted read, for example, can delay terminal signal handling.

## Invariants

- The key dispatcher reports each resolved action to plugin subscribers. [Event snapshots](../services/plugin-events.k1) contain coordinates and IDs, so they survive an edit without borrowing document text. A sequence number prevents a second notification for the outer key of a mapping or macro.
- The document is a separate K1 submodule. It cannot import the editor, the renderer or services.
- Every text change crosses `document.replace` in an active transaction. It records absolute byte and scalar offsets and owns the old and new bytes. Undo reverses the changes. Redo traverses the selected branch.
- Content revisions increase even on undo. Dirty state means the current bytes differ from the saved baseline. Several windows can share the same document and history.
- Cursor movement uses graphemes. Terminal geometry uses display cells. Language servers use UTF-16 units. Plugin ranges use scalar positions. Each boundary has a conversion with explicit units.
- A [screen row](../screen/layout.k1) keeps its source column and wrapped indent separately. The same conversion places the caret, diagnostic text and mouse targets. Indentation on continuation rows occupies screen cells without inserting bytes.
- Scratch memory lasts through an event or frame. Retained strings, output queues, undo records and previous frame rows have explicit owners. The TOML tree has one arena for the launch.
- Before an existing file is written, the editor checkpoints local state, locks a non-truncating descriptor and compares identity and bytes. A failed write attempts rollback. An in-place write cannot guarantee atomicity against power loss or a competing process ignoring locks.
- A late service result cannot silently edit a more recent document. Provider proposals also require a user decision. Only successful writes publish a new saved baseline.

## Memory ownership

The event loop owns the editor. A retained allocation belongs to the shortest lifetime that includes all its readers. Give it that owner's arena explicitly. Scratch space stays local to one tick, frame or callback. A queue, cache or undo record that survives the tick needs its own copy, including the strings inside any nested records.

| Owner | Lifetime | What ends sooner |
|---|---|---|
| Practice editor | A tour or lesson | A separate app owns practice text, undo, key state and pickers. Only the project app writes session snapshots. The last Essentials lesson uses a private temporary directory and checks file identity and bytes on save. Exiting closes the practice app and removes its unchanged note. |
| Launch configuration | Until the editor finishes | Each parse attempt can be discarded on error. The editor borrows the effective settings. |
| App | One editor invocation | Buffer IDs identify independently closed documents. The pane table holds views, so several windows can share a document. |
| Inline assistance | One request or parked draft | A live request owns its source, provider IDs and window ID. Each unsent [draft](../services/inline-drafts.k1) owns its strings and an edit-tracked byte range. Reopening checks the source before releasing the draft. The [display layout](../screen/inline-activity.k1) adds rows for the marker without changing document offsets. Only submitted turns enter recovery and export. |
| Picker | Open through selection, cancellation or restart | Search results belong to one query. Reuse hit storage. Replace the preview and status when their contents change. Copy a chosen action before closing. |
| Theme browser | One open picker | The picker owns a separate preview palette. The original palette survives file removal and failed saves. A terminal reports appearance for one attachment, and reports received during a preview apply when it ends. |
| Search | Pattern change or buffer edit | The app owns the compiled pattern. Each document caches byte ranges by pattern generation and revision. Navigation and painting borrow the same ranges across wraps, Markdown projections and split windows. |
| [Syntax highlighting](../screen/query.k1) | One grammar on one buffer | The parser owns its full-document tree, queries and compiled predicates. A large Rust viewport can borrow the current tree or own a temporary tree for one paint. Its partial tree never serves editing commands. The theme owns the resolved colors and font styles. |
| Document | Buffer installation through removal | Text and line capacity grow with the largest live edit. The saved baseline changes on successful writes. Selection storage belongs to its current holder. |
| Pending edit | Transaction start through commit or cancellation | Coalesce typing without retaining obsolete prefixes. Transfer only finalized changes and selection snapshots. |
| Undo tree | Until rollover or document close | Rollover preserves the newest complete transaction, including when that transaction exceeds the usual budget. |
| Jobs and messages | Active process or retained record | Each shell job owns its process and two independent stream decoders. Filters keep their input revision and raw stdout separate from the 60 KiB display tail. Retain up to 1,024 records and keep running jobs until they exit or are cancelled. |
| Disk comparison | Until dismissal or confirmation | Temporary line offsets and the edit trace expire after computing the diff. The dialog keeps a bounded preview, file identity, digest and buffer revision. The locked writer checks the reviewed baseline again. |
| Command palette and shortcuts | Open picker or keyboard guide | Copy command declarations from live plugin workers before ranking. The picker releases these copies on close. Keyboard help keeps a separate query so dismissing it restores the original draft. |
| Completion | One Insert-mode request through dismissal or acceptance | The [menu](../services/completion.k1) owns word candidates and one copy of the server reply. Filtering reuses indices, including after an empty result. The [request anchor](../services/lsp.k1) checks the stable window, document generation, revision, cursor and mode. |
| [Completion preview](../services/completion-preview.k1) | One highlighted Helix candidate | Each pane gets a bounded slice of the proposed text with its own syntax tree. Switching candidates releases every tree before reclaiming the arena. The [accept action](../modal/helix-completion.k1) checks additional server edits against every cursor before opening the edit. |
| [Signature help](../services/signature-editor.k1) | One call under the caret | A separate request ID lets completion and signature help finish in either order. The [overloads](../services/signature-help.k1) own their parameter labels and documentation through the next request. A matching reply replaces them together. |
| [Helix repeat](../modal/helix-replay.k1) | Last Insert command | Accepted completion text outlives the menu. Store the primary replacement and its lengths in Unicode scalars. Repeating it requires no server and omits additional edits such as imports. |
| Release notes | One open panel | [The feed](../services/release-notes.k1) keeps the installed release and any skipped versions. Closing the panel stops its download. [The layout](../screen/release-notes.k1) borrows that content and owns the rows and link positions until resize, refresh or a tab change. |
| Prompt history | Accepted commands and searches last through the session | Each list retains up to 100 entries. Completion candidates and the recalled draft live in a separate region released on the next edit. |
| [Helix selections](../modal/helix-views.k1) | One window and document pair | The buffer indexes directed ranges by stable window ID. A split copies the ranges. Switching documents preserves them. Closing either owner releases them, including selections in hidden documents. |
| [Clipboard transfer](../services/clipboard-registers.k1) | One input through confirmation, timeout or disconnect | The request owns the fragments and captures the document, window, revision and input version. Only a successful write replaces the saved fragments. A session exchanges clipboard requests before the matching render. |
| [Keymap hints](../services/key-hints.k1) | One pending key sequence | The editor stores the prefix and timer. Both the popup and the next key look up bindings in the current configuration. Labels live for one frame. |
| Modal commands | One prompt, recording, search, substitution or snippet | Replace register contents independently. Bound jump, selection and command histories. |
| Language server | Start through shutdown or restart | Each document attachment owns its mirror, current diagnostics and the line index for the same server publication. The list and index reset together. Detach all clients before releasing a server. |
| [LSP progress](../services/lsp-progress.k1) | One poll of up to 64 messages | Group reports by server and token. Copy pending reports out of message scratch, flush before a matching end event and release the batch together. Each [listener](../services/plugin-editor.k1) owns its queued copy. |
| [Plugin cursor snapshots](../services/plugin-snapshot.k1) | One queued movement through its last synchronous read | Store only positions, geometry and stable IDs. Resolve a copy of the window at the original revision. A cursor counts graphemes, a buffer summary gives bytes, and an LSP position uses UTF-16 units. |
| [Plugin overlays](../screen/plugin-views.k1) | One registration through replacement or removal | The worker owns the rows and spinner. Replacing the same ID clears both in place and preserves drawing order. [Plugin text](../screen/plugin-text.k1) resolves colors and faces for both overlays and bars. |
| [Window bars](../screen/window-bar.k1) | One registration and its per-window segments | The worker owns the metadata and content. Drawing and clicks share clipped display-cell ranges. Closing a split drops just its segments. |
| [Plugin symbols and references](../services/plugin-language.k1) | One callback until reply, timeout or worker exit | Keep the request ID, query or UTF-16 origin with the initiating worker. Check file and server identity, plus the original revision for document and reference replies. The [picker](../services/picker-symbols.k1) retains guides and search paths across filtering. |
| [Lua child processes](../services/plugin-process.k1) | One permission-checked launch through exit | The worker owns the process ID, queues and partial lines. It drains both pipes before reporting exit. Delivery copies queued events to the worker, and exit retires dynamic Lua listeners. |
| [Directory watches](../services/plugin-watch.k1) | One ID per worker | A watch owns the path and its latest snapshot. Replacing the ID, removing it or retiring the worker releases both. |
| [Paused playback](../modal/deferred-macro.k1) | One outstanding plugin command | The editor owns the remaining keys, mapped actions and original undo group. The worker carries a command ID through startup and dispatch. After polling, the editor checks the matching reply, window, buffer, path and revision. A new key or paste releases the pending actions. |
| [Agent prompt](../services/composer.k1) | One dialog or follow-up draft | A fileless document owns its editing state and undo. Its ID guards menu actions and deferred pastes. Closing or submitting the draft releases its editor. |
| [Conversation transcript](../screen/transcript.k1) | The current version of one text panel | Input and painting share a projection of the Lua model. A row can carry an action ID only when its owner published an action. Clicks retain that ID in the panel and discard it when it disappears. The inspector owns input while visible. Closing it restores the underlying pane and draft. |
| [Agent startup](../services/agent-policy.k1) | From the configuration reply through `thread/start` | K1 passes only the reported server names and the user’s grants into the handshake arena. The editor checks required features and encodes the request before releasing the arena. The provider owns its endpoints and credentials. |
| [Agent turn](../services/conversation.k1) | From a direct submission until completion, discard or shutdown | One plugin invocation owns the [prompt snapshot](../services/agent-context.k1) until the built-in Agent submits the same text. The editor then owns the provider, active turn and queued follow-ups. Dispatch rechecks the original buffer, revision, path and ignore rules. Only matching thread and turn IDs can update the transcript. |
| [Agent editor tools](../services/agent-tools.k1) | One call on a live turn | The dispatcher checks thread, turn, root and permissions. On Unix the [workspace directory](../files/workspace-directory.k1) must still have its original device and inode. Creation opens each component through its parent descriptor and refuses symlinks. [Workspace scans](../services/agent-scan.k1) own a child and a copy of the reply address. Cancellation closes both. [Navigation](../services/agent-navigation.k1) uses UTF-16 on the wire and grapheme boundaries in the editor. Opening a hidden document leaves the active window and its alternate file unchanged. |
| [Tool activity](../services/agent-tool-activity.k1) | One notification from the current thread and turn | The editor translates progress into a short title, an inspector label and a bounded status. Successful reads omit file contents. The built-in Agent receives serialized rows. A notification has no authority to execute a tool, save a file or create an undo entry. |
| [Native approvals](../services/agent-native.k1) | One provider turn | The editor retains up to 32 [questions](../services/agent-review.k1), 32 patches and 32 command rows. Each owns its text and request identity. Resolving a request, replacing a patch or cancelling the turn retires its dialog. The editor checks the active turn, workspace identity, trust and expiry again before accepting. Execution stays with the provider. |
| [Follow preview](../services/agent-follow.k1) | The most recently submitted turn | The write’s existing line comparison supplies up to 256 ranges. Each of at most two targets retains its name, ID, generation and revision. The [renderer](../screen/follow.k1) borrows the live buffer for a temporary window and status line. A click hands the target to regular navigation. A new submission releases the preview. |
| [Workspace diffs](../services/workspace-diff.k1) | A plugin view and its current patch | Keep the original patch indices for selections and callbacks. Map visible rows separately. Highlight removed and added code in separate parses. The view keeps its parser, compiled query and capture ranges. Each side releases its tree after use. |
| [Workspace actions](../modal/workspace-actions.k1) | A published workspace and its shortcut browser | The footer and keyboard menu share action names and availability. The menu copies borrowed labels and remembers the workspace identity and version. An update invalidates a pending choice before it can affect a different row. |
| [Edit previews](../services/edit-preview.k1) | Up to 256 recent Agent transactions in the editor | Capture the surrounding lines before a write moves the document gap. Rename uses the worker’s change ranges and the plan’s original file contents. Each preview owns at most 400 lines of 1,000 Unicode scalars plus clipping markers. A history request can reconstruct older edits from the undo tree. Only the bundled Agent receives a prompt excerpt, limited to the active conversation. |
| [Agent writes](../services/agent-writes.k1) | From a live request through confirmation, cancellation or save | A [pending question](../services/agent-decisions.k1) owns the complete request in one arena. Approval rechecks the turn, root, buffer ID, save generation, revision and file policy. A [line comparison](../services/agent-changes.k1) supplies the document transaction and change counts. [Publication](../files/workspace-write.k1) checks disk identity and original content while the ordinary save path owns notifications and recovery. |
| [Agent rename](../services/agent-rename.k1) | Up to four plans per live turn, for at most 120 seconds each | The request captures eligible open documents. A [preview worker](../services/agent-rename-preview.k1) resolves the server’s UTF-16 ranges and prepares each batch on private copies. Application rechecks every target before editing any buffer. Undo is per file. It never saves a rename to disk. |
| [Code actions](../modal/code-actions.k1) | One request through cancellation or selection | The picker retains the request’s server identity, document revisions and edit data. [Workspace validation](../services/workspace-edits.k1) checks every target before changing a buffer. The editor sends a requested follow-up command only after a successful edit. |
| [Language reports](../services/lsp-reports.k1) | Latest reports per document | The editor retains at most 4,096 documents and 16 MiB of serialized report data. Push and pull have separate lifetimes. Byte anchors move with edits. A [diagnostic page](../services/agent-diagnostics.k1) translates them back to UTF-16 and filters paths again. [Requests](../services/agent-language.k1) are bound to the server instance, document and turn, separately from interactive completion. |
| [Agent background jobs](../services/agent-jobs.k1) | One live request | Each child owns its input queue. The editor retains the turn, tool name, request ID and path for error reporting. [Plugin checks](../services/agent-drafts.k1) copy eligible open sources over a bounded workspace snapshot. The child resolves modules from that table, never from an active Lua worker. |
| [Granted Lua commands](../services/agent-commands.k1) | One active plugin generation | The successful worker sends an immutable source snapshot for opt-in commands. User grants are checked against that generation. A fresh VM sees filtered editor metadata and pure helpers. The editor verifies the worker instance and grant again before accepting a result. |
| [Inline comments](../services/annotations.k1) | From creation to dismissal, buffer deletion or shutdown | Each note owns its message and provenance. Windows select notes by serial number. Both endpoints follow the source lines through edits. Replay checks the fingerprint after all deltas have moved the anchors. Keyboard, Agent and [rendering](../screen/inline-activity.k1) share the same overlap groups. |
| [Session browser](../services/panel-filter.k1) | From opening the temporary filter to leaving it | Keep the draft and transcript in their original owners. A search or preview owns only its query data. [History transfer](../services/agent-restore.k1) keeps both thread IDs until the provider accepts the new history. An error restores the previous conversation. |
| [Model query](../services/agent-models.k1) | One catalog, default lookup or settings request | The conversation owns the connection. Each query keeps its own pages, cursor set and callback ID. A reloaded worker gets a new identity. The previous instance’s replies are discarded. |
| [Plugin dialogs](../services/plugin-dialog.k1) | One Lua instance and its active dialog | Input and symbol rename use the same [single-line field](../modal/text-field.k1). The worker copies its text and confirmation rows into owned storage. A callback has a numeric plugin handle. A replacement worker cannot claim an earlier selection, and a late paste must still match the field revision and caret. |
| [Tree panels](../services/tree-panel.k1) | One accepted plugin update | Index the retained directory or custom tree by parent and row. [Build segments](../services/tree-rows.k1) for visible rows and outgoing events. A click remembers the row ID across updates. Discard the prior arena only after the replacement passes validation. The [search field](../services/panel-search.k1) has its own prompt and undo history. A kept filter stays visible after focus returns to the rows. |
| [Directory reads](../services/plugin-directory.k1) | One request within one Lua worker | Bind the workspace and requested path when the request arrives. Start at most four scans per worker at a time. [Directory listings](../files/listing.k1) and nonrecursive watches return the same path spelling, file kinds and order. A reload stops running scans and releases queued paths. |
| [Plugin file operations](../services/plugin-files.k1) | One workspace and one request | Resolve parent aliases while preserving the [final directory entry](../files/operation-path.k1). Validate whole selections before removal. Publish a [completed copy](../files/operation-copy.k1) or a move with an exclusive rename. Rebind buffers only after the disk operation succeeds, preserving unsaved text and undo. |
| [Workspace path search](../services/plugin-paths.k1) | One [index](../files/path-index.k1) per editor | A lazy worker walks at most 100,000 eligible paths for one root. It [ranks](../services/path-search.k1) the matches and sends only the best 48 and their ancestors. Saves, watch removal and explicit invalidations share the request queue. Only the initiating Lua instance can receive a reply. |
| [Git status](../services/plugin-git.k1) | One request within one Lua worker | Resolve the path in the requested workspace. The [helper](../services/git-status-worker.k1) checks the checkout and indexes the result. Cancellation and reload stop both the helper and Git. The editor can reuse up to 16 successful listings for 250 ms after checking the worktree and index again. Larger checkouts skip caching. |
| Plugin | One worker generation | A failed reload leaves the old worker running. Release consumed inbox entries and replaced views while the worker is live. When an edit overtakes a suspended handler, K1 cancels its dispatch. Lua keeps its listeners and deferred replies. The editor keeps the remaining events in order. A queued clear applies only to the search generation that sent it. |
| Child process | Spawn through cancellation or exit | Reuse pipe capacity as bytes drain. Close descriptors and reap children before releasing their storage. |
| Renderer | A terminal, desktop or attached client's display | Each retained row must survive scratch reset. Replace changed rows without accumulating old frames. |
| Session | One core, client connection or imported snapshot | Disconnecting the client releases client queues. The core, documents and background jobs survive. |
| Husk | REPL until reset, language server until exit | Rebuild one document index per revision. A failed submission preserves the last accepted REPL state. |

[The arena review](arena-review.md) reports measured capacity during repeated use and release after teardown. [The lifecycle tests](../tests/lifetimes.k1) force small regions, list relocation, mid-edit snapshots, replacement and cancellation.

### Rules at ownership boundaries

- Prefer an explicit destination allocator for helpers that copy data. A shallow copy of a list still borrows its elements' strings. Build the replacement before releasing the previous data when they can overlap.
- Use stable IDs and revision checks across deferred work. Reacquire list elements after mutation. A reset, rewind or release ends all affected borrows. [K1 arena handles](https://github.com/kolemannix/k1/blob/v2026.12.02/modules/core/arena.k1#L190-L216) address the first region only. Use generation-checked slots for independently recycled identities.
- Release native trees, regexes, files, sockets and processes explicitly. Releasing an arena only reclaims memory.
- Document any independent heap allocation at its owner. Bound growth both while an owner is live and after it closes. [K1's used-bytes](https://github.com/kolemannix/k1/blob/v2026.12.02/modules/core/arena.k1#L26-L28) covers the current region. Check chained regions separately.
