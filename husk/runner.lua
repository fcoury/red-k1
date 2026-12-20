-- The compiler only installs definitions. Invocation, including nested
-- closures and callbacks, always occurs under the VM instruction hook.
return function(input)
    local request = json.decode(input)
    local H = prelude(runtime())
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
    local function run()
        local entry = functions[request.name]
        local value
        if request.args then value = entry(request.argv)
        else value = entry() end
        if request.repl then return 0, value ~= H.unit and H.show(value) or "" end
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
