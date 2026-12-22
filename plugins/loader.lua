-- Trusted Lua bridge. The plugin receives only the bindings installed below.
-- The host owns every file it can require and every operation it can request.
local null, array_type = json_null, json_array
-- Keep the error handler private. Lua looks up global function names
-- when printing a traceback, including the native frame for xpcall.
local traceback = source_trace
source_trace = nil
local function array(t)
    return setmetatable(t or {}, array_type)
end

local function decode(text)
    assert(type(text) == "string", "Expected JSON text")
    local value, reason = json_decode(text)
    if value == nil then error(traceback(reason or "Invalid JSON"), 0) end
    return value
end

-- Use the fewest significant digits that round-trip to the same double.
-- Red keeps the decimal point on whole floats and uses exponents outside
-- this range. Lua's default string conversion can lose significant digits.
local function number_text(value)
    if math.type(value) == "integer" then return tostring(value) end
    for places = 0, 16 do
        local text = string.format("%." .. places .. "e", value)
        if tonumber(text) == value then
            local digits, exponent = text:match("^(.-)e(.*)$")
            local e = tonumber(exponent)
            if e < -5 or e >= 16 then
                return digits .. "e" .. (e < 0 and "" or "+") .. e
            end
            return string.format("%." .. math.max(1, places - e) .. "f", value)
        end
    end
    error("Cannot represent number as JSON")
end

-- Red reports the field or item that owns a malformed subtree.
local function invalid(context, reason)
    if type(context) == "string" then reason = "field " .. context
    elseif context then reason = "item [" .. context .. "]" end
    error(traceback(reason), 0)
end

-- Explicit null, empty arrays and empty objects have distinct wire values.
local function encode(v, seen, depth, context)
    if v == null or v == nil then return "null" end
    local kind = type(v)
    if kind == "number" and math.abs(v) < math.huge then return number_text(v) end
    if kind == "string" or kind == "boolean" then return json.encode(v) end
    if kind ~= "table" then invalid(context, "cannot pass " .. kind .. " as editor data") end
    seen, depth = seen or {}, depth or 0
    if seen[v] then invalid(context, "cyclic table") end
    if depth >= 64 then invalid(context, "table nesting exceeds 64 levels") end
    seen[v] = true
    local out = {}
    local seq = getmetatable(v) == array_type or rawlen(v) > 0
    if seq then
        for i = 1, #v do
            if v[i] == nil then invalid(context, "array has a hole at " .. i) end
            out[i] = encode(v[i], seen, depth + 1, context or i)
        end
        for key in pairs(v) do
            if math.type(key) ~= "integer" or key <= 0 or key > #v then
                invalid(context, "runtime error: expected a dense array")
            end
        end
    else
        local keys = {}
        for key in pairs(v) do
            if type(key) ~= "string" then invalid(context, "record keys must be strings") end
            keys[#keys + 1] = key
        end
        table.sort(keys)
        for i, key in ipairs(keys) do
            out[i] = json.encode(key) .. ":" .. encode(v[key], seen, depth + 1, context or key)
        end
    end
    seen[v] = nil
    local body = table.concat(out, ",")
    if seq then return "[" .. body .. "]" end
    return "{" .. body .. "}"
end

function encode_plugin_value(value) return encode(value) end
function decode_plugin_value(text) return decode(text) end

local schema = json.decode(host_schema)
local function bindings()
    local red, decl, bind, finish, seal = assert(load(red_sdk, "@red/sdk.lua", "t"))()
    for _, call in ipairs(schema.calls) do bind(call.lua, call.kind, call.name) end
    for _, helper in ipairs(schema.lua_helpers) do
        if helper.native then bind(helper.name, "helper", helper.native) end
    end
    red.state, red.array, red.host_version = {}, array, schema.version
    red.json = { null = null, encode = sdk_encode, decode = sdk_decode }
    red.util = assert(load(red_values, "@red/values.lua", "t"))(red)
    finish()
    return red, decl, seal
end

local sources = {}
function loaded_sources()
    return encode(sources)
end

local types = { integer=true, number=true, boolean=true, string=true, object=true, array=true }
local function check_type(name)
    assert(type(name) == "string" and types[name:gsub("%?$", "")], "Unknown argument type " .. tostring(name))
end

-- Strip the loader's frames after the plugin error handler has run.
local function plugin_trace(result)
    local limit = result:find("\n\t[C]: in global 'xpcall'", 1, true)
        or result:find("\n\t[C]: in function 'xpcall'", 1, true)
    if limit then return result:sub(1,limit-1) end
    return result
end

-- Preserve source frames across coroutine.resume. The loader and
-- runner are private to this worker and are not plugin source files.
local function protected_handler(fn)
    return function(...)
        local ok, value, err = xpcall(fn, traceback, ...)
        if not ok then
            local trace = plugin_trace(value):gsub("stack traceback:\n\t%[C%]: in %?\n", "stack traceback:\n", 1)
            error("runtime error: " .. trace, 0)
        end
        return value, err
    end
end

local function instance(package, entry)
    local red, decl, seal = bindings()
    local env = {
        assert = assert, error = error, ipairs = ipairs, pairs = pairs, next = next,
        select = select, tonumber = tonumber, tostring = tostring, type = type,
        rawequal = rawequal, rawget = rawget, _VERSION = _VERSION,
    }
    for name, lib in pairs({ math = math, table = table, string = string, utf8 = utf8 }) do
        env[name] = {}
        for key, value in pairs(lib) do
            if key ~= "dump" then env[name][key] = value end
        end
    end
    local loaded, loading, sealed = { red = red }, {}, false
    local missing_module
    local function execute(src)
        sources[src.path] = src.stamp or true
        local chunk, err = load(src.source, "@" .. src.path, "t", env)
        if not package.trace_errors then
            if not chunk then error(err, 0) end
            return chunk()
        end
        -- Test files keep their own source location under the plugin entry.
        local path = src == entry and package.entry.path or src.path
        if not chunk then error(path .. ": syntax error: " .. err, 0) end
        local ok, result = xpcall(chunk, traceback)
        if not ok then
            local trace = plugin_trace(result)
            if missing_module and trace:sub(1, #missing_module) == missing_module then
                -- Report the requested module and its actual lookup root.
                -- Leave the plugin's source frames intact for navigation.
                local caller = trace:find("\n\t" .. src.path .. ":", 1, true)
                if caller then trace = missing_module .. "\nstack traceback:" .. trace:sub(caller) end
                error(path .. ": " .. trace, 0)
            end
            error(path .. ": runtime error: " .. trace, 0)
        end
        return result
    end
    function env.require(name)
        assert(type(name) == "string" and #name > 0 and #name <= 128 and name:match("^[%w_.]+$")
            and not (name:find("%.%.") or name:match("^%.") or name:match("%.$")), "Invalid module name")
        if loaded[name] ~= nil then return loaded[name] end
        assert(not sealed, "require modules while loading the plugin")
        assert(not loading[name], "Circular module dependency: " .. name)
        local src = package.modules[name]
        if not src and package.trace_errors and package.module_root and package.module_root ~= "" then
            sources[package.module_root .. "/" .. name:gsub("%.", "/") .. ".lua"] = false
            missing_module = string.format("module %q not found under %s", name, package.module_root)
            error(missing_module, 0)
        end
        assert(src, "Unknown module: " .. name)
        loading[name] = true
        local value = execute(src)
        loaded[name] = value == nil and true or value
        loading[name] = nil
        return loaded[name]
    end
    if husk_plugin then husk_plugin(red, schema) else execute(entry) end
    sealed = true
    seal()
    local commands = {}
    local info = { id = package.id, entry = entry.path, commands = array(), events = array(),
                   hooks = array(), tests = array(), test_files = array() }
    assert(#decl.commands <= 2048, "Too many commands")
    for _, spec in ipairs(decl.commands) do
        assert(type(spec.name) == "string" and spec.name ~= "" and #spec.name < 128
            and not spec.name:find("%s"), "Invalid command name")
        local count = 0
        for key, ty in pairs(spec.args or {}) do
            count = count + 1
            assert(type(key) == "string" and key:match("^[%w_]+$"), "Invalid argument name " .. tostring(key))
            check_type(ty)
        end
        assert(count <= 32, "Too many arguments")
        if spec.result then check_type(spec.result) end
        assert(not spec.agent or spec.result, "agent commands require a result type")
        local function register(name)
            assert(not commands[name], "Duplicate command " .. name)
            commands[name] = spec
        end
        register(spec.name)
        -- Aliases are search terms and can overlap between commands.
        local path, line = source_location(spec.run)
        info.commands[#info.commands + 1] = {
            name = spec.name, title = spec.title or null, aliases = array(spec.aliases),
            description = spec.description or null, category = spec.category or null,
            arguments = spec.arguments or (spec.args ~= nil and next(spec.args) ~= nil),
            args = spec.args or {}, result = spec.result or null, agent = spec.agent == true,
            completions = array(spec.completions), source = path, line = line,
            scope = spec.scope or "editor", visible = spec.visible ~= false,
        }
    end
    for _, item in ipairs(decl.events) do info.events[#info.events + 1] = item.name end
    for _, item in ipairs(decl.tests) do info.tests[#info.tests + 1] = item.name end
    local hooks = {}
    for _, item in ipairs(decl.lifecycle) do
        local name = item.name
        assert(name == "activate" or name == "deactivate" or name == "state_export"
            or name == "state_import" or name == "before_exit", "Unknown lifecycle hook " .. name)
        assert(not hooks[name], "Duplicate lifecycle hook " .. name)
        hooks[name] = item.run
        info.hooks[#info.hooks + 1] = name
    end
    table.sort(info.hooks)
    return { red = red, decl = decl, commands = commands, info = info, hooks = hooks }
end

local package, active
function prepare(input)
    package = json.decode(input)
    active = instance(package, package.entry)
    local report = active.info
    for _, file in ipairs(package.tests) do
        local test = instance(package, file)
        report.test_files[#report.test_files + 1] = { source = file.label, names = test.info.tests }
    end
    return encode(report)
end

-- A red.test function yields its fixture to K1. The editor returns an observed
-- state before the Lua assertion resumes. Every t:run gets a fresh editor.
local test_thread
function start_tests()
    test_thread = coroutine.create(function()
        local driver, names = {}, array()
        local current_name
        function driver:run(fixture)
            return coroutine.yield({ fixture = fixture, test = current_name, ordinal = #names + 1 })
        end
        local function run(tests)
            for _, spec in ipairs(tests) do
                current_name = spec.name
                local ok, err = xpcall(spec.run, traceback, driver)
                if not ok then
                    -- A resumed test starts at the test function. Drop
                    -- the extra frame for our traceback callback.
                    local trace = plugin_trace(err):gsub("stack traceback:\n\t%[C%]: in %?\n", "stack traceback:\n", 1)
                    error("test " .. spec.name .. ": runtime error: " .. trace, 0)
                end
                names[#names + 1] = spec.name
            end
        end
        run(active.decl.tests)
        for _, file in ipairs(package.tests) do run(instance(package, file).decl.tests) end
        if #names == 0 then
            error("no red.test declarations found. Add a test under tests/ or next to the command", 0)
        end
        return { result = { id = package.id, passed = #names, tests = names } }
    end)
    return next_test("")
end

function next_test(result)
    local ok, value = coroutine.resume(test_thread, result ~= "" and json.decode(result) or nil)
    if not ok then error(value, 0) end
    return encode(value)
end

return { encode = encode, decode = decode, array = array, null = null, instance = instance, bindings = bindings,
         protected_handler = protected_handler,
         active = function() return active end, package = function() return package end }
