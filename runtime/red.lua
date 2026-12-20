---@meta red

---@class RedError
---@field code string
---@field message string
---@field result? table

---@class RedBuffer
---@field id integer Stable live buffer identity.
---@field name string
---@field path? string
---@field display_path? string
---@field dirty boolean
---@field alternate boolean
---@field active boolean
---@field line integer
---@field column integer

---@class RedPreview
---@field key string Stable ID for reusing a preview.
---@field name? string A label for the preview buffer.
---@field text string
---@field line? integer Zero-based line to reveal.
---@field syntax? string A filename for choosing the highlighter.
---@field side? string

---@class RedPreviewResult
---@field buffer_index integer
---@field reused boolean
---@field side? string

---@class RedEditorInfo
---@field buffers RedBuffer[]
---@field theme table
---@field [string] any

---@class RedPosition
---@field line integer Zero-based line.
---@field character integer Zero-based Unicode scalar in document edits; UTF-16 for LSP.

---@class RedRange
---@field start RedPosition
---@field end RedPosition Exclusive.

---@class RedEdit
---@field range RedRange
---@field text string
---@field expected_text? string

---@class RedApply
---@field path? string
---@field label? string
---@field expected_revision integer
---@field edits RedEdit[]

---@class RedUndo
---@field path? string
---@field transaction_id string

---@class RedDocument
---@field path? string
---@field text string
---@field revision integer
---@field buffer_index integer

---@class RedSnapshotResult
---@field document RedDocument
---@field ok boolean

---@class RedTransaction
---@field transaction_id string
---@field revision integer
---@field ok boolean

---@class RedPickOptions
---@field title? string
---@field label? string Display field on a record. Defaults to label.

---@class RedPickerItem
---@field id string
---@field label string
---@field kind? string
---@field annotation? string
---@field detail? string
---@field data? any
---@field preview? table

---@class RedPickerHandlers
---@field selected? fun(item: RedPickerItem)
---@field cancelled? fun()
---@field changed? fun(item: RedPickerItem)
---@field action? fun(event: table)
---@field query? fun(query: string)

---@class RedComposerHandlers
---@field submitted? fun(text: string)
---@field cancelled? fun()

---@class RedProcessOptions
---@field command string
---@field args? string[]
---@field cwd? string
---@field stdin? string

---@class RedCommand
---@field name string
---@field title? string
---@field category? string
---@field description? string
---@field aliases? string[]
---@field visible? boolean
---@field scope? "global"|"editor"
---@field args? table<string,string>
---@field result? string
---@field agent? boolean
---@field arguments? boolean
---@field completions? string[][]
---@field run fun(ctx: Red, args: table): any?, RedError?

---@class RedFixture
---@field buffers? {name:string,text:string?}[]
---@field command? string
---@field args? table
---@field steps? table[]
---@field defer? string[]
---@field processes? string[]

---@class RedFixtureResult
---@field active? string
---@field buffer_id integer
---@field text string
---@field revision integer
---@field screen string[]
---@field calls string[]
---@field result any
---@field dialog boolean
---@field finished boolean
---@field timers integer

---@class RedTest
---@field run fun(self:RedTest, fixture:RedFixture): RedFixtureResult

---@alias RedHandler fun(ctx: Red, event: table)

---@class RedLivePicker: RedPickerHandlers
---@field title string
---@field items RedPickerItem[]
---@field options? table

---@class RedPickerHandle
---@field close fun(self: RedPickerHandle)
---@field items fun(self: RedPickerHandle, items: RedPickerItem[])
---@field status fun(self: RedPickerHandle, text: string)
---@field busy fun(self: RedPickerHandle, busy: boolean)
---@field select fun(self: RedPickerHandle, key: string)

---@class RedPanelHandle
---@field close fun(self: RedPanelHandle)
---@field focus fun(self: RedPanelHandle)
---@field update fun(self: RedPanelHandle, blocks: table[])
---@field append fun(self: RedPanelHandle, block: string, text: string)

---@class RedProcessHandle
---@field id string
---@field stop fun(self: RedProcessHandle)

---@class RedWatchHandle
---@field id integer
---@field close fun(self: RedWatchHandle)

---@alias RedProcessHandler fun(ctx:Red, event:RedEventProcessId)

---@class RedAgentActivityUpdate
---@field activity "thought"|"tool"
---@field phase "updated"|"started"|"finished"
---@field session_update "agent_thought_chunk"|"tool_call"|"tool_call_update" Legacy discriminator.
---@field tool_call_id? string
---@field kind? string
---@field title? string
---@field full_title? string
---@field status? "in_progress"|"completed"|"failed"|"cancelled"
---@field detail? string

---@class RedEventAgentActivity
---@field session_id string
---@field update RedAgentActivityUpdate
---@field [string] any

---@class RedEventAgentBackendReady
---@field [string] any

---@class RedEventAgentCancelFailed
---@field message string
---@field session_id string
---@field turn_id string?
---@field [string] any

---@class RedEventAgentCancelled
---@field session_id string
---@field turn_id string?
---@field [string] any

---@class RedEventAgentCompleted
---@field elapsed_ms integer
---@field session_id string
---@field stop_reason string
---@field turn_id string?
---@field [string] any

---@class RedEventAgentConversationRestorePending
---@field cwd string
---@field items table[]
---@field model_info any
---@field session_id string
---@field thread_id string
---@field [string] any

---@class RedEventAgentConversationResumable
---@field age string
---@field cwd string
---@field items table[]
---@field model_info any
---@field session_id string
---@field thread_id string
---@field [string] any

---@class RedEventAgentCredentialReady
---@field [string] any

---@class RedEventAgentError
---@field message string
---@field session_id string
---@field turn_id string?
---@field [string] any

---@class RedEventAgentMessageCompleted
---@field session_id string
---@field text string
---@field [string] any

---@class RedEventAgentModelChanged
---@field model_info any
---@field session_id string
---@field [string] any

---@class RedEventAgentModelRerouted
---@field model string
---@field session_id string
---@field [string] any

---@class RedEventAgentPaneState
---@field backend 'codex'|'claude'
---@field in_flight table?
---@field interrupted table?
---@field paused boolean
---@field phase string
---@field queued table[]
---@field recap_pending boolean
---@field resume_pending boolean
---@field session_id string?
---@field stop_failed boolean
---@field turn_id string?
---@field [string] any

---@class RedEventAgentPermissionRequested
---@field options table[]
---@field request_id string
---@field session_id string
---@field [string] any

---@class RedEventAgentPromptsReturned
---@field [string] any

---@class RedEventAgentSessionCreated
---@field session_id string
---@field turn_id string?
---@field [string] any

---@class RedEventAgentSessionLost
---@field message string
---@field prompt string
---@field session_id string
---@field [string] any

---@class RedEventAgentSessionRestoreFailed
---@field message string
---@field session_id string
---@field [string] any

---@class RedEventAgentSessionRestored
---@field cwd string
---@field items table[]
---@field model_info any
---@field session_id string
---@field thread_id string
---@field [string] any

---@class RedEventAgentTranscriptRestored
---@field transcript string
---@field [string] any

---@class RedEventAgentTurnStarted
---@field session_id string
---@field turn_id string?
---@field [string] any

---@class RedEventAgentUpdate
---@field session_id string
---@field text string
---@field [string] any

---@class RedEventBufferChanged
---@field [string] any

---@class RedEventCursorMoved
---@field cause string
---@field lsp_character integer
---@field mode string
---@field window_id integer
---@field x integer
---@field y integer
---@field [string] any

---@class RedEventEditorPanesRestore
---@field panels table[]
---@field [string] any

---@class RedEventEditorReady
---@field [string] any

---@class RedEventEditorStateRestored
---@field [string] any

---@class RedEventFileExternalChange
---@field [string] any

---@class RedEventFileOpened
---@field [string] any

---@class RedEventFileReloaded
---@field [string] any

---@class RedEventFileSaved
---@field document_id integer
---@field [string] any

---@class RedEventFilesystemChangedId
---@field [string] any

---@class RedEventLspProgress
---@field kind string?
---@field lsp_client table?
---@field message string?
---@field percentage table?
---@field title string?
---@field token any
---@field value any
---@field [string] any

---@class RedEventModeChanged
---@field to string
---@field [string] any

---@class RedEventPanelEventId
---@field action string
---@field row table?
---@field text string?
---@field [string] any

---@class RedEventProcessId
---@field code integer?
---@field line string?
---@field message string?
---@field plugin_name string
---@field process_id string
---@field type "stdout"|"stderr"|"exit"|"error"
---@field [string] any

---@class RedEventSearchCleared
---@field [string] any

---@class RedEventSearchHighlighted
---@field [string] any

---@class RedEventThemeChanged
---@field [string] any

---@class RedEventTimeoutCallback
---@field timer_id string
---@field [string] any

---@class RedEventViewportChanged
---@field [string] any

---@class RedEventWindowBufferChanged
---@field [string] any

---@class RedEventWindowClosed
---@field [string] any

---@class RedEventWindowFocusChanged
---@field [string] any

---@class RedEventWindowFocused
---@field [string] any

---@class RedEventWindowLayoutChanged
---@field [string] any

---@class RedEventWindowBarActionId
---@field action string
---@field [string] any

---@class RedEventWorkspaceEventId
---@field action string
---@field detail_index integer
---@field detail_layout 'unified'|'paired'
---@field detail_line table?
---@field detail_selection integer[]?
---@field detail_side 'before'|'after'
---@field focus string
---@field row table?
---@field [string] any

---@class RedEventWorkspaceSearchFirstMatch
---@field item table
---@field request_id integer
---@field [string] any

---@class RedAgentApi
local agent = {}

---Archive a session.
---@param session_id string
function agent.archive_session(session_id) end

---Cancel the active turn in a session.
---@param session_id string
function agent.cancel(session_id) end

---Close a session.
---@param session_id string
function agent.close_session(session_id) end

---Get editor context for the agent.
---Suspends the current task while Red handles input.
---@overload fun(done: fun(value: table, id: integer)): integer
---@return table?
---@return RedError? err
function agent.context() end

---Discard queued follow-ups.
function agent.discard_queued() end

---Forget a stored session.
---@param session_id string
function agent.forget_session(session_id) end

---Draft a commit message from a staged diff, branch and recent commits.
---Suspends the current task while Red handles input.
---@overload fun(cwd: string, context: any, done: fun(value: table, id: integer)): integer
---@param cwd string
---@param context any
---@return table?
---@return RedError? err
function agent.generate_commit_message(cwd, context) end

---List models supported by the active provider.
---Suspends the current task while Red handles input.
---@overload fun(done: fun(value: table, id: integer)): integer
---@return table?
---@return RedError? err
function agent.list_models() end

---Search conversations for this scope, optionally including message text.
---Suspends the current task while Red handles input.
---@overload fun(cwd: string, scope: string, query: string, exclude_session_id: string, search_contents: boolean, done: fun(value: table, id: integer)): integer
---@param cwd string
---@param scope string
---@param query string
---@param exclude_session_id string
---@param search_contents? boolean
---@return table?
---@return RedError? err
function agent.list_sessions(cwd, scope, query, exclude_session_id, search_contents) end

---Start a new conversation for the working directory.
---@param cwd string
function agent.new_session(cwd) end

---Return the selected permission option to the agent.
---@param request_id string
---@param option_id? string
function agent.permission_response(request_id, option_id) end

---Prepare the agent backend for input.
function agent.prepare() end

---Send text to a session.
---@param session_id string
---@param text string
function agent.prompt(session_id, text) end

---Send text with editor context attached.
---@param session_id string
---@param text string
---@param context any
function agent.prompt_with_context(session_id, text, context) end

---Read the configured default model.
---Suspends the current task while Red handles input.
---@overload fun(done: fun(value: table, id: integer)): integer
---@return table?
---@return RedError? err
function agent.read_default_model() end

---Preview a conversation before switching sessions.
---Suspends the current task while Red handles input.
---@overload fun(cwd: string, session_id: string, done: fun(value: table, id: integer)): integer
---@param cwd string
---@param session_id string
---@return table?
---@return RedError? err
function agent.read_session_preview(cwd, session_id) end

---Reset the pane and optionally start a conversation.
---@param start boolean
function agent.reset(start) end

---Choose a recovery action for a stopped turn.
---@param choice string
---@param transcript string
function agent.resolve_interruption(choice, transcript) end

---Resume a stored conversation.
---@param cwd string
---@param session_id string
function agent.resume_session(cwd, session_id) end

---Send the next queued prompt.
---@param transcript string
function agent.send_queued(transcript) end

---Change the model selection for a session.
---Suspends the current task while Red handles input.
---@overload fun(session_id: string, selection: any, done: fun(value: table, id: integer)): integer
---@param session_id string
---@param selection any
---@return table?
---@return RedError? err
function agent.set_model(session_id, selection) end

---Stop the current agent turn.
function agent.stop() end

---Submit a pane prompt or queue a follow-up.
---@param text string
---@param transcript string
function agent.submit(text, transcript) end

---Switch the agent pane to the selected session.
---@param cwd string
---@param session_id string
---@param resume boolean
function agent.switch_session(cwd, session_id, resume) end

---@class RedBuffersApi
local buffers = {}

---Close a scratch buffer by ID.
---@param id integer
function buffers.close_scratch(id) end

---List open buffers in recency order, with stable IDs and saved positions.
---Suspends the current task while Red handles input.
---@return RedBuffer[]?
---@return RedError? err
function buffers.list() end

---Switch to an open buffer by its stable ID.
---@param id integer
function buffers.open(id) end

---Open a buffer by name.
---@param name string
function buffers.open_name(name) end

---Open or refresh a read-only preview split with a stable key, content and an optional zero-based line.
---Suspends the current task while Red handles input.
---@overload fun(preview: RedPreview, done: fun(value: RedPreviewResult, id: integer)): integer
---@param preview RedPreview
---@return RedPreviewResult?
---@return RedError? err
function buffers.readonly_split(preview) end

---Open an editable scratch buffer with local commands.
---Suspends the current task while Red handles input.
---@overload fun(name: string, text: string, commands: any, done: fun(value: table, id: integer)): integer
---@param name string
---@param text string
---@param commands? any
---@return table?
---@return RedError? err
function buffers.scratch(name, text, commands) end

---Read live buffer text in an optional range of lines.
---Suspends the current task while Red handles input.
---@overload fun(start_line: integer, end_line: integer, done: fun(value: table, id: integer)): integer
---@param start_line? integer
---@param end_line? integer
---@return table?
---@return RedError? err
function buffers.text(start_line, end_line) end

---@class RedColorApi
local color = {}

---Blend two theme colors.
---@param from string
---@param to string
---@param amount number
---@return string
function color.blend(from, to, amount) end

---Check the brightness of a theme color.
---@param color string
---@return boolean
function color.is_light(color) end

---@class RedConfigApi
local config = {}

---Read the value of a configuration key.
---Suspends the current task while Red handles input.
---@param key string
---@return any?
---@return RedError? err
function config.get(key) end

---Read configuration, optionally selecting a single key.
---Suspends the current task while Red handles input.
---@overload fun(key: string, done: fun(value: table, id: integer)): integer
---@param key? string
---@return table?
---@return RedError? err
function config.read(key) end

---@class RedDiffApi
local diff = {}

---Bound a diff preview to 1,000 lines and count additions and removals across the full patch.
---@param patch string
---@return table
function diff.preview(patch) end

---@class RedDocumentsApi
local documents = {}

---Apply edits with expected revision and optional preimages. Ranges use zero-based Unicode scalars.
---Suspends the current task while Red handles input.
---@overload fun(options: RedApply, done: fun(value: RedTransaction, id: integer)): integer
---@param options RedApply
---@return RedTransaction?
---@return RedError? err
function documents.apply(options) end

---Get attributed edits in this buffer or workspace.
---Suspends the current task while Red handles input.
---@overload fun(scope: string, done: fun(value: table, id: integer)): integer
---@param scope? string
---@return table?
---@return RedError? err
function documents.history(scope) end

---Revert an attributed transaction from edit history.
---@param transaction_id string
function documents.revert(transaction_id) end

---Read the text and revision of an open document.
---Suspends the current task while Red handles input.
---@overload fun(path: string, done: fun(value: RedSnapshotResult, id: integer)): integer
---@param path? string
---@return RedSnapshotResult?
---@return RedError? err
function documents.snapshot(path) end

---Undo a transaction by ID while it is the most recent plugin edit.
---Suspends the current task while Red handles input.
---@overload fun(options: RedUndo, done: fun(value: table, id: integer)): integer
---@param options RedUndo
---@return table?
---@return RedError? err
function documents.undo(options) end

---@class RedEditorApi
local editor = {}

---Convert a character index to a display column.
---Suspends the current task while Red handles input.
---@overload fun(x: integer, y: integer, done: fun(value: table, id: integer)): integer
---@param x integer
---@param y integer
---@return table?
---@return RedError? err
function editor.char_index_to_display_column(x, y) end

---Remove highlights from the active search.
function editor.clear_search_highlight() end

---Read the active cursor position.
---Suspends the current task while Red handles input.
---@overload fun(done: fun(value: table, id: integer)): integer
---@return table?
---@return RedError? err
function editor.cursor() end

---Read the cursor column in terminal cells.
---Suspends the current task while Red handles input.
---@overload fun(done: fun(value: table, id: integer)): integer
---@return table?
---@return RedError? err
function editor.display_column() end

---Convert a display column to a character index.
---Suspends the current task while Red handles input.
---@overload fun(column: integer, y: integer, done: fun(value: table, id: integer)): integer
---@param column integer
---@param y integer
---@return table?
---@return RedError? err
function editor.display_column_to_char_index(column, y) end

---Get the current editor info, including open buffers and theme.
---Suspends the current task while Red handles input.
---@overload fun(done: fun(value: RedEditorInfo, id: integer)): integer
---@return RedEditorInfo?
---@return RedError? err
function editor.info() end

---List effective theme or plugin assets and shadowed sources.
---Suspends the current task while Red handles input.
---@overload fun(kind: string, done: fun(value: table, id: integer)): integer
---@param kind string
---@return table?
---@return RedError? err
function editor.list_runtime_assets(kind) end

---Jump to a source location with an explicit column encoding and optional split target.
---@param location table
---@param target? string
function editor.open_location(location, target) end

---Record a cursor event in the host.
---@param event any
function editor.record_cursor_moved(event) end

---Record a mode transition in the host.
---@param event any
function editor.record_mode_changed(event) end

---Record a search clear event in the host.
---@param event any
function editor.record_search_cleared(event) end

---Record a search highlight event in the host.
---@param event any
function editor.record_search_highlighted(event) end

---Request a redraw.
function editor.refresh() end

---Restore an editor session from a saved snapshot.
---Suspends the current task while Red handles input.
---@overload fun(snapshot: any, done: fun(value: table, id: integer)): integer
---@param snapshot any
---@return table?
---@return RedError? err
function editor.restore(snapshot) end

---Read the current selection.
---Suspends the current task while Red handles input.
---@overload fun(done: fun(value: table, id: integer)): integer
---@return table?
---@return RedError? err
function editor.selection() end

---Move the cursor and optionally record a jump.
---@param x integer
---@param y integer
---@param jump? boolean
function editor.set_cursor_position(x, y, jump) end

---Capture an editor session snapshot.
---Suspends the current task while Red handles input.
---@overload fun(done: fun(value: table, id: integer)): integer
---@return table?
---@return RedError? err
function editor.state() end

---Measure a string in terminal cells.
---Suspends the current task while Red handles input.
---@overload fun(text: string, done: fun(value: table, id: integer)): integer
---@param text string
---@return table?
---@return RedError? err
function editor.text_width(text) end

---Get visible rows, cursor position and indentation. Optional indentation.shift_stops lists cumulative display columns for variable indentation levels.
---Suspends the current task while Red handles input.
---@overload fun(done: fun(value: table, id: integer)): integer
---@return table?
---@return RedError? err
function editor.viewport() end

---List windows and their current buffers and positions.
---Suspends the current task while Red handles input.
---@overload fun(done: fun(value: table, id: integer)): integer
---@return table?
---@return RedError? err
function editor.windows() end

---@class RedJsonApi
---@field null userdata
local json = {}

---Parse JSON, preserving null as red.json.null.
---@param source string
---@return any
function json.decode(source) end

---Encode a data value with explicit null and dense arrays.
---@param value any
---@return string
function json.encode(value) end

---@class RedLspApi
local lsp = {}

---Jump to the definition under the cursor.
function lsp.definition() end

---List language server symbols for a document.
---Suspends the current task while Red handles input.
---@overload fun(buffer_index: integer, done: fun(value: table, id: integer)): integer
---@param buffer_index? integer
---@return table?
---@return RedError? err
function lsp.document_symbols(buffer_index) end

---Show hover information at the cursor.
function lsp.hover() end

---Ask the language server for hints in a range.
---Suspends the current task while Red handles input.
---@overload fun(range: any, done: fun(value: table, id: integer)): integer
---@param range any
---@return table?
---@return RedError? err
function lsp.inlay_hints(range) end

---Show diagnostics on the current line.
function lsp.line_diagnostics() end

---Find references at the cursor, optionally including the declaration.
---Suspends the current task while Red handles input.
---@overload fun(include_declaration: boolean, done: fun(value: table, id: integer)): integer
---@param include_declaration? boolean
---@return table?
---@return RedError? err
function lsp.references(include_declaration) end

---Refresh diagnostics for the current file.
function lsp.refresh_diagnostics() end

---Find symbol ancestors at a UTF-16 position.
---@param symbols table[]
---@param position RedPosition
---@param file string
---@return table[]
function lsp.symbol_chain(symbols, position, file) end

---Find language server symbols in a workspace.
---Suspends the current task while Red handles input.
---@overload fun(query: string, done: fun(value: table, id: integer)): integer
---@param query string
---@return table?
---@return RedError? err
function lsp.workspace_symbols(query) end

---@class RedProcessApi
local process = {}

---Call this package's native companion with a timeout.
---Suspends the current task while Red handles input.
---@overload fun(method: string, params: any, timeout_ms: integer, done: fun(value: table, id: integer)): integer
---@param method string
---@param params any
---@param timeout_ms? integer
---@return table?
---@return RedError? err
function process.companion(method, params, timeout_ms) end

---Stop a running process owned by this plugin.
---@param process_id string
function process.kill(process_id) end

---Start an allowlisted process with an argument vector and return its ID.
---@param options RedProcessOptions
---@return string
function process.spawn(options) end

---Run an allowlisted command and receive stdout, stderr, error and exit events. Stop it with the handle.
---@param options RedProcessOptions
---@param on_event RedProcessHandler
---@return RedProcessHandle
function process.stream(options, on_event) end

---@class Red
---@field agent RedAgentApi
---@field buffers RedBuffersApi
---@field color RedColorApi
---@field config RedConfigApi
---@field diff RedDiffApi
---@field documents RedDocumentsApi
---@field editor RedEditorApi
---@field json RedJsonApi
---@field lsp RedLspApi
---@field process RedProcessApi
---@field snapshot RedSnapshotApi
---@field storage RedStorageApi
---@field tasks RedTasksApi
---@field text RedTextApi
---@field time RedTimeApi
---@field tree RedTreeApi
---@field ui RedUiApi
---@field util RedUtilApi
---@field workspace RedWorkspaceApi
---@field state table
---@field host_version string
local red = {}

---Tag an empty list for JSON. Dense one-based sequences infer their type.
---@param items? table
---@return table
function red.array(items) end

---Declare a named command for the palette, colon commands and key bindings.
---@param spec RedCommand
function red.command(spec) end

---Read this config key on activation. The handler receives (ctx, response).
---@overload fun(handler: RedHandler)
---@param key string
---@param handler RedHandler
function red.configure(key, handler) end

---Register activate, deactivate, before_exit, state_export or state_import.
---@param name string
---@param handler RedHandler
function red.lifecycle(name, handler) end

---Send text to Red's log.
---@param message string
function red.log(message) end

---Subscribe a function(ctx, event) to this event.
---@overload fun(event: "agent:activity", handler: fun(ctx: Red,event: RedEventAgentActivity))
---@overload fun(event: "agent:backend_ready", handler: fun(ctx: Red,event: RedEventAgentBackendReady))
---@overload fun(event: "agent:cancel_failed", handler: fun(ctx: Red,event: RedEventAgentCancelFailed))
---@overload fun(event: "agent:cancelled", handler: fun(ctx: Red,event: RedEventAgentCancelled))
---@overload fun(event: "agent:completed", handler: fun(ctx: Red,event: RedEventAgentCompleted))
---@overload fun(event: "agent:conversation_restore_pending", handler: fun(ctx: Red,event: RedEventAgentConversationRestorePending))
---@overload fun(event: "agent:conversation_resumable", handler: fun(ctx: Red,event: RedEventAgentConversationResumable))
---@overload fun(event: "agent:credential_ready", handler: fun(ctx: Red,event: RedEventAgentCredentialReady))
---@overload fun(event: "agent:error", handler: fun(ctx: Red,event: RedEventAgentError))
---@overload fun(event: "agent:message_completed", handler: fun(ctx: Red,event: RedEventAgentMessageCompleted))
---@overload fun(event: "agent:model_changed", handler: fun(ctx: Red,event: RedEventAgentModelChanged))
---@overload fun(event: "agent:model_rerouted", handler: fun(ctx: Red,event: RedEventAgentModelRerouted))
---@overload fun(event: "agent:pane_state", handler: fun(ctx: Red,event: RedEventAgentPaneState))
---@overload fun(event: "agent:permission_requested", handler: fun(ctx: Red,event: RedEventAgentPermissionRequested))
---@overload fun(event: "agent:prompts_returned", handler: fun(ctx: Red,event: RedEventAgentPromptsReturned))
---@overload fun(event: "agent:session_created", handler: fun(ctx: Red,event: RedEventAgentSessionCreated))
---@overload fun(event: "agent:session_lost", handler: fun(ctx: Red,event: RedEventAgentSessionLost))
---@overload fun(event: "agent:session_restore_failed", handler: fun(ctx: Red,event: RedEventAgentSessionRestoreFailed))
---@overload fun(event: "agent:session_restored", handler: fun(ctx: Red,event: RedEventAgentSessionRestored))
---@overload fun(event: "agent:transcript_restored", handler: fun(ctx: Red,event: RedEventAgentTranscriptRestored))
---@overload fun(event: "agent:turn_started", handler: fun(ctx: Red,event: RedEventAgentTurnStarted))
---@overload fun(event: "agent:update", handler: fun(ctx: Red,event: RedEventAgentUpdate))
---@overload fun(event: "buffer:changed", handler: fun(ctx: Red,event: RedEventBufferChanged))
---@overload fun(event: "cursor:moved", handler: fun(ctx: Red,event: RedEventCursorMoved))
---@overload fun(event: "editor:panes_restore", handler: fun(ctx: Red,event: RedEventEditorPanesRestore))
---@overload fun(event: "editor:ready", handler: fun(ctx: Red,event: RedEventEditorReady))
---@overload fun(event: "editor:resize", handler: fun(ctx: Red,event: integer[]))
---@overload fun(event: "editor:state_restored", handler: fun(ctx: Red,event: RedEventEditorStateRestored))
---@overload fun(event: "file:external_change", handler: fun(ctx: Red,event: RedEventFileExternalChange))
---@overload fun(event: "file:opened", handler: fun(ctx: Red,event: RedEventFileOpened))
---@overload fun(event: "file:reloaded", handler: fun(ctx: Red,event: RedEventFileReloaded))
---@overload fun(event: "file:saved", handler: fun(ctx: Red,event: RedEventFileSaved))
---@overload fun(event: "lsp:progress", handler: fun(ctx: Red,event: RedEventLspProgress))
---@overload fun(event: "mode:changed", handler: fun(ctx: Red,event: RedEventModeChanged))
---@overload fun(event: "search:cleared", handler: fun(ctx: Red,event: RedEventSearchCleared))
---@overload fun(event: "search:highlighted", handler: fun(ctx: Red,event: RedEventSearchHighlighted))
---@overload fun(event: "theme:changed", handler: fun(ctx: Red,event: RedEventThemeChanged))
---@overload fun(event: "timeout:callback", handler: fun(ctx: Red,event: RedEventTimeoutCallback))
---@overload fun(event: "viewport:changed", handler: fun(ctx: Red,event: RedEventViewportChanged))
---@overload fun(event: "window:buffer_changed", handler: fun(ctx: Red,event: RedEventWindowBufferChanged))
---@overload fun(event: "window:closed", handler: fun(ctx: Red,event: RedEventWindowClosed))
---@overload fun(event: "window:focus_changed", handler: fun(ctx: Red,event: RedEventWindowFocusChanged))
---@overload fun(event: "window:focused", handler: fun(ctx: Red,event: RedEventWindowFocused))
---@overload fun(event: "window:layout_changed", handler: fun(ctx: Red,event: RedEventWindowLayoutChanged))
---@overload fun(event: "workspace_search:first_match", handler: fun(ctx: Red,event: RedEventWorkspaceSearchFirstMatch))
---@param event string
---@param handler RedHandler
function red.on(event, handler) end

---Declare a pure test or run a disposable editor with t:run(fixture).
---@param name string
---@param run fun(t: RedTest)
function red.test(name, run) end

---@class RedSnapshotApi
local snapshot = {}

---Read the most recent editor snapshot synchronously.
---@return RedEditorInfo
function snapshot.info() end

---Read visible rows, cursor position and indentation from the editor snapshot. Optional indentation.shift_stops lists cumulative display columns for variable indentation levels.
---@return table
function snapshot.viewport() end

---Read the current window layout synchronously.
---@return table
function snapshot.windows() end

---@class RedStorageApi
local storage = {}

---Read a saved value in this plugin's storage namespace.
---Suspends the current task while Red handles input.
---@param key string
---@return any?
---@return RedError? err
function storage.get(key) end

---Read a saved value in the calling plugin's namespace.
---Suspends the current task while Red handles input.
---@overload fun(key: string, done: fun(value: table, id: integer)): integer
---@param key string
---@return table?
---@return RedError? err
function storage.read(key) end

---Save a value under this plugin's storage key.
---@param key string
---@param value any
function storage.set(key, value) end

---@class RedTasksApi
local tasks = {}

---Discard replies to an older suspended invocation with the same key.
---Suspends the current task while Red handles input.
---@param key string
---@param run fun(ctx: Red)
---@return any?
---@return RedError? err
function tasks.latest(key, run) end

---@class RedTextApi
local text = {}

---Convert a UTF-8 byte offset to a Unicode scalar offset.
---@param text string
---@param offset integer
---@return integer
function text.byte_to_char(text, offset) end

---Check for Unicode whitespace.
---@param text string
---@return boolean
function text.is_whitespace(text) end

---Lowercase Unicode text.
---@param text string
---@return string
function text.lower(text) end

---Trim Unicode whitespace at both ends.
---@param text string
---@return string
function text.trim(text) end

---@class RedTimeApi
local time = {}

---Cancel a pending timer.
---@param timer_id string
function time.cancel_timeout(timer_id) end

---Run once after the last event with this key.
---@param key string
---@param delay_ms integer
---@param run fun(ctx: Red)
function time.debounce(key, delay_ms, run) end

---Read a monotonic timestamp in milliseconds.
---@return integer
function time.now() end

---Schedule a timeout:callback event and return the timer ID.
---@param delay_ms integer
---@return string
function time.set_timeout(delay_ms) end

---@class RedTreeApi
local tree = {}

---Build sorted Git status entries from a path index.
---@param index table
---@return table[]
function tree.status_entries(index) end

---Render a directory tree with the native row model.
---@param id string
---@param cwd string
---@param children table[]
---@param expanded string[]
---@param selected string[]
---@param clipboard table
---@param status_root string
---@param statuses table[]
---@param matches? table
function tree.update_directory(id, cwd, children, expanded, selected, clipboard, status_root, statuses, matches) end

---@class RedUiApi
local ui = {}

---Append streamed text to a block by ID.
---@param id string
---@param block_id string
---@param delta string
function ui.append_text_panel(id, block_id, delta) end

---Remove a namespace's decorations.
---@param namespace string
function ui.clear_decorations(namespace) end

---Clear a namespace's gutter signs.
---@param namespace string
function ui.clear_gutter_signs(namespace) end

---Clear the current composer draft.
---@param id string
function ui.clear_text_panel_composer(id) end

---Dismiss the editor dialog.
function ui.close_dialog() end

---Dispose of a panel.
---@param id string
function ui.close_panel(id) end

---Close the panel search.
---@param id string
function ui.close_panel_search(id) end

---Dismiss a picker by handle.
---@param id integer
function ui.close_picker(id) end

---Remove a bar for one or all windows.
---@param id string
---@param window_id? integer
function ui.close_window_bar(id, window_id) end

---Close a workspace view.
---@param id string
function ui.close_workspace(id) end

---Ask for confirmation with title and message. Cancel returns false.
---Suspends the current task while Red handles input.
---@param options table
---@return boolean?
---@return RedError? err
function ui.confirm(options) end

---Create an overlay.
---@param id string
---@param config table
function ui.create_overlay(id, config) end

---Create a selectable row panel.
---@param id string
---@param config table
function ui.create_panel(id, config) end

---Create a text panel that displays source-backed blocks.
---@param id string
---@param config table
function ui.create_text_panel(id, config) end

---Create a bar for per-window information.
---@param id string
---@param config table
function ui.create_window_bar(id, config) end

---Open a text-panel context with optional tabs.
---@param id string
---@param placeholder string
---@param options? any
function ui.enter_text_panel_context(id, placeholder, options) end

---Leave the text-panel context.
---@param id string
function ui.exit_text_panel_context(id) end

---Open the file picker.
function ui.files() end

---Focus the editor.
function ui.focus_editor() end

---Focus a panel.
---@param id string
function ui.focus_panel(id) end

---Focus a panel's composer.
---@param id string
function ui.focus_text_panel_composer(id) end

---Ask for a line of text with title and initial text. Escape returns nil.
---Suspends the current task while Red handles input.
---@param options table
---@return string?
---@return RedError? err
function ui.input(options) end

---Retain the panel search after selection.
---@param id string
function ui.keep_panel_search(id) end

---Show the plugin list.
function ui.list_plugins() end

---Show a message in the editor.
---@param message string
function ui.message(message) end

---Open an agent composer with a numeric event ID.
---@param title string
---@param id integer
---@param query string
---@param history string[]
function ui.open_agent_composer(title, id, query, history) end

---Open a composer with history and return the handle.
---@param title string
---@param query string
---@param history string[]
---@param handlers RedComposerHandlers
---@return integer
function ui.open_composer(title, query, history, handlers) end

---Open a confirmation with selection and cancel callbacks.
---@param title string
---@param message string
---@param handlers RedPickerHandlers
---@param options? any
---@return integer
function ui.open_confirm(title, message, handlers, options) end

---Open a legacy picker with a numeric event ID.
---@param title string
---@param id integer
---@param items RedPickerItem[]
---@param options table
function ui.open_dynamic_picker(title, id, items, options) end

---Open a single-line input with callbacks.
---@param title string
---@param initial string
---@param handlers RedComposerHandlers
---@return integer
function ui.open_input(title, initial, handlers) end

---Open a panel search prompt.
---@param id string
---@param initial string
---@param prefix string
function ui.open_panel_search(id, initial, prefix) end

---Open a picker with live callbacks and return the handle.
---@param title string
---@param items RedPickerItem[]
---@param options table
---@param handlers RedPickerHandlers
---@return integer
function ui.open_picker(title, items, options, handlers) end

---Open an interactive workspace view.
---@param id string
---@param config table
function ui.open_workspace(id, config) end

---Create a text panel and update its blocks through an owned handle.
---@param id string
---@param config table
---@return RedPanelHandle
function ui.panel(id, config) end

---Select a typed item or cancel with Escape. The label option names a display field. Filtering preserves the original value.
---Suspends the current task while Red handles input.
---@generic T
---@param items T[]
---@param options? RedPickOptions
---@return T?
---@return RedError? err
function ui.pick(items, options) end

---Open a live picker with selected, changed, action and query handlers. The handle updates rows and closes the picker.
---@param spec RedLivePicker
---@return RedPickerHandle
function ui.picker(spec) end

---Preview a theme temporarily.
---@param theme string
function ui.preview_theme(theme) end

---Publish an issue with a stable key and a user-facing remedy.
---@param key string
---@param message string
---@param remedy string
function ui.publish_issue(key, message, remedy) end

---Dispose of an overlay.
---@param id string
function ui.remove_overlay(id) end

---Clear the issue with this key.
---@param key string
function ui.resolve_issue(key) end

---Resolve a semantic theme style.
---Suspends the current task while Red handles input.
---@overload fun(style: any, done: fun(value: table, id: integer)): integer
---@param style any
---@return table?
---@return RedError? err
function ui.resolve_theme_style(style) end

---Restore focus to a previously selected panel.
---@param id string
function ui.restore_panel_focus(id) end

---Select a panel row by ID.
---@param id string
---@param row_id string
function ui.select_panel_row(id, row_id) end

---Replace the decorations in a namespace.
---@param namespace string
---@param decorations table[]
function ui.set_decorations(namespace, decorations) end

---Replace the gutter signs in a namespace.
---@param namespace string
---@param signs table[]
function ui.set_gutter_signs(namespace, signs) end

---Update the panel status text.
---@param id string
---@param status string
function ui.set_panel_status(id, status) end

---Show or hide a panel.
---@param id string
---@param visible boolean
function ui.set_panel_visible(id, visible) end

---Change the shortcuts and header actions of a text panel.
---@param id string
---@param actions table[]
function ui.set_text_panel_actions(id, actions) end

---Replace composer history while keeping its draft.
---@param id string
---@param history string[]
function ui.set_text_panel_composer_history(id, history) end

---Update the composer's enabled state and status.
---@param id string
---@param enabled boolean
---@param status? string
function ui.set_text_panel_composer_state(id, enabled, status) end

---Replace the detail beside a text panel heading.
---@param id string
---@param detail? any
function ui.set_text_panel_header_detail(id, detail) end

---Replace a text-panel preview.
---@param id string
---@param preview? any
function ui.set_text_panel_preview(id, preview) end

---Update a text panel's status indicator.
---@param id string
---@param status? table
function ui.set_text_panel_status(id, status) end

---Apply the selected theme.
---@param theme string
function ui.set_theme(theme) end

---Show the editor dialog.
function ui.show_dialog() end

---Open the native theme picker and return its handle.
---@return integer
function ui.theme_browser() end

---Replace the contents of an overlay.
---@param id string
---@param rows any
function ui.update_overlay(id, rows) end

---Update the busy indicator in an overlay.
---@param id string
---@param busy boolean
function ui.update_overlay_busy(id, busy) end

---Replace the rows in a panel.
---@param id string
---@param rows table[]
function ui.update_panel(id, rows) end

---Set panel search status text.
---@param id string
---@param status string
function ui.update_panel_search(id, status) end

---Replace the scope badges in a picker.
---@param id integer
---@param badges string[]
function ui.update_picker_badges(id, badges) end

---Set the picker loading indicator.
---@param id integer
---@param busy boolean
function ui.update_picker_busy(id, busy) end

---Replace the items in a live picker.
---@param id integer
---@param items RedPickerItem[]
function ui.update_picker_items(id, items) end

---Set the query text of an open picker.
---@param id integer
---@param query string
function ui.update_picker_query(id, query) end

---Select a picker item by its identity.
---@param id integer
---@param selection string
function ui.update_picker_selection(id, selection) end

---Set the picker status text.
---@param id integer
---@param status string
function ui.update_picker_status(id, status) end

---Replace a text panel's blocks.
---@param id string
---@param blocks table[]
function ui.update_text_panel(id, blocks) end

---Set a native tree model for a panel.
---@param id string
---@param tree table
function ui.update_tree_panel(id, tree) end

---Set bar segments for a specific window.
---@param id string
---@param window_id integer
---@param segments table[]
function ui.update_window_bar(id, window_id, segments) end

---Replace the model shown by a workspace view.
---@param id string
---@param model table
function ui.update_workspace(id, model) end

---Open the editor log.
function ui.view_logs() end

---Show a warning in the editor.
---@param message string
function ui.warn(message) end

---@class RedUtilApi
local util = {}

---Return a copy with an item appended.
---@param items table
---@param value any
---@return table
function util.append(items, value) end

---Read a boolean field, defaulting to false.
---@param value any
---@param fallback? boolean
---@return boolean
function util.boolean(value, fallback) end

---Read one Unicode scalar at a zero-based offset.
---@param text string
---@param index integer
---@return string
function util.char_at(text, index) end

---Find an item in a list or literal substring in text.
---@param collection any
---@param item any
---@return boolean
function util.contains(collection, item) end

---Make a shallow copy of a record.
---@param record table
---@return table
function util.copy(record) end

---Check a literal suffix.
---@param text string
---@param suffix string
---@return boolean
function util.ends_with(text, suffix) end

---Compare two acyclic data values structurally.
---@param a any
---@param b any
---@return boolean
function util.equal(a, b) end

---Append items from a second list in place.
---@param items table
---@param other table
---@return table
function util.extend(items, other) end

---Read a nested path while tolerating absent records.
---@param record table
---@param ... string
---@return any
function util.get(record, ...) end

---Read an integer, defaulting to zero.
---@param value any
---@param fallback? integer
---@return integer
function util.integer(value, fallback) end

---Read the discriminator of a tagged host payload.
---@param event table
---@return string?
function util.kind(event) end

---Count list entries, record keys, or Unicode scalars.
---@param value any
---@return integer
function util.length(value) end

---Check whether a field is present and differs from JSON null.
---@param value any
---@return boolean
function util.present(value) end

---Replace all literal occurrences.
---@param text string
---@param from string
---@param to string
---@return string
function util.replace(text, from, to) end

---Make a reversed copy of a list.
---@param items table
---@return table
function util.reversed(items) end

---Split at the last literal separator.
---@param text string
---@param sep string
---@return string[]?
function util.rsplit_once(text, sep) end

---Slice text or a list by zero-based, end-exclusive indices. Text uses Unicode scalars.
---@param value any
---@param start integer
---@param finish? integer
---@return any
function util.slice(value, start, finish) end

---Split at every literal separator, preserving empty fields.
---@param text string
---@param sep string
---@return string[]
function util.split(text, sep) end

---Split at the first literal separator.
---@param text string
---@param sep string
---@return string[]?
function util.split_once(text, sep) end

---Check a literal prefix.
---@param text string
---@param prefix string
---@return boolean
function util.starts_with(text, prefix) end

---Return text after a literal prefix when present.
---@param text string
---@param prefix string
---@return string?
function util.strip_prefix(text, prefix) end

---Return text before a literal suffix when present.
---@param text string
---@param suffix string
---@return string?
function util.strip_suffix(text, suffix) end

---Read a text field, defaulting to an empty string.
---@param value any
---@param fallback? string
---@return string
function util.text(value, fallback) end

---Copy all items except the given value.
---@param items table
---@param value any
---@return table
function util.without(items, value) end

---Split on whitespace.
---@param text string
---@return string[]
function util.words(text) end

---@class RedWorkspaceApi
local workspace = {}

---Cancel a pending Git status request.
---@param request_id integer
function workspace.cancel_git_status(request_id) end

---Cancel a pending content search owned by this plugin.
---@param request_id integer
function workspace.cancel_search(request_id) end

---Request a workspace-confined filesystem operation.
---Suspends the current task while Red handles input.
---@overload fun(operation: any, done: fun(value: table, id: integer)): integer
---@param operation any
---@return table?
---@return RedError? err
function workspace.file_operation(operation) end

---Get repository status for a workspace path.
---Suspends the current task while Red handles input.
---@overload fun(path: string, done: fun(value: table, id: integer)): integer
---@param path string
---@return table?
---@return RedError? err
function workspace.git_status(path) end

---Invalidate the workspace path index.
---@param path string
function workspace.invalidate_paths(path) end

---List entries in a workspace directory.
---Suspends the current task while Red handles input.
---@overload fun(path: string, done: fun(value: table, id: integer)): integer
---@param path string
---@return table?
---@return RedError? err
function workspace.list_directory(path) end

---Search file contents with filters and a first-match preview.
---Suspends the current task while Red handles input.
---@overload fun(options: any, done: fun(value: table, id: integer)): integer
---@param options any
---@return table?
---@return RedError? err
function workspace.search_content(options) end

---Find paths using the shared workspace index.
---Suspends the current task while Red handles input.
---@overload fun(path: string, query: string, directories_only: boolean, done: fun(value: table, id: integer)): integer
---@param path string
---@param query string
---@param directories_only boolean
---@return table?
---@return RedError? err
function workspace.search_paths(path, query, directories_only) end

---Stop watching a directory by ID.
---@param id integer
function workspace.unwatch(id) end

---Watch a directory for changes with a fixed ID and interval.
---@param path string
---@param id integer
---@param recursive boolean
---@param interval_ms integer
function workspace.watch(path, id, recursive, interval_ms) end

---Watch a workspace path. Close the handle to unsubscribe.
---@param options table
---@param on_change RedHandler
---@return RedWatchHandle
function workspace.watch_directory(options, on_change) end

return red
