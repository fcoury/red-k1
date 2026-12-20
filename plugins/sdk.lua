-- Limited Red Lua host. Return effects only after a successful callback.
-- The interpreter has no io, os, debug, package loader or native modules.
local commands, handlers, current, effects, view, panels = {}, {}, nil, {}, nil, {}
local red = { state = {}, array = function() return {} end }

local function effect(method, params)
    assert(#effects < 64, "Too many host requests")
    effects[#effects + 1] = { method = method, params = params or {} }
end

function red.command(spec)
    assert(type(spec) == "table" and type(spec.run) == "function", "Invalid command")
    local function register(name)
        assert(type(name) == "string" and not commands[name], "Invalid or duplicate command")
        commands[name] = spec
    end
    register(spec.name)
    for _, name in ipairs(spec.aliases or {}) do register(name) end
end

function red.on(name, fn)
    assert(type(name) == "string" and type(fn) == "function", "Invalid event")
    handlers[name] = fn
end

red.lifecycle = red.on
local ctx = {
    log = function() end,
    ui = {}, editor = {}, buffers = {}, tasks = {}, documents = {},
}
function ctx.ui.message(message) effect("red/MessageShow", {message = message}) end
function ctx.ui.theme_browser() effect("theme") end
function ctx.editor.clear_search_highlight() effect("clear-search") end
function ctx.buffers.list() return current.buffers or {} end
function ctx.buffers.open(id) effect("buffer", {id = id}) end
function ctx.tasks.latest(_, fn) return fn(ctx) end
function ctx.documents.snapshot() return current.document end
function ctx.documents.apply(edits) effect("red/DocumentApply", edits) end
function ctx.editor.open_location(location, direction)
    effect("location", { location = location, direction = direction })
end

function ctx.ui.picker(spec)
    view = spec
    local function publish(items)
        spec.items = items
        effect("red/PickerOpen", { id = "lua", title = spec.title, items = items, options = spec.options })
    end
    publish(spec.items)
    return {
        close = function() if view == spec then view = nil end end,
        items = function(_, rows) publish(rows) end,
    }
end

function ctx.ui.create_text_panel(id, opts)
    panels[id] = { title = opts.title or id, text = "" }
end
function ctx.ui.update_text_panel(id, items)
    local lines = {}
    for _, item in ipairs(items) do lines[#lines + 1] = item.text or "" end
    panels[id].text = table.concat(lines, "\n")
end
function ctx.ui.focus_panel(id) effect("info", panels[id]) end
function ctx.ui.close_panel(id) panels[id] = nil end

-- Only these names are visible to plugin code. Do not expose the loader
-- used to evaluate the plugin in its isolated environment.
local function environment()
    local env = {
        assert = assert, error = error, ipairs = ipairs, next = next, pairs = pairs,
        pcall = pcall, select = select, tonumber = tonumber, tostring = tostring, type = type,
        table = table, math = math, utf8 = utf8, string = string,
        require = function(name)
            if name == "red" then return red end
            error("unsupported module: " .. tostring(name))
        end,
    }
    string.dump = nil
    env._G = env
    return env
end

function activate(source)
    local f, err = load(source, "plugin", "t", environment())
    assert(f, err)
    f()
    return "ok"
end

function dispatch(wire)
    local request = json.decode(wire)
    local params = request.params or {}
    current = params
    effects = {}
    local result
    if request.method == "initialize" then
        local names, events = {}, {}
        for name, spec in pairs(commands) do
            names[#names + 1] = {name = name, metadata = {title = spec.title or name}}
        end
        for name in pairs(handlers) do events[#events + 1] = name end
        result = {protocol_version = 1, commands = names, events = events}
    elseif request.method == "command/execute" then
        local spec = assert(commands[params.name], "Unknown command")
        local _, err = spec.run(ctx, params.raw_args or "")
        if err then error(type(err) == "table" and err.message or tostring(err)) end
    elseif request.method == "event/notify" then
        local fn = handlers[params.name]
        if fn then fn(ctx, params.payload) end
    elseif request.method == "picker/event" and view then
        local previous = view
        if params.event == "cancelled" then
            view = nil
            if previous.cancelled then previous.cancelled() end
        elseif params.action and params.action ~= "" and previous.action then
            previous.action({action = params.action, item = params.item})
        elseif previous.selected then
            view = nil
            previous.selected(params.item)
        end
    end
    if not request.id then
        if #effects > 0 then return json.encode({jsonrpc = "2.0", method = "ui-events", params = effects}) end
        return ""
    end
    return json.encode({jsonrpc = "2.0", id = request.id, result = result or {effects = effects}})
end
