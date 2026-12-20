-- A fresh table owns all state for one invocation. Only generated code sees
-- this interface. It has an empty Lua environment and no module loader.
return function()
    local H = { functions = {}, minimum = math.mininteger }
    local tags = setmetatable({}, { __mode = "k" })
    local ret, stop, skip = {}, {}, {}
    local unit, limit = {}, 16 * 1024 * 1024
    H.unit, H.limit = unit, limit
    H.tag = function(value) return tags[value] end

    function H.fail(site, message)
        error("HUSK-R0001 at " .. site .. ": " .. message, 0)
    end

    function H.new(name, fields)
        local base = fields[".."]
        if type(base) == "table" then
            fields[".."] = nil
            for key, value in pairs(base) do
                if fields[key] == nil then fields[key] = value end
            end
        end
        tags[fields] = name
        return fields
    end

    H.none = H.new("None", {})
    function H.some(value)
        if value == nil then return H.none end
        return H.new("Some", { value })
    end

    function H.ignore() end
    function H.stop() error(stop, 0) end
    function H.continue() error(skip, 0) end
    function H.leave(value) error({ [ret] = value }, 0) end
    function H.wrap(body)
        return function(...)
            local ok, result = pcall(body, ...)
            if ok then return result end
            if type(result) == "table" and result[ret] ~= nil then return result[ret] end
            error(result, 0)
        end
    end

    function H.try(value, site)
        local name = tags[value]
        if name == "Ok" or name == "Some" then return value[1] end
        if name == "Err" or name == "None" then H.leave(value) end
        H.fail(site, "expected Result or Option")
    end

    function H.bool(value, site)
        if type(value) ~= "boolean" then H.fail(site, "expected bool") end
        return value
    end

    function H.equal(a, b)
        if a == b then return true end
        if type(a) ~= "table" or type(b) ~= "table" or tags[a] ~= tags[b] then return false end
        if a == unit or b == unit then return false end
        for k, v in pairs(a) do if not H.equal(v, b[k]) then return false end end
        for k in pairs(b) do if a[k] == nil then return false end end
        return true
    end

    function H.match(value, pattern, bindings)
        local kind, key = pattern[1], pattern[2]
        local out = bindings or {}
        if kind == "tag" then
            if type(value) ~= "table" or (tags[value] or "") ~= key then return nil end
            for field, child in pairs(pattern[3]) do
                if value[field] == nil or not H.match(value[field], child, out) then return nil end
            end
        elseif kind == "literal" then
            if not H.equal(value, key) then return nil end
        elseif kind == "bind" then
            out[key] = value
        end
        return out
    end

    function H.range(first, last, inclusive)
        return H.new("range", { start = first, ["end"] = last, inclusive = inclusive })
    end

    local function advance(body, ...)
        local ok, err = pcall(body, ...)
        if ok or err == skip then return true end
        if err == stop then return false end
        error(err, 0)
    end

    function H.loop(site, body)
        H.site = site
        while advance(body) do end
        return unit
    end

    function H.each(value, site, body)
        H.site = site
        if type(value) == "string" then
            for _, cp in utf8.codes(value) do
                if not advance(body, utf8.char(cp)) then break end
            end
        elseif tags[value] == "range" then
            local i, last = value.start, value["end"]
            if math.type(i) ~= "integer" or math.type(last) ~= "integer" then
                H.fail(site, "expected integer range")
            end
            while i < last or (value.inclusive and i == last) do
                if not advance(body, i) or i == math.maxinteger then break end
                i = i + 1
            end
        elseif type(value) == "table" then
            for i = 1, #value do if not advance(body, value[i]) then break end end
        else H.fail(site, "expected array, string or range") end
        return unit
    end

    function H.bounds(ty)
        if ty == "i32" then return -2147483648, 2147483647 end
        return math.mininteger, math.maxinteger
    end

    function H.cast(v, ty, site)
        if ty == "String" then return H.show(v) end
        if type(v) == "boolean" then v = v and 1 or 0 end
        if type(v) ~= "number" then H.fail(site, "expected numeric value") end
        if ty == "f64" then return v + 0.0 end
        if ty ~= "i32" and ty ~= "i64" then H.fail(site, "invalid cast to " .. ty) end
        local result = math.tointeger(v)
        if not result then H.fail(site, "not a finite whole number") end
        local lo, hi = H.bounds(ty)
        if result < lo or result > hi then H.fail(site, "integer outside " .. ty) end
        return result
    end

    -- Keep the signed operands in integer space. Lua's // rounds down,
    -- whereas Husk truncates toward zero and preserves the dividend's sign.
    function H.arithmetic(op, a, b, width)
        local lo, hi = H.bounds(width)
        local v
        if op == "+" then
            if (b > 0 and a > hi - b) or (b < 0 and a < lo - b) then return nil, "overflow" end
            v = a + b
        elseif op == "-" then
            if (b < 0 and a > hi + b) or (b > 0 and a < lo + b) then return nil, "overflow" end
            v = a - b
        elseif op == "*" then
            v = a * b
            if (a == -1 and b == lo) or (a ~= 0 and v // a ~= b) then return nil, "overflow" end
        else
            if b == 0 then return nil, "integer division by zero" end
            if a == lo and b == -1 then return nil, "overflow" end
            local q = a // b
            if (a < 0) ~= (b < 0) and a % b ~= 0 then q = q + 1 end
            if op == "%" then return a - q * b end
            v = q
        end
        if v < lo or v > hi then return nil, "overflow" end
        return v
    end

    function H.binary(op, a, b, width, site)
        if op == "==" then return H.equal(a, b) end
        if op == "!=" then return not H.equal(a, b) end
        if op == "<" then return a < b end
        if op == "<=" then return a <= b end
        if op == ">" then return a > b end
        if op == ">=" then return a >= b end
        if op == "+" and (type(a) == "string" or type(b) == "string") then
            local left, right = H.show(a), H.show(b)
            if #left + #right > limit then H.fail(site, "string exceeds limit") end
            return left .. right
        end
        if type(a) ~= "number" or type(b) ~= "number" then H.fail(site, "expected numeric operands") end
        if math.type(a) == "float" or math.type(b) == "float" then
            if op == "+" then return a + b end
            if op == "-" then return a - b end
            if op == "*" then return a * b end
            if op == "%" then return math.fmod(a, b) end
            return a / b
        end
        local value, err = H.arithmetic(op, a, b, width)
        if not value then H.fail(site, err) end
        return value
    end

    function H.get(obj, key, site)
        local text = type(obj) == "string"
        if type(obj) ~= "table" and not text then H.fail(site, "invalid field receiver") end
        if tags[key] == "range" then
            local length = text and utf8.len(obj) or #obj
            local first = key.start == unit and 0 or key.start
            local last = key["end"] == unit and length or key["end"]
            if key.inclusive then last = last + 1 end
            if first < 0 or last < first or last > length then H.fail(site, "invalid slice bounds") end
            if text then
                return obj:sub(utf8.offset(obj, first + 1), utf8.offset(obj, last + 1) - 1)
            end
            return table.move(obj, first + 1, last, 1, {})
        end
        if text then
            if math.type(key) ~= "integer" or key < 0 or key >= utf8.len(obj) then return unit end
            local offset = utf8.offset(obj, key + 1)
            return utf8.char(utf8.codepoint(obj, offset))
        end
        if type(key) == "number" then key = key + 1
        elseif tags[obj] == "tuple" then key = tonumber(key) + 1 end
        if obj[key] == nil then return unit end
        return obj[key]
    end

    function H.set(obj, key, value, op, site)
        if obj == unit or type(obj) ~= "table" then H.fail(site, "invalid assignment") end
        if type(key) == "number" then
            if key < 0 or key >= #obj then H.fail(site, "index out of bounds") end
            key = key + 1
        end
        if op ~= "=" then value = H.binary(op:sub(1, 1), obj[key], value, "", site) end
        obj[key] = value
    end

    function H.show(value)
        if value == unit then return "()" end
        if type(value) == "table" then
            local tag = tags[value]
            if tag == "None" then return "None" end
            local items = {}
            for i, child in ipairs(value) do items[i] = H.show(child) end
            if tag then return tag .. "(" .. table.concat(items, ", ") .. ")" end
            return "[" .. table.concat(items, ",") .. "]"
        end
        if type(value) == "function" then return "<function>" end
        if math.type(value) == "float" then return (tostring(value):gsub("%.0$", "")) end
        return tostring(value)
    end

    return H
end
