-- The SDK suspends handlers at host calls. Keep callbacks in this VM and
-- serialize only the arguments the K1 owner is allowed to inspect.
local array, encode, null = loader.array, loader.encode, loader.null
local tasks, deferred, latest, dialogs, listeners = {}, {}, {}, {}, {}
local instance, current, serial, handle, done, value, fixture, exported
local calls = array()

local names = {}
for _, call in ipairs(json.decode(host_schema).calls) do
    names[call.lua], names["red." .. call.lua], names["ctx." .. call.lua] =
        call.name, call.name, call.name
end

local function enqueue(fn, ...)
    if fn then
        if not fixture and loader.package().trace_errors then fn = loader.protected_handler(fn) end
        tasks[#tasks + 1] = { thread = coroutine.create(fn), args = table.pack(...) }
    end
end

local function resume(task, ...)
    task.args = table.pack(...)
    table.insert(tasks, 1, task)
end

local function live(task)
    return not task.key or latest[task.key] == task
end

local function retire(task)
    if task.key and live(task) then latest[task.key] = nil end
end

-- Release the old continuation as soon as its key is superseded.
-- Scripted replies address requests by position, even after cancellation.
local function supersede(task, key)
    local old = latest[key]
    retire(task)
    latest[key], task.key = task, key
    if not old or old == task then return end
    local list = deferred[old.name] or {}
    for i, waiting in ipairs(list) do
        if waiting == old then
            if fixture then
                list[i] = { id = old.id, retired = true }
            else
                table.remove(list, i)
                return old
            end
            break
        end
    end
end

local function finish(task, reply, err)
    if not live(task) then return end
    if task.callback then
        enqueue(task.callback, reply, task.id)
        task.callback = nil
    elseif err ~= nil then
        resume(task, reply, err)
    else
        -- A trailing nil is a second argument to calls like table.insert.
        resume(task, reply)
    end
end

local function defer(name, task)
    local list = deferred[name] or {}
    deferred[name] = list
    list[#list + 1] = task
end

local function event(name, payload)
    for _, item in ipairs(instance.decl.events) do
        if item.name == name then enqueue(item.run, instance.red, payload or {}) end
    end
    for _, fn in ipairs(listeners[name] or {}) do enqueue(fn, instance.red, payload or {}) end
    -- Process IDs are single-use. The queued tasks keep their callbacks
    -- through exit, then the closures and any captured output can go away.
    if name:sub(1, 8) == "process:" and type(payload) == "table" and payload.type == "exit" then
        listeners[name] = nil
    end
end

-- K1 validates named and raw arguments against the declarations before
-- dispatch, including calls from a fixture or an isolated Agent worker.
local function launch(command, args)
    local spec = instance.commands[command]
    if not spec then error("unknown command " .. command, 0) end
    done, value = false, null
    if args == nil then enqueue(spec.run, instance.red)
    else enqueue(spec.run, instance.red, args) end
    tasks[#tasks].command = spec
end

local function lifecycle(name, ...)
    local hook = instance.hooks[name]
    if hook then
        enqueue(hook, instance.red, ...)
        tasks[#tasks].lifecycle = name
    end
end

local function input(frame)
    if frame.command then
        launch(frame.command, frame.args)
    elseif frame.activate then
        -- Registered config readers consume request IDs but are dispatched by
        -- the registry, outside the handler's host-call trace.
        for _, spec in ipairs(instance.decl.config) do
            enqueue(function()
                local function configured(data, id) spec.run(instance.red, data, id) end
                if spec.name == "" then instance.red.config.read(configured)
                else instance.red.config.read(spec.name, configured) end
            end)
            tasks[#tasks].config = true
        end
        lifecycle("activate")
        if frame.import_state then lifecycle("state_import", frame.state) end
        if not frame.reload then
            local first = #tasks + 1
            event("editor:ready", {})
            if frame.pane then event("agent:pane_state", frame.pane) end
            for i = first, #tasks do tasks[i].ready = true end
        end
    elseif frame.export_state then
        lifecycle("state_export")
    elseif frame.event then
        event(frame.event, frame.payload)
    elseif frame.reply then
        local name = names[frame.reply] or frame.reply
        local list = deferred[name] or {}
        local index = frame.index or 1
        if frame.request_id then
            index = nil
            for i, task in ipairs(list) do
                if task.id == frame.request_id then index = i; break end
            end
            -- A cancelled request can already have an in-flight response.
            if not index then return end
        end
        assert(index >= 1 and index <= #list, "No pending request: " .. name)
        local task = table.remove(list, index)
        if frame.cancelled then retire(task)
        elseif not task.retired then finish(task, frame.value, frame.error) end
    elseif frame.dialog then
        local previous = dialogs[frame.id]
        if not previous then return end
        if frame.dialog == "selected" or frame.dialog == "submitted" or frame.dialog == "cancelled" then
            dialogs[frame.id] = nil
        end
        if previous.waiting then
            if frame.dialog == "selected" or frame.dialog == "submitted" or frame.dialog == "cancelled" then
                finish(previous.waiting, frame.value)
            end
        else
            enqueue(previous[frame.dialog], frame.value)
        end
    elseif frame.before_exit then
        lifecycle("before_exit", frame.before_exit)
    elseif frame.deactivate then
        lifecycle("deactivate")
    end
end

local function answer(reply, issued, through)
    local task = assert(current, "Unexpected host response")
    current = nil
    if reply.abandon or reply.reject then
        -- Only these tasks belong to the active dispatch. Other events are
        -- still in the editor's queue, and deferred replies have their own IDs.
        retire(task)
        tasks = {}
        if reply.reject then
            calls, exported = array(), nil
            error(reply.reject, 0)
        end
        return
    end
    if reply.forget then listeners[reply.forget] = nil end
    if reply.cancel then
        local list = deferred[reply.target] or {}
        for i, pending in ipairs(list) do
            if pending.id == reply.cancel then
                retire(pending)
                table.remove(list, i)
                break
            end
        end
    end
    if task.dialog then
        local key = tostring(reply.id or reply.value)
        dialogs[key] = task.dialog
        if task.dialog.waiting then return end
    end
    if issued and not reply.wait then
        -- Live replies run in request order. Even an immediate reply
        -- may have older callbacks ahead of the suspended caller.
        if through then tasks[#tasks + 1] = { commit = through } end
        if not task.callback then
            task.args = reply.error ~= nil and table.pack(reply.value, reply.error) or table.pack(reply.value)
            tasks[#tasks + 1] = task
            return
        end
    end
    if task.callback then
        -- Only a suspended task belongs to tasks.latest. A callback
        -- passed to the SDK has its own lifetime and receives its reply.
        local continuation = { callback = task.callback, id = task.id }
        task.callback = nil
        if reply.wait then defer(task.name, continuation) else finish(continuation, reply.value, reply.error) end
        resume(task, task.id)
    elseif reply.wait then
        defer(task.name, task)
    else
        finish(task, reply.value, reply.error)
    end
end

local function advance()
    while #tasks > 0 do
        local task = table.remove(tasks, 1)
        if task.commit then return encode(task) end
        if live(task) then
            local results = table.pack(coroutine.resume(task.thread, table.unpack(task.args,1,task.args.n)))
            if not results[1] then
                calls, exported = array(), nil
                error(results[2], 0)
            end
            if coroutine.status(task.thread) == "dead" then
                retire(task)
                if results[3] ~= nil and results[2] == nil then
                    local err = results[3]
                    error(type(err) == "table" and err.message or tostring(err), 0)
                end
                if task.lifecycle == "state_export" then exported = results[2] end
                if task.command then
                    done = true
                    value = results[2]
                    local ty = task.command.result
                    if ty then
                        local target = ty:gsub("%?$", "")
                        assert((value == nil and ty:sub(-1) == "?") or type(value) == target
                            or (target == "integer" and math.type(value) == "integer")
                            or (type(value) == "table" and (target == "object" or target == "array")),
                            task.command.name .. " must return " .. ty)
                    end
                    if value == nil then value = null end
                end
            else
                assert(#calls < 4096, "Too many plugin host calls")
                local kind, name = results[2], results[3]
                local waiting = kind == "request" or kind == "pick" or kind == "input" or kind == "confirm"
                assert(not task.lifecycle or not waiting, name .. " cannot suspend in a lifecycle hook; pass a callback or start it in a command")
                if not task.config then calls[#calls + 1] = name end
                if kind == "listen" then
                    local list = listeners[name] or {}
                    listeners[name] = list
                    list[#list + 1] = results[4]
                    resume(task, nil)
                elseif kind == "latest" then
                    local old = supersede(task, name)
                    if old then
                        current = task
                        return encode({kind="supersede", method=old.name, id=old.id})
                    end
                    resume(task, nil)
                else
                    local request = kind == "request" or kind == "start"
                    if not request then handle = handle + 1
                    elseif fixture then serial = serial + 1 end
                    task.name, task.id, task.dialog = name, request and serial or handle, nil
                    task.request = request
                    local args = array()
                    for i = 4, results.n do
                        local v = results[i]
                        if type(v) == "function" then
                            assert(kind=="start", "unexpected callback")
                            task.callback = v
                        elseif kind == "execute" and (((name == "OpenPicker" or name == "OpenComposer") and i == 7)
                            or ((name == "OpenInput" or name == "OpenConfirm") and i == 6)) then
                            assert(type(v) == "table", "expected a handler table")
                            local picker = name == "OpenPicker" or name == "OpenConfirm"
                            local callbacks = picker and {"selected", "changed", "query", "action", "cancelled"}
                                or {"submitted", "cancelled"}
                            local present = false
                            for _, field in ipairs(callbacks) do
                                if v[field] ~= nil then
                                    assert(type(v[field]) == "function", "expected a dialog callback")
                                    present = true
                                end
                            end
                            if not present then
                                error(picker and "expected a picker callback" or "expected a composer callback", 0)
                            end
                            -- Keep functions in their original VM. The editor only needs
                            -- to know which intermediate picker events to enqueue.
                            if name == "OpenPicker" then
                                args[#args + 1] = { query = v.query ~= nil, changed = v.changed ~= nil }
                            end
                            task.dialog = v
                        else
                            args[#args + 1] = v == nil and null or v
                        end
                    end
                    if kind == "pick" or kind == "input" or kind == "confirm" then
                        task.dialog = { waiting = task }
                    end
                    current = task
                    local frame = { method = name, args = args, kind = kind, id = task.id }
                    if task.lifecycle and not fixture then frame.lifecycle = true end
                    if task.config or task.lifecycle == "activate" then frame.phase = "activate"
                    elseif task.ready then frame.phase = "ready" end
                    return json_frame(frame) or encode(frame)
                end
            end
        end
    end
    local pending = {}
    for name, list in pairs(deferred) do
        for _, task in ipairs(list) do pending[tostring(task.id)] = name end
    end
    local report = encode({calls=calls, finished=done, result=value, pending=pending, state=exported})
    calls, exported = array(), nil
    return report
end

function reset_runtime(mode)
    local pkg = loader.package()
    fixture = mode ~= "reuse"
    instance = mode == "reuse" and loader.active() or loader.instance(pkg, pkg.entry)
    -- A fixture can deliver replies from before a reload. Retain only
    -- their positions and IDs, never the retired VM's callbacks.
    if mode == "reload" then
        for _, list in pairs(deferred) do
            for i, pending in ipairs(list) do
                list[i] = { id = pending.id, retired = true }
            end
        end
    else
        deferred, serial = {}, 0
    end
    tasks, latest, dialogs, listeners = {}, {}, {}, {}
    calls, handle, current, done, value, exported = array(), 0, nil, false, null, nil
    return "ok"
end

function step_runtime(message)
    local frame = loader.decode(message)
    local issued, through = frame.issued, frame.through
    if current and issued then
        -- Use the host ID for both the return value and any continuation.
        current.id, frame = issued, frame.response
    end
    -- A JSON null is a value in request replies and event payloads.
    -- Absent command arguments and cancelled dialogs use Lua nil.
    local response = frame.reply or (current and current.request)
    for key, item in pairs(frame) do
        if item == null and key ~= "payload" and not (response and key == "value") then
            frame[key] = nil
        end
    end
    if current then
        answer(frame, issued, through)
    elseif frame.picker_updates or frame.buffer_changes then
        for _,update in ipairs(frame.picker_updates or frame.buffer_changes) do input(update) end
    else
        input(frame)
    end
    return advance()
end
