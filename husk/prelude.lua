-- Pure operations available to both CLI programs and editor extensions.
return function(H)
    local unit, none, tag, some = H.unit, H.none, H.tag, H.some
    local function ok(v) return H.new("Ok", { v }) end
    local function err(v) return H.new("Err", { v }) end

    local function convert(v, target)
        if target == "" then target = "i32" end
        if target == "String" then return ok(H.show(v)) end
        if type(v) == "string" then
            if v == "" then return err("cannot parse an empty number") end
            if v:find("%s") or v:find("[xX]") then return err("invalid number") end
            if target == "f64" then
                if v:lower():match("^[+-]?inf") or v:lower():match("^[+-]?nan$") then
                    return err("number must be finite")
                end
            elseif not v:match("^[+-]?%d+$") then return err("invalid number") end
            v = tonumber(v)
            if not v then return err("invalid number") end
        end
        if target == "f64" then
            if math.abs(v) == math.huge or v ~= v then return err("number must be finite") end
            if (v + 0.0) ~= v then return err("integer cannot be represented exactly as f64") end
            return ok(v + 0.0)
        end
        local lo, hi = H.bounds(target)
        if math.type(v) ~= "integer" or v < lo or v > hi then
            return err("number is outside the target range")
        end
        return ok(v)
    end

    local function number(v, name, args, ty, site)
        local a, b = args[1], args[2]
        if name == "min" then return math.min(v, a) end
        if name == "max" then return math.max(v, a) end
        if name == "clamp" then
            if not (a <= b) then H.fail(site, "invalid clamp bounds") end
            return math.max(a, math.min(b, v))
        end
        if name == "abs" then
            if v == H.bounds(ty) and math.type(v) == "integer" then H.fail(site, "overflow") end
            return math.abs(v)
        end
        if name == "floor" then return math.floor(v) + 0.0 end
        if name == "ceil" then return math.ceil(v) + 0.0 end
        if name == "round" then return (v < 0 and math.ceil(v - 0.5) or math.floor(v + 0.5)) + 0.0 end
        if name == "trunc" then return (v < 0 and math.ceil(v) or math.floor(v)) + 0.0 end
        local mode, op = name:match("^(%w+)_(%w+)$")
        local operator = ({ add = "+", sub = "-", mul = "*", div = "/", rem = "%" })[op]
        if operator and (mode == "checked" or mode == "saturating") then
            local n = H.arithmetic(operator, v, a, ty)
            if mode == "checked" then return some(n) end
            if n then return n end
            local lo, hi = H.bounds(ty)
            if op == "mul" then return (a < 0) ~= (v < 0) and lo or hi end
            if op == "sub" then return a < 0 and hi or lo end
            return a < 0 and lo or hi
        end
    end

    local function split(text, needle, once, last)
        local out, start, match = {}, 1
        if needle == "" then
            if once then
                return some(H.new("tuple", last and { text, "" } or { "", text }))
            end
            out[1] = ""
            for _, cp in utf8.codes(text) do out[#out + 1] = utf8.char(cp) end
            out[#out + 1] = ""
            return out
        end
        while true do
            local at = text:find(needle, start, true)
            if not at then break end
            if once then
                match = at
                if not last then break end
                start = at + 1
            else
                out[#out + 1] = text:sub(start, at - 1)
                start = at + #needle
            end
        end
        if once then
            if not match then return none end
            return some(H.new("tuple", { text:sub(1, match - 1), text:sub(match + #needle) }))
        end
        out[#out + 1] = text:sub(start)
        return out
    end

    local function text(v, name, args, site)
        local a, b = args[1], args[2]
        if name == "len" or name == "length" then return utf8.len(v) end
        if name == "is_empty" then return v == "" end
        if name == "trim" then return (v:gsub("^%s+", ""):gsub("%s+$", "")) end
        if name == "trim_start" then return (v:gsub("^%s+", "")) end
        if name == "trim_end" then return (v:gsub("%s+$", "")) end
        if name == "starts_with" or name == "startsWith" then return v:sub(1, #a) == a end
        if name == "ends_with" or name == "endsWith" then return a == "" or v:sub(-#a) == a end
        if name == "strip_prefix" then
            if v:sub(1, #a) == a then return some(v:sub(#a + 1)) end
            return none
        end
        if name == "strip_suffix" then
            if a == "" or v:sub(-#a) == a then return some(v:sub(1, #v - #a)) end
            return none
        end
        if name == "to_lowercase" or name == "to_lower_case" or name == "toLowerCase" then
            return H.case(v, false)
        end
        if name == "to_uppercase" or name == "to_upper_case" or name == "toUpperCase" then
            return H.case(v, true)
        end
        if name == "contains" or name == "includes" then return v:find(a, 1, true) ~= nil end
        if name == "is_ascii_digit" then return v:match("^%d$") ~= nil end
        if name == "to_digit" then
            if a < 2 or a > 36 or not v:match("^%w$") then return none end
            return some(tonumber(v, a))
        end
        if name == "repeat" then
            if a < 0 or (#v > 0 and a > H.limit // #v) then H.fail(site, "invalid repeat count") end
            return v:rep(a)
        end
        if name == "split" then return split(v, a) end
        if name == "split_once" or name == "rsplit_once" then
            return split(v, a, true, name == "rsplit_once")
        end
        if name == "replace" then
            local parts = split(v, a)
            if #parts > 1 and #b > H.limit // (#parts - 1) then H.fail(site, "string exceeds limit") end
            local result = table.concat(parts, b)
            if #result > H.limit then H.fail(site, "string exceeds limit") end
            return result
        end
        local out = {}
        if name == "split_whitespace" then
            for word in v:gmatch("%S+") do out[#out + 1] = word end
            return out
        end
        if name == "chars" then
            for _, cp in utf8.codes(v) do out[#out + 1] = utf8.char(cp) end
            return out
        end
        if name == "lines" then
            for line in v:gmatch("([^\n]*)\n") do out[#out + 1] = (line:gsub("\r$", "")) end
            local tail = v:match("([^\n]*)$")
            if tail ~= "" then out[#out + 1] = tail end
            return out
        end
        if name == "index_of" or name == "indexOf" or name == "find" then
            local at = v:find(a, 1, true)
            return at and utf8.len(v:sub(1, at - 1)) or -1
        end
        if name == "slice" or name == "substring" then return H.get(v, H.range(a, b or unit, false), site) end
    end

    local function array(v, name, args, site)
        local a, b = args[1], args[2]
        if name == "is_empty" then return #v == 0 end
        if name == "len" or name == "length" then return #v end
        if name == "get" then return some(v[a + 1]) end
        if name == "first" then return some(v[1]) end
        if name == "last" then return some(v[#v]) end
        if name == "push" then v[#v + 1] = a; return unit end
        if name == "unshift" then table.insert(v, 1, a); return unit end
        if name == "pop" or name == "shift" then
            if #v == 0 then return none end
            return some(table.remove(v, name == "pop" and #v or 1))
        end
        if name == "sort" then table.sort(v, a); return unit end
        if name == "reverse" then
            for i = 1, #v // 2 do
                local j = #v + 1 - i
                v[i], v[j] = v[j], v[i]
            end
            return unit
        end
        if name == "slice" then return H.get(v, H.range(a, b or unit, false), site) end
        if name == "join" then
            local parts = {}
            for i, x in ipairs(v) do parts[i] = H.show(x) end
            return table.concat(parts, a or ",")
        end
        if name == "contains" or name == "includes" or name == "indexOf" or name == "index_of" then
            local index = name == "indexOf" or name == "index_of"
            for i, x in ipairs(v) do if H.equal(x, a) then return index and i - 1 or true end end
            return index and -1 or false
        end
        if name == "reduce" or name == "fold" then
            if name == "fold" then a, b = b, a end
            local start = 1
            if b == nil then b, start = v[1], 2 end
            if b == nil then H.fail(site, "reduce on empty array") end
            for i = start, #v do b = a(b, v[i]) end
            return b
        end
        if name == "map" or name == "filter" then
            local out = {}
            for _, x in ipairs(v) do
                if name == "map" then out[#out + 1] = a(x)
                elseif H.bool(a(x), site) then out[#out + 1] = x end
            end
            return out
        end
        if name == "forEach" or name == "for_each" then
            for _, x in ipairs(v) do a(x) end
            return unit
        end
        if name == "some" or name == "any" or name == "every" or name == "all" then
            local all = name == "every" or name == "all"
            for _, x in ipairs(v) do if H.bool(a(x), site) ~= all then return not all end end
            return all
        end
        if name == "findIndex" or name == "find_index" or name == "findLastIndex" or
           name == "find_last_index" or name == "find" then
            local reverse = name == "findLastIndex" or name == "find_last_index"
            for i = 1, #v do
                local j = reverse and #v + 1 - i or i
                if H.bool(a(v[j]), site) then return name == "find" and some(v[j]) or j - 1 end
            end
            return name == "find" and none or -1
        end
    end

    function H.method(v, name, site, ty, target, args)
        local t, a = tag(v), args[1]
        local named = t and H.functions[t .. "::" .. name]
        if named then return named(v, table.unpack(args)) end
        if name == "to_string" then return H.show(v) end
        if name == "parse" or name == "try_into" then return convert(v, target) end
        if name == "into" then return H.cast(v, target, site) end
        if name == "is_some" then return t == "Some" end
        if name == "is_none" then return t == "None" end
        if name == "is_ok" then return t == "Ok" end
        if name == "is_err" then return t == "Err" end
        if name == "ok" then return t == "Ok" and some(v[1]) or none end
        if name == "err" then return t == "Err" and some(v[1]) or none end
        if name == "unwrap_or" or name == "unwrap" or name == "expect" then
            if t == "Some" or t == "Ok" then return v[1] end
            if name == "unwrap_or" then return a end
            H.fail(site, a or "unwrap failed")
        end
        if t == "range" then
            local first, last = v.start, v["end"]
            if name == "is_empty" then return first > last or (first == last and not v.inclusive) end
            if name == "contains" then return a >= first and (a < last or (v.inclusive and a == last)) end
        end
        local result
        if type(v) == "number" then result = number(v, name, args, ty, site)
        elseif type(v) == "string" then result = text(v, name, args, site)
        elseif type(v) == "table" and v ~= unit then result = array(v, name, args, site) end
        if result == nil then H.fail(site, "unknown method " .. name) end
        return result
    end

    -- Width and precision are bounded separately from the value budget.
    -- A format string never becomes a general Lua pattern or format call.
    function H.format(fmt, args, captures, site)
        local out, i, nextarg = {}, 1, 1
        while i <= #fmt do
            local at = fmt:find("[{}]", i)
            if not at then out[#out + 1] = fmt:sub(i); break end
            out[#out + 1] = fmt:sub(i, at - 1)
            local c = fmt:sub(at, at)
            if fmt:sub(at + 1, at + 1) == c then
                out[#out + 1], i = c, at + 2
            else
                local close = fmt:find("}", at + 1, true)
                if c == "}" or not close then H.fail(site, "unmatched format delimiter") end
                local key, spec = fmt:sub(at + 1, close - 1):match("^([^:]*):?(.*)$")
                local value
                if key == "" then value, nextarg = args[nextarg], nextarg + 1
                elseif key:match("^%d+$") then value = args[tonumber(key) + 1]
                else value = captures[key] end
                if value == nil then H.fail(site, "missing format argument " .. key) end
                local rendered = H.show(value)
                if spec:match("^0?%d?%d?[xXod]$") then
                    rendered = string.format("%" .. spec, value)
                elseif spec:match("^%.%d%d?$") then
                    rendered = string.format("%" .. spec .. "f", value)
                elseif spec:match("^0?%d%d?$") then
                    rendered = string.format("%" .. spec .. "d", value)
                elseif spec == "?" and type(value) == "string" then
                    rendered = string.format("%q", value)
                end
                out[#out + 1], i = rendered, close + 1
            end
        end
        return table.concat(out)
    end
    return H
end
