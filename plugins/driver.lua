-- The SDK suspends handlers at host calls. Keep callbacks in this VM and
-- serialize only the arguments the K1 owner is allowed to inspect.
local array, encode, null = loader.array, loader.encode, loader.null
local tasks, deferred, latest, dialogs, listeners = {}, {}, {}, {}, {}
local instance, current, serial, handle, done, value
local calls = array()

local names = {}
for _, call in ipairs(json.decode(host_schema).calls) do
    names[call.lua], names["red." .. call.lua], names["ctx." .. call.lua] =
        call.name, call.name, call.name
end

local function enqueue(fn, ...)
    if fn then
        tasks[#tasks + 1] = { thread = coroutine.create(fn), args = table.pack(...) }
    end
end

local function resume(task, ...)
    task.args = table.pack(...)
    table.insert(tasks, 1, task)
end

local function live(task)
    return not task.key or latest[task.key] == task.thread
end

local function finish(task, reply, err)
    if not live(task) then return end
    if task.callback then
        enqueue(task.callback, reply, task.id)
        task.callback = nil
    else
        resume(task, reply, err)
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

local function arguments(spec, args)
    if spec.arguments and (not spec.args or not next(spec.args)) then
        local tokens = array()
        assert(args == nil or type(args) == "string", "expected raw command arguments")
        for token in (args or ""):gmatch("%S+") do tokens[#tokens + 1] = token end
        return {name=spec.name, raw_args=args or "", args=tokens}
    end
    local schema = spec.args or {}
    local fields = args or {}
    if type(fields) == "string" then
        fields = {}
        for token in args:gmatch("%S+") do
            local k, v = token:match("^([^=]+)=(.*)$")
            assert(k, "expected NAME=VALUE, got " .. token)
            assert(fields[k] == nil, "duplicate argument " .. k)
            if not (schema[k] or ""):match("^string") then
                local valid, decoded = pcall(json.decode, v)
                if valid then v = decoded end
            end
            fields[k] = v
        end
    end
    for k in pairs(fields) do assert(schema[k], "unknown argument " .. k) end
    for name, ty in pairs(schema) do
        local v = fields[name]
        if v == nil then assert(ty:sub(-1) == "?", "missing argument " .. name)
        else
            local required = ty:gsub("%?$", "")
            assert(type(v) == required or (required == "integer" and math.type(v) == "integer")
                or ((required == "object" or required == "array") and type(v) == "table"),
                "invalid argument " .. name .. ", expected " .. ty)
        end
    end
    return fields
end

local function launch(command, args)
    local spec = assert(instance.commands[command], "Unknown plugin command: " .. command)
    done, value = false, null
    enqueue(spec.run, instance.red, arguments(spec, args))
    tasks[#tasks].command = spec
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
        if instance.hooks.activate then
            enqueue(instance.hooks.activate, instance.red)
            tasks[#tasks].lifecycle = true
        end
        event("editor:ready", {})
        if frame.pane then event("agent:pane_state", frame.pane) end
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
        if not frame.cancelled then finish(task, frame.value, frame.error) end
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
    elseif frame.deactivate then
        enqueue(instance.hooks.deactivate, instance.red)
    end
end

local function answer(reply)
    local task = assert(current, "Unexpected host response")
    current = nil
    if reply.abandon then
        -- Only these tasks belong to the active dispatch. Other events are
        -- still in the editor's queue, and deferred replies have their own IDs.
        if task.key and live(task) then latest[task.key] = nil end
        tasks = {}
        return
    end
    if reply.cancel then
        local list = deferred[reply.target] or {}
        for i, pending in ipairs(list) do
            if pending.id == reply.cancel then table.remove(list, i); break end
        end
    end
    if task.dialog then
        local key = tostring(reply.id or reply.value)
        dialogs[key] = task.dialog
        if task.dialog.waiting then return end
    end
    if task.callback then
        local continuation = { thread = task.thread, callback = task.callback, id = task.id,
                               key = task.key }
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
        if live(task) then
            local results = table.pack(coroutine.resume(task.thread, table.unpack(task.args,1,task.args.n)))
            if not results[1] then error(results[2], 0) end
            if coroutine.status(task.thread) == "dead" then
                if results[3] ~= nil and results[2] == nil then
                    local err = results[3]
                    error(type(err) == "table" and err.message or tostring(err), 0)
                end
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
                assert(not task.lifecycle or not waiting, name .. " cannot suspend in a lifecycle hook")
                if not task.config then calls[#calls + 1] = name end
                if kind == "listen" then
                    local list = listeners[name] or {}
                    listeners[name] = list
                    list[#list + 1] = results[4]
                    resume(task)
                elseif kind == "latest" then
                    latest[name], task.key = task.thread, name
                    resume(task)
                else
                    local request = kind == "request" or kind == "start"
                    if request then serial = serial + 1 else handle = handle + 1 end
                    task.name, task.id, task.dialog = name, request and serial or handle, nil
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
                    return json_frame(frame) or encode(frame)
                end
            end
        end
    end
    local pending = {}
    for name, list in pairs(deferred) do
        for _, task in ipairs(list) do pending[tostring(task.id)] = name end
    end
    local report = encode({ calls = calls, finished = done, result = value, pending = pending })
    calls = array()
    return report
end

function reset_runtime(mode)
    local pkg = loader.package()
    instance = mode == "reuse" and loader.active() or loader.instance(pkg, pkg.entry)
    tasks, deferred, latest, dialogs, listeners = {}, {}, {}, {}, {}
    calls, serial, handle, current, done, value = array(), 0, 0, nil, false, null
    return "ok"
end

function step_runtime(message)
    local frame = loader.decode(message)
    -- Absent command arguments and cancelled dialogs use nil in Lua.
    -- Inside the payload, a JSON null is a real plugin value.
    for key, item in pairs(frame) do
        if item == null and key ~= "payload" then frame[key] = nil end
    end
    if current then
        answer(frame)
    elseif frame.picker_updates then
        for _,update in ipairs(frame.picker_updates) do input(update) end
    else
        input(frame)
    end
    return advance()
end
