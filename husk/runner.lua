-- The compiler only installs definitions. Invocation, including nested
-- closures and callbacks, always occurs under the VM instruction hook.
local session
return function(input)
    local request = json.decode(input)
    local H = request.repl and session or prelude(runtime())
    if request.repl then session = H; H.cells = H.cells or {} end
    H.case = scalar_case
    local output, bytes = {}, 0
    H.print = function(value, newline, site)
        if type(value) ~= "string" then H.fail(site, "std::print expects a String") end
        local line = value .. (newline and "\n" or "")
        bytes = bytes + #line
        if bytes > 4194304 then H.fail(site, "output exceeds limit") end
        output[#output + 1] = line
        return H.unit
    end
    local functions = instantiate(H)
    local function display(v)
        if v == H.unit then return "()" end
        if type(v) == "string" then return json.encode(v) end
        if type(v) ~= "table" then return H.show(v) end
        local tag, items = H.tag(v), {}
        if tag == "range" then
            return display(v.start) .. (v.inclusive and "..=" or "..") .. display(v["end"])
        end
        for i, x in ipairs(v) do items[i] = display(x) end
        local body = table.concat(items, ", ")
        if not tag then return "[" .. body .. "]" end
        if tag == "tuple" then return "(" .. body .. (#items == 1 and ",)" or ")") end
        if tag == "Some" or tag == "None" then tag = "Option::" .. tag
        elseif tag == "Ok" or tag == "Err" then tag = "Result::" .. tag end
        if #items > 0 then return tag .. "(" .. body .. ")" end
        for key, x in pairs(v) do items[#items + 1] = key .. ": " .. display(x) end
        if #items == 0 then return tag end
        table.sort(items)
        return tag .. " { " .. table.concat(items, ", ") .. " }"
    end
    local function run()
        if request.define then return 0 end
        local entry = functions[request.name]
        local value
        if request.args then value = entry(request.argv)
        else value = entry() end
        if request.repl then return 0, value ~= H.unit and display(value) or "" end
        if request.result == "()" then
            if value ~= H.unit then error(request.name .. " declared () but returned " .. H.show(value), 0) end
        elseif request.result == "i32" then
            if math.type(value) ~= "integer" or value < 0 or value > 255 then
                error("main exit status must be between 0 and 255", 0)
            end
            return value
        elseif H.tag(value) == "Err" then error(H.show(value[1]), 0)
        elseif H.tag(value) ~= "Ok" or value[1] ~= H.unit then error("main must return Result<(), E>", 0) end
        return 0
    end
    local ok, status, result = pcall(run)
    if not ok and tostring(status):find("instruction limit exceeded", 1, true) then
        status = "HUSK-R0001 at " .. (H.site or request.site) .. ": Husk instruction budget exhausted"
    end
    return json.encode({
        output = table.concat(output),
        status = ok and status or 1,
        failure = not ok and tostring(status) or "",
        result = result or ""
    })
end
