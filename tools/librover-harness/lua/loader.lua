-- Harness loader (item 680): builds the stub environment every addon file runs in, and loads files into it.
-- Called once from `harness` with the Python host table H. Returns the API the driver uses.
-- Every global the addon reads that is not stubbed raises "UNSTUBBED: <name>" (loud), except the names in
-- NIL_OK below, which the engine tests for existence (`if GetFactionInfoByID then`) and expect to be nil.
local H, stubs_path = ...

local E = {}                      -- the WoW global environment
local R = _G                      -- the real LuaJIT globals
local unstubbed = {}              -- name -> count, every UNSTUBBED hit (so the driver can list them all)

local NIL_OK = {}
for _, n in ipairs{
  "GetFactionInfoByID", "PlayerGetTimerunningSeasonID", "ZGV_LOADED", "WOW_PROJECT_CLASSIC", "WOW_PROJECT_BURNING_CRUSADE_CLASSIC",
  "WOW_PROJECT_WRATH_CLASSIC", "WOW_PROJECT_CATACLYSM_CLASSIC", "WOW_PROJECT_MISTS_CLASSIC", "GetSpellCooldown",
  "LibStub", "LIBSTUB", "DEBUG_MATCHING", "DEBUG_DOLINKAGE", "LibRoverFrame", "ZygorGuidesViewerPointerOverlay", "LibRover", "LibTaxi", "LibRover_Node", "LibRover_NodeSet", "LibRover_NodeSetHeap", "LibRover_Region",
  "GetSpellInfo",   -- removed in retail; LibRover-1.0.lua:19 tests it and falls back to C_Spell.GetSpellInfo (item 687)
} do NIL_OK[n] = true end
E.__NIL_OK = NIL_OK

-- discovery mode (HARNESS_DISCOVER=1): an UNSTUBBED read is logged and answered with a permissive "ghost" instead of
-- raising, so one run lists every gap; the route is then not trustworthy (the harness exits 1)
local ghost
ghost = setmetatable({}, {__index = function() return ghost end, __call = function() return ghost end,
  __concat = function() return "" end, __tostring = function() return "" end, __len = function() return 0 end,
  __add = function() return 0 end, __sub = function() return 0 end, __mul = function() return 0 end,
  __div = function() return 0 end, __lt = function() return false end, __le = function() return false end})
local function miss(full)
  unstubbed[full] = (unstubbed[full] or 0) + 1
  if H.discover then return ghost end
  error("UNSTUBBED: " .. full, 3)
end
local function loud(name, tbl, nilok)
  return setmetatable(tbl or {}, {
    __index = function(t, k)
      if nilok and nilok[k] then return nil end
      return miss(name .. "." .. tostring(k))
    end,
  })
end
E.__loud = loud

setmetatable(E, {
  __index = function(t, k)
    if NIL_OK[k] then return nil end
    if type(k) == "string" then return miss(k) end
  end,
})
E._G = E

-- plain Lua / WoW utility aliases (not WoW *API*; the engine just expects them)
for _, n in ipairs{"assert","error","ipairs","pairs","next","pcall","xpcall","select","tonumber","tostring","type","unpack",
  "rawget","rawset","rawequal","setmetatable","getmetatable","loadstring","setfenv","getfenv","collectgarbage","newproxy",
  "math","string","table","bit","os","coroutine"} do E[n] = R[n] end
-- WoW's `bit` library (32-bit, unsigned results); PUC Lua 5.1 has none (LuaJIT's was passed through above). The harness
-- runs Lua 5.1 since item 687: the client's table iteration order, which LuaJIT does not reproduce.
if not rawget(E, "bit") then
  local function u32(x) return x % 4294967296 end
  local function op(a, b, f)
    a, b = u32(a), u32(b)
    local r, p = 0, 1
    for _ = 1, 32 do
      local x, y = a % 2, b % 2
      if f(x, y) then r = r + p end
      a, b, p = (a - x) / 2, (b - y) / 2, p * 2
    end
    return r
  end
  E.bit = {
    band = function(a, b, ...) local r = op(a, b, function(x, y) return x == 1 and y == 1 end) if ... then return E.bit.band(r, ...) end return r end,
    bor = function(a, b, ...) local r = op(a, b, function(x, y) return x == 1 or y == 1 end) if ... then return E.bit.bor(r, ...) end return r end,
    bxor = function(a, b, ...) local r = op(a, b, function(x, y) return x ~= y end) if ... then return E.bit.bxor(r, ...) end return r end,
    bnot = function(a) return 4294967295 - u32(a) end,
    lshift = function(a, n) return u32(u32(a) * 2 ^ n) end,
    rshift = function(a, n) return math.floor(u32(a) / 2 ^ n) end,
    mod = math.fmod,
  }
end
E.table = setmetatable({}, {__index = R.table})
E.string = setmetatable({}, {__index = R.string})
E.math = setmetatable({}, {__index = R.math})
E.os = {time = R.os.time, date = R.os.date, clock = R.os.clock}
E.floor, E.ceil, E.abs, E.max, E.min, E.sqrt, E.sin, E.cos, E.tan, E.atan, E.atan2, E.acos, E.asin, E.exp, E.log, E.log10, E.random, E.fmod, E.deg, E.rad, E.pi =
  math.floor, math.ceil, math.abs, math.max, math.min, math.sqrt, math.sin, math.cos, math.tan, math.atan, math.atan2, math.acos, math.asin, math.exp, math.log, math.log10, math.random, math.fmod, math.deg, math.rad, math.pi
E.PI = math.pi   -- WoW's global (MapCoords.lua:10)
E.mod = function(a, b) return a - math.floor(a / b) * b end
E.tinsert, E.tremove, E.sort, E.concat, E.wipe = table.insert, table.remove, table.sort, table.concat,
  function(t) for k in pairs(t) do t[k] = nil end return t end
E.table.wipe = E.wipe
E.strlen, E.strsub, E.strfind, E.strlower, E.strupper, E.strrep, E.strbyte, E.strchar, E.strmatch, E.gsub, E.gmatch, E.format =
  string.len, string.sub, string.find, string.lower, string.upper, string.rep, string.byte, string.char, string.match, string.gsub, string.gmatch, string.format
E.tostringall = function(...) local t = {...} for i = 1, select("#", ...) do t[i] = tostring(t[i]) end return unpack(t) end
E.strtrim = function(s, chars) chars = chars or "%s" return (s:gsub("^[" .. chars .. "]+", ""):gsub("[" .. chars .. "]+$", "")) end
E.strsplit = function(delim, s, n)
  local out, pos = {}, 1
  while true do
    local a, b = string.find(s, delim, pos, true)
    if not a or (n and #out >= n - 1) then out[#out + 1] = string.sub(s, pos) break end
    out[#out + 1] = string.sub(s, pos, a - 1) pos = b + 1
  end
  return unpack(out)
end
E.strjoin = function(delim, ...) return table.concat({...}, delim) end
E.string.split = function(delim, s, n) return E.strsplit(delim, s, n) end
E.string.trim = E.strtrim
E.tContains = function(t, v) for _, x in pairs(t) do if x == v then return true end end return false end
E.CopyTable = function(t, seen)
  seen = seen or {}
  if seen[t] then return seen[t] end
  local c = {} seen[t] = c
  for k, v in pairs(t) do c[E.CopyTable(k, seen) ] = type(v) == "table" and E.CopyTable(v, seen) or v end
  return setmetatable(c, getmetatable(t))
end
E.Mixin = function(o, ...) for i = 1, select("#", ...) do for k, v in pairs((select(i, ...))) do o[k] = v end end return o end
E.CreateFromMixins = function(...) return E.Mixin({}, ...) end
E.issecretvalue = function() return false end
E.debugstack = function() return "" end
E.geterrorhandler = function() return function(e) error(e, 0) end end
E.print = function(...) local t = {} for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end H.log(table.concat(t, " ")) end
E.date, E.time = os.date, os.time

-- fake clock (seconds; the driver advances it) -------------------------------------------------------------------
E.__clock = {ms = 1000000, step = 0.5}   -- starts at 1000 s: CheckMaxSpeeds (:4785) treats a young clock as 'checked <1 s ago'
E.debugprofilestop = function() E.__clock.ms = E.__clock.ms + E.__clock.step return E.__clock.ms end
E.GetTime = function() return E.__clock.ms / 1000 end
E.GetServerTime = function() return H.now_utc end

-- file loading ---------------------------------------------------------------------------------------------------
local API = {E = E, unstubbed = unstubbed}
-- WoW runs PUC Lua 5.1, where an unknown escape (`\<`) is just the character; LuaJIT 2.1 rejects it. On that error
-- only, drop the backslash of every odd-length run before a character that is not a valid escape (data_transit.lua:592 `\<`).
local VALID_ESC = "abfnrtvxz0123456789\"'\n\r"
local function fix_escapes(text)
  return (text:gsub("(\\+)([^\\])", function(run, ch)
    if #run % 2 == 1 and not VALID_ESC:find(ch, 1, true) then return run:sub(2) .. ch end
  end))
end
local function compile(text, chunkname)
  local f, err = loadstring(text, chunkname)
  if not f and err:find("invalid escape sequence", 1, true) then
    API.escape_fixed = (API.escape_fixed or 0) + 1
    f, err = loadstring(fix_escapes(text), chunkname)
  end
  if not f then error("load " .. chunkname .. ": " .. tostring(err), 0) end
  setfenv(f, E)
  return f
end
function API.load_file(path, addon_name, addon_table)
  local fh = assert(io.open(path, "rb"))
  local text = fh:read("*a") fh:close()
  return compile(text, "@" .. path)(addon_name, addon_table)
end
function API.load_text(text, name, addon_name, addon_table)
  return compile(text, name)(addon_name, addon_table)
end

-- stub groups -----------------------------------------------------------------------------------------------------
local ctx = {}                    -- the case (set by API.set_case before the stubs run)
API.ctx = ctx
local chunk = assert(loadfile(stubs_path))
setfenv(chunk, E)
API.stubs = chunk(E, H, ctx, loud, API)   -- returns {player=fn, world=fn, plumbing=fn, ...}
function API.install(case)
  for k in pairs(ctx) do ctx[k] = nil end
  for k, v in pairs(case) do ctx[k] = v end
  for _, g in ipairs{"plumbing", "player", "world", "maps", "maps2", "taxi"} do API.stubs[g]() end
end
return API
