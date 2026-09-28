-- Execute the licensed advisor files in a minimal Lua environment and emit only
-- suggested build names, ordered picks, and the corresponding coordinates.
-- The output is transient: never distribute or commit extracted build data.
local ZGV = { TalentAdvisor = {} }
_G.ZGV = ZGV -- Builds.lua expects the addon global; Data.lua receives it as vararg.
local data = assert(arg[2], "TalentAdvisor-Data.lua required")
local builds = assert(arg[1], "TalentAdvisor-Builds.lua required")
assert(loadfile(data))("ZygorGuidesViewer", ZGV)
assert(loadfile(builds))()
local function escape(s)
    return '"' .. tostring(s):gsub('[%z\1-\31\\"]', function(c)
        if c == '"' then return '\\"' end
        if c == '\\' then return '\\\\' end
        return string.format('\\u%04x', string.byte(c))
    end) .. '"'
end
local function json(v)
    if type(v) == "string" then return escape(v) end
    if type(v) == "number" then return tostring(v) end
    if type(v) == "boolean" then return tostring(v) end
    assert(type(v) == "table", "unsupported JSON value")
    local result = {}
    if #v > 0 then
        for _, x in ipairs(v) do result[#result + 1] = json(x) end
        return "[" .. table.concat(result, ",") .. "]"
    end
    for k, x in pairs(v) do result[#result + 1] = escape(k) .. ":" .. json(x) end
    return "{" .. table.concat(result, ",") .. "}"
end
local function picks(raw)
    local result = {}
    for line in (raw or ""):gmatch("[^\r\n]+") do
        local talent = line:match("^%s*(.-)%s*$")
        if talent ~= "" then result[#result + 1] = talent end
    end
    return result
end

for class, builds in pairs(ZGV.TalentAdvisor.Builds) do
    for _, build in ipairs(builds) do
        if build.suggested then
            local coordinates = {}
            for section, names in pairs(assert(ZGV.TalentAdvisor.TalentNodes[class][build.spec])) do
                coordinates[tostring(section)] = names
            end
            print(json({ class = class, spec = build.spec, name = build.name,
                ident = build.ident, hero = build.hero, coordinates = coordinates,
                classtalents = picks(build.classtalents),
                spectalents = picks(build.spectalents),
                herolefttalents = picks(build.herolefttalents),
                herorighttalents = picks(build.herorighttalents) }))
        end
    end
end
