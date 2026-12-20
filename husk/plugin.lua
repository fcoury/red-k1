-- Adapt legacy command declarations and callback values to the public SDK.
-- Only schema entries can reach the editor. No request has a raw RPC path.
return function(red, schema)
    local H = prelude(runtime())
    H.case = scalar_case
    local functions = instantiate(H)
    local state, values, api = {}, {}, {}
    local activating, queued, lifecycle = true, {}, {}
    for _, call in ipairs(schema.calls) do
        local group, field = call.lua:match("^([%w_]+)%.([%w_]+)$")
        api[call.name] = { kind = call.kind, run = red[group][field] }
    end

    local function call(kind, name, ...)
        local op = assert(api[name], "Unknown host call " .. tostring(name))
        assert(kind == op.kind, "Invalid host call kind for " .. name)
        if activating then
            queued[#queued + 1] = { run = op.run, args = table.pack(...) }
            return H.unit
        end
        local result, error = op.run(...)
        if error then H.fail(name, type(error) == "table" and error.message or tostring(error)) end
        if result == nil then return H.unit end
        return result
    end

    local function command(spec, handler)
        spec.run = function(_, arguments)
            if spec.arguments then handler(arguments) else handler() end
        end
        red.command(spec)
    end

    local function on(event, handler)
        red.on(event, function(_, payload) handler(payload) end)
    end

    function H.print(text) return call("execute", "Print", text) end
    function H.host(name, args, site)
        local a, b, c = args[1], args[2], args[3]
        if name == "request" or name == "execute" then return call(name, a, table.unpack(args, 2)) end
        if name == "add_command" then
            command({ name = a }, b)
        elseif name == "on" then on(a, b)
        elseif name == "log" then red.log(table.unpack(args))
        elseif name == "state_set" then
            if b ~= nil then values[a] = b else state = a end
        elseif name == "state_patch" then
            for key, value in pairs(a) do state[key] = value end
        elseif name == "state_bool" then return values[a] == true
        elseif name == "state" then
            if a == nil then return state end
            if values[a] == nil then return H.unit end
            return values[a]
        elseif name == "push" or name == "extend" or name == "unshift" or name == "reverse" or name == "remove" then
            local out = red.array(table.move(a, 1, #a, 1, {}))
            if name == "extend" then table.move(b, 1, #b, #out + 1, out)
            elseif name == "remove" then
                if b >= 0 and b < #out then table.remove(out, b + 1) end
            else H.method(out, name, site, "", "", { b }) end
            return out
        elseif name == "len" or name == "join" or name == "contains" or name == "trim" or
               name == "starts_with" or name == "ends_with" or name == "split" or name == "slice" then
            return H.method(a, name, site, "", "", { b, c })
        elseif name == "range" then
            local out = red.array()
            for i = b and a or 0, (b or a) - 1 do out[#out + 1] = i end
            return out
        elseif name == "utf8_byte_to_char_index" then return utf8.len(a:sub(1, b)) or 0
        elseif name == "lower" then return H.case(a, false)
        elseif name == "replace_all" then return H.method(a, "replace", site, "", "", { b, c })
        elseif name == "char_at" then return H.get(a, b, site)
        elseif name == "char" then return utf8.char(a)
        elseif name == "int" then return math.tointeger(a) or b or 0
        elseif name == "string" then return H.show(a)
        elseif name == "text_field" then return type(a[b]) == "string" and a[b] or c or ""
        elseif name == "bool" then return a == true
        elseif name == "trim_line_end" then return (a:gsub("[\r\n]+$", ""))
        elseif name == "is_whitespace" then return a:find("^%s+$") ~= nil
        elseif name == "null" then return red.json.null
        elseif name == "parse_json" then return red.json.decode(a)
        elseif name == "editor_info" then return call("request", "GetEditorInfo")
        elseif name == "windows" then return call("request", "GetWindows")
        elseif name == "viewport_layout" then return call("request", "GetViewportLayout")
        else H.fail(site, "unknown Red host function " .. name) end
        return H.unit
    end

    for _, spec in ipairs(json.decode(husk_attributes)) do
        local handler = assert(functions[spec.handler])
        if spec.kind == "command" then command(spec, handler)
        elseif spec.kind == "on" then on(spec.name, handler)
        elseif spec.kind == "state" then state = handler()
        elseif spec.kind == "config" then
            red.configure(spec.name, function(_, payload) handler(payload) end)
        elseif spec.kind == "lifecycle" then
            assert(not lifecycle[spec.name], "duplicate hook " .. spec.name)
            lifecycle[spec.name] = handler
        end
    end
    if functions.activate and not lifecycle.activate then functions.activate() end
    activating = false
    if #queued > 0 or lifecycle.activate then
        red.lifecycle("activate", function()
            for _, op in ipairs(queued) do op.run(table.unpack(op.args, 1, op.args.n)) end
            if lifecycle.activate then lifecycle.activate() end
        end)
    end
    for key, handler in pairs(lifecycle) do
        if key ~= "activate" then red.lifecycle(key, function(_, payload) handler(payload) end) end
    end
end
