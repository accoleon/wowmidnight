-------------------------------------------------------------------------------
-- WowTestHarness / Core.lua
--
-- Shared infrastructure for the harness:
--   * namespace + defensive (pcall-guarded) client API access
--   * a tiny JSON encoder (no libraries, Lua 5.1 syntax only)
--   * SavedVariables persistence as ONE escaped JSON string
--   * the event dispatch frame, the /wth slash command and its helpers
--   * a frame/region/FontString dumper used to read DRAWN text
--
-- Design rules (deliberate - keep them):
--   * No libraries, no external files, plain Lua 5.1 syntax only.
--   * Nothing here is a protected call: we only read client state. Every API
--     use is pcall-guarded, so a missing or renamed function degrades into a
--     recorded "absent" entry instead of a Lua error.
--   * The harness records with zero user interaction: the event frame is
--     registered at load and watching defaults to ON, so a fresh login is
--     captured from the first LFG event onwards.
--   * All state leaves the client as WowTestHarnessDB.json (a single string),
--     never as Lua tables, so the dump can be parsed without a Lua runtime.
-------------------------------------------------------------------------------

local ADDON_NAME, WTH = ...

WTH.addonName = ADDON_NAME
WTH.version = "1.0.0"
WTH.schema = "wowtestharness/1"
WTH.svName = "WowTestHarnessDB"
WTH.interface = 120107 -- retail 12.1.7.71423 (select(4, GetBuildInfo()))

-- Recording caps, shared with the modules: a full event record is a few KB,
-- so keep the journal inside a size SavedVariables can write quickly.
WTH.maxEvents = 400
WTH.maxProbes = 30

-- Handy for /dump and for anyone poking at the live client.
_G.WowTestHarness = WTH

local MAX_EVENTS = 800
local MAX_PROBES = 60
local MAX_ERRORS = 40
local FLUSH_INTERVAL = 1.5 -- seconds between throttled SavedVariables writes

local state = {
	config = { watching = true },
	session = {},
	events = {},
	probes = {},
	-- The mailbox search (Modules/Mail.lua, item 347): a ring of tooltip/cursor samples, kept in the
	-- journal rather than only in the chat frame because the driver reads them with `addon dump`.
	mailSamples = {},
	errors = {},
	unavailableEvents = {},
	unavailableApis = {},
	registered = {},
	hookedFrames = {},
	hookedFramesList = {},
	commands = {},
	seq = 0,
	dropped = 0,
	dirty = false,
	lastCapture = nil,
	lastPersistBytes = 0,
}
WTH.state = state

local NOTES = {
	"wowtestharness/1",
	"proposal.named.role is GetLFGProposal()'s role field (\"TANK\"/\"HEALER\"/\"DAMAGER\"/\"NONE\")",
	"drawn.knownTexts.LFGDungeonReadyDialogRoleLabel is the FontString the client fills from that role",
	"the client rewrites role \"NONE\" to \"DAMAGER\" before drawing, see derived.effectiveRole",
	"derived.* values are computed comparisons, not raw client state",
	"queued.rolesNamed.* booleans come from GetLFGRoles() (leader, tank, healer, damager)",
}

-------------------------------------------------------------------------------
-- tiny utilities
-------------------------------------------------------------------------------

function WTH.Nullable(v)
	if v == nil then return WTH.NULL end
	return v
end

-- Positional return access that preserves false: `(i <= n) and t[i] or NULL`
-- would turn a legitimate false into null.
function WTH.At(t, i, count)
	if i >= 1 and i <= count then return t[i] end
	return WTH.NULL
end

-- JSON null marker (a table, so it can sit in a Lua array without holes).
local NULL = setmetatable({}, { __wthNull = true })
WTH.NULL = NULL

-- Array marker carrying an explicit length, so arrays containing nil holes
-- (positional API returns) still encode deterministically.
function WTH.Arr(t, n)
	t = t or {}
	return setmetatable(t, { __wthArray = true, __length = n })
end

function WTH.Uptime()
	local ok, t = pcall(GetTime)
	if ok and type(t) == "number" then return t end
	return nil
end

function WTH.Now()
	local unix, stamp
	pcall(function() unix = time() end)
	pcall(function() stamp = date("%Y-%m-%d %H:%M:%S") end)
	local rec = {
		unix = WTH.Nullable(unix),
		uptime = WTH.Nullable(WTH.Uptime()),
		date = WTH.Nullable(stamp),
	}
	local ok, serverTime = pcall(GetServerTime)
	if ok and type(serverTime) == "number" then rec.serverTime = serverTime end
	return rec
end

-- Resolve "GetFoo" or "C_LFGInfo.GetFoo" without ever raising.
function WTH.ResolveGlobal(name)
	if type(name) ~= "string" then return nil end
	local node = _G
	for part in string.gmatch(name, "[^%.]+") do
		if type(node) ~= "table" then return nil end
		node = rawget(node, part)
		if node == nil then return nil end
	end
	if type(node) == "function" then return node end
	return nil
end

-- Human-readable "pformat" of one value (strings quoted, tables expanded).
function WTH.ValueString(v, depth)
	if v == nil then return "nil" end
	if v == NULL then return "null" end
	local tv = type(v)
	if tv == "string" then return string.format("%q", v) end
	if tv == "number" or tv == "boolean" then return tostring(v) end
	if tv == "table" then
		depth = depth or 3
		if depth <= 0 then return "<table>" end
		local parts = {}
		local mt = getmetatable(v)
		if mt and mt.__wthArray then
			local n = mt.__length or #v
			for i = 1, n do parts[#parts + 1] = WTH.ValueString(rawget(v, i), depth - 1) end
			return "[" .. table.concat(parts, ", ") .. "]"
		end
		local keys = {}
		for k in pairs(v) do keys[#keys + 1] = k end
		table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
		for i = 1, #keys do
			local k = keys[i]
			parts[#parts + 1] = tostring(k) .. "=" .. WTH.ValueString(v[k], depth - 1)
		end
		return "{" .. table.concat(parts, ", ") .. "}"
	end
	return "<" .. tv .. ">"
end

-- pformat for a captured positional tuple ("(a, b, nil)").
function WTH.FormatTuple(list, fromIndex, count)
	local parts = {}
	for i = 1, count do parts[i] = WTH.ValueString(list[fromIndex + i - 1]) end
	return "(" .. table.concat(parts, ", ") .. ")"
end

-- Protect one call and keep the exact return count (trailing/interior nils
-- included) - needed because "select('#', ...)" is the only reliable arity.
local function pcallPack(fn, ...)
	local count = 0
	local function counter(...)
		count = select("#", ...)
		return ...
	end
	local packed = { pcall(function(...) return counter(fn(...)) end, ...) }
	return packed, count
end

-- Turn an arbitrary client value into something the JSON encoder understands.
function WTH.Sanitize(v, depth)
	depth = depth or 0
	if v == nil then return NULL end
	local tv = type(v)
	if tv == "number" or tv == "string" or tv == "boolean" then return v end
	if tv == "table" then
		if depth >= 2 then return WTH.ValueString(v) end
		local hasStringKey, numericKeys = false, 0
		for k in pairs(v) do
			if type(k) == "string" then hasStringKey = true else numericKeys = numericKeys + 1 end
		end
		if not hasStringKey and numericKeys > 0 and numericKeys == #v then
			local arr = {}
			for i = 1, #v do arr[i] = WTH.Sanitize(v[i], depth + 1) end
			return WTH.Arr(arr, #v)
		end
		local map = {}
		for k, val in pairs(v) do
			if type(k) == "string" or type(k) == "number" then
				map[tostring(k)] = WTH.Sanitize(val, depth + 1)
			end
		end
		return map
	end
	return "<" .. tv .. ">"
end

-- WTH.Call("GetLFGProposal") ->
--   { fn, ok, argc, count, returns = [typed values], formatted = "(...)",
--     error = <string when it failed> }
-- False and nil are preserved positionally (returns[i] is null for a nil).
function WTH.Call(name, ...)
	local fn = WTH.ResolveGlobal(name)
	local argc = select("#", ...)
	if type(fn) ~= "function" then
		return { fn = name, ok = false, argc = argc, error = "not present" }
	end
	local packed, count = pcallPack(fn, ...)
	if not packed[1] then
		return { fn = name, ok = false, argc = argc, error = tostring(packed[2]) }
	end
	local rec = {
		fn = name,
		ok = true,
		argc = argc,
		count = count,
		returns = WTH.Arr(nil, count),
	}
	for i = 1, count do
		rec.returns[i] = WTH.Sanitize(packed[i + 1])
	end
	rec.formatted = WTH.FormatTuple(packed, 2, count)
	return rec
end

-------------------------------------------------------------------------------
-- JSON encoder
-------------------------------------------------------------------------------

local JSON = {}
WTH.JSON = JSON

local JSON_ESCAPES = {
	['"'] = '\\"',
	['\\'] = '\\\\',
	['\b'] = '\\b',
	['\f'] = '\\f',
	['\n'] = '\\n',
	['\r'] = '\\r',
	['\t'] = '\\t',
}

function JSON.String(s)
	local body = string.gsub(s, "[%z\1-\31\\\"]", function(ch)
		return JSON_ESCAPES[ch] or string.format("\\u%04x", string.byte(ch))
	end)
	return '"' .. body .. '"'
end

function JSON.Number(n)
	if n ~= n or n == math.huge or n == -math.huge then return "null" end
	if math.floor(n) == n and math.abs(n) < 1e15 then return string.format("%d", n) end
	return string.format("%.14g", n)
end

local function encodeValue(v, depth, seen)
	local tv = type(v)
	if v == nil or v == NULL then return "null" end
	if tv == "boolean" then return v and "true" or "false" end
	if tv == "number" then return JSON.Number(v) end
	if tv == "string" then return JSON.String(v) end
	if tv == "table" then
		if depth > 24 then return '"[depth-limit]"' end
		if seen[v] then return '"[cycle]"' end
		seen[v] = true
		local out
		local mt = getmetatable(v)
		if mt and mt.__wthArray then
			local n = mt.__length
			if type(n) ~= "number" then n = #v end
			local parts = {}
			for i = 1, n do parts[i] = encodeValue(rawget(v, i), depth + 1, seen) end
			out = "[" .. table.concat(parts, ",") .. "]"
		else
			-- Keys decide the shape: string keys -> object, otherwise a plain
			-- sequence -> array (a table handed back by a client API has no
			-- array marker of ours).
			local keys, hasStringKey = {}, false
			for k in pairs(v) do
				if type(k) == "string" then
					hasStringKey = true
					keys[#keys + 1] = k
				end
			end
			if not hasStringKey and #v > 0 then
				local parts = {}
				for i = 1, #v do parts[i] = encodeValue(rawget(v, i), depth + 1, seen) end
				out = "[" .. table.concat(parts, ",") .. "]"
			else
				table.sort(keys)
				local parts = {}
				for i = 1, #keys do
					local k = keys[i]
					parts[i] = JSON.String(k) .. ":" .. encodeValue(v[k], depth + 1, seen)
				end
				out = "{" .. table.concat(parts, ",") .. "}"
			end
		end
		seen[v] = nil
		return out
	end
	return '"<' .. tv .. '>"'
end

function JSON.Encode(value)
	local seen = {}
	local ok, out = pcall(encodeValue, value, 0, seen)
	if not ok then
		return '"<encode-error: ' .. tostring(out) .. '>"'
	end
	return out
end

-------------------------------------------------------------------------------
-- recording
-------------------------------------------------------------------------------

function WTH.AddError(where, err)
	local rec = { where = where, error = tostring(err), t = WTH.Now() }
	state.errors[#state.errors + 1] = rec
	if #state.errors > MAX_ERRORS then table.remove(state.errors, 1) end
	state.dirty = true
end

-- Record an API that was probed but is not present in this client.
function WTH.AddUnavailableApi(name)
	for i = 1, #state.unavailableApis do
		if state.unavailableApis[i] == name then return end
	end
	state.unavailableApis[#state.unavailableApis + 1] = name
end

function WTH.AddRecord(bucketName, rec, cap)
	local bucket = state[bucketName]
	bucket[#bucket + 1] = rec
	if #bucket > cap then
		local excess = #bucket - cap
		for _ = 1, excess do table.remove(bucket, 1) end
		state.dropped = state.dropped + excess
	end
	state.lastCapture = rec
	state.dirty = true
	return rec
end

function WTH.ClientInfo()
	local version, build, date, toc
	pcall(function() version, build, date, toc = GetBuildInfo() end)
	local locale
	pcall(function() locale = GetLocale() end)
	return {
		version = WTH.Nullable(version),
		build = WTH.Nullable(build),
		buildDate = WTH.Nullable(date),
		tocInterface = WTH.Nullable(toc),
		locale = WTH.Nullable(locale),
		addonInterface = WTH.interface,
		addonVersion = WTH.version,
	}
end

function WTH.InitSession()
	local name, realm, class
	pcall(function() name, realm = UnitFullName("player") end)
	if not name then pcall(function() name = UnitName("player") end) end
	if not realm then pcall(function() realm = GetRealmName() end) end
	pcall(function() local _, token = UnitClass("player") class = token end)
	state.session = {
		started = WTH.Now(),
		character = WTH.Nullable(name),
		realm = WTH.Nullable(realm),
		class = WTH.Nullable(class),
		watching = state.config.watching and true or false,
	}
end

function WTH.BuildDocument(generatedBy)
	return {
		schema = WTH.schema,
		addon = WTH.addonName,
		version = WTH.version,
		generatedBy = generatedBy,
		generated = WTH.Now(),
		client = WTH.ClientInfo(),
		session = state.session,
		config = { watching = state.config.watching and true or false },
		counts = {
			events = #state.events,
			probes = #state.probes,
			errors = #state.errors,
			dropped = state.dropped,
			seq = state.seq,
		},
		unavailableEvents = WTH.Arr(state.unavailableEvents, #state.unavailableEvents),
		unavailableApis = WTH.Arr(state.unavailableApis, #state.unavailableApis),
		hookedFrames = WTH.Arr(state.hookedFramesList, #state.hookedFramesList),
		errors = WTH.Arr(state.errors, #state.errors),
		events = WTH.Arr(state.events, #state.events),
		probes = WTH.Arr(state.probes, #state.probes),
		mailSamples = WTH.Arr(state.mailSamples, #state.mailSamples),
		notes = WTH.Arr(NOTES, #NOTES),
	}
end

-- Serialise the whole journal into WowTestHarnessDB = { json = "<json>" }.
function WTH.Persist(reason)
	local payload = WTH.JSON.Encode(WTH.BuildDocument(reason or "auto"))
	local ok, err = pcall(function() WowTestHarnessDB = { json = payload } end)
	if not ok then return false, tostring(err) end
	state.dirty = false
	state.lastPersistBytes = #payload
	state.lastPersist = WTH.Now()
	return true, payload
end

local pump
local pumpOnUpdate
function WTH.MarkDirty(force)
	state.dirty = true
	if force then return WTH.Persist("forced") end
	if pump and not pump.armed then
		pump.armed = true
		pump.elapsed = 0
		pump:SetScript("OnUpdate", pumpOnUpdate)
	end
	return true
end

-------------------------------------------------------------------------------
-- chat helpers
-------------------------------------------------------------------------------

function WTH.Print(msg)
	print("|cff66ccff[WTH]|r " .. tostring(msg))
end

function WTH.RegisterCommand(name, help, handler)
	state.commands[name] = { help = help, handler = handler }
end

function WTH.HandleSlash(msg)
	local cmd, rest = string.match(msg or "", "^%s*(%S*)%s*(.-)%s*$")
	cmd = string.lower(cmd or "")
	if cmd == "" or cmd == "help" then
		WTH.Print("commands:")
		local names = {}
		for name in pairs(state.commands) do names[#names + 1] = name end
		table.sort(names)
		for i = 1, #names do
			WTH.Print("  /wth " .. names[i] .. " - " .. tostring(state.commands[names[i]].help))
		end
		return
	end
	local entry = state.commands[cmd]
	if not entry then
		WTH.Print("unknown command '" .. cmd .. "' (/wth help)")
		return
	end
	local ok, err = pcall(entry.handler, rest or "", cmd)
	if not ok then
		WTH.AddError("/wth " .. cmd, err)
		WTH.Print("error: " .. tostring(err))
	end
end

SLASH_WOWTESTHARNESS1 = "/wth"
SLASH_WOWTESTHARNESS2 = "/wowtestharness"
SlashCmdList["WOWTESTHARNESS"] = function(msg) WTH.HandleSlash(msg) end

-------------------------------------------------------------------------------
-- frame / region dumping (how the DRAWN text is read)
-------------------------------------------------------------------------------

local function safeCall(obj, method, ...)
	if obj == nil then return nil end
	local fn = obj[method]
	if type(fn) ~= "function" then return nil end
	local ok, a = pcall(fn, obj, ...)
	if not ok then return nil end
	return a
end
WTH.SafeCall = safeCall

local function safeCallMulti(obj, method, ...)
	if obj == nil then return nil end
	local fn = obj[method]
	if type(fn) ~= "function" then return nil end
	local count = 0
	local function counter(...)
		count = select("#", ...)
		return ...
	end
	local packed = { pcall(function(...) return counter(fn(obj, ...)) end, ...) }
	if not packed[1] or count == 0 then return nil end
	local out = {}
	for i = 1, count do out[i] = packed[i + 1] end
	return out
end

local function safeList(obj, method)
	if obj == nil then return {} end
	local fn = obj[method]
	if type(fn) ~= "function" then return {} end
	local ok, list = pcall(function() return { fn(obj) } end)
	if ok and type(list) == "table" then return list end
	return {}
end

-- Every _G key containing `needle` (defensive frame discovery).
function WTH.ScanGlobalNames(needle)
	local names = {}
	pcall(function()
		for k in pairs(_G) do
			if type(k) == "string" and string.find(k, needle, 1, true) then
				names[#names + 1] = k
			end
		end
	end)
	table.sort(names)
	return names
end

function WTH.IsWidget(obj)
	if obj == nil then return false end
	local tv = type(obj)
	if tv ~= "table" and tv ~= "userdata" then return false end
	return type(obj.GetObjectType) == "function"
end

-------------------------------------------------------------------------------
-- UI geometry -> screen pixels (ONE conversion)
--
-- `client.sh click|move` takes pixels of the compositor's output, the client lays its UI out in its
-- own units, and the two are not equal - so every frame rect this harness reports goes through here.
-- It was first written for `/wth queue` (measured in slice `leashverify`), and it is shared now that
-- the frame probe (Modules/UIFrame.lua, item 347) reads rects the queue flow never touched; a second
-- copy of this arithmetic is exactly what the 6.7% aiming error of 2026-09-29 was.
-------------------------------------------------------------------------------

-- A taint-safe positive number from an API getter: a 12.1 client value can be *secret*, and even
-- comparing one throws once execution is tainted, so the test lives inside the pcall as well.
local function positiveNumber(fn)
	local ok, v = pcall(fn)
	if not ok then return nil end
	local ok2, good = pcall(function() return type(v) == "number" and v > 0 end)
	if ok2 and good then return v end
	return nil
end
WTH.PositiveNumber = positiveNumber

-- The screen the client actually renders, which is what `client.sh click` addresses.
-- **MEASURED TWICE, and the first order was wrong.** `GetScreenHeight()` is NOT the render here: on this
-- project's headless client it returns 768 - UIParent's own size in UI units (`GetScreenWidth()`
-- = 1365.333 = physical/0.9375, i.e. the UI space), so reading it first made the factor 1.0 and silently
-- reproduced the original 6.7% error; `GetPhysicalScreenSize()` = 1280x720 IS the render. The cursor
-- oracle in `/wth queue` is what caught it (`X(900,600)` -> the oracle claimed (960.0,640.0)). So the
-- invariant is **physical / UIParent** - the same ratio `Screen.lua:pixelStep()` derives from
-- `GetScreenWidth()` vs the physical width - and `GetScreenHeight()` is only the FALLBACK, for a client
-- where the display API is unusable (under sway/Wayland it can name the host monitor; bar243b measured
-- height -1 there, which `positiveNumber` rejects, so the fallback takes over).
-- Returns factor, screen height, UIParent height, the source of the height (nil factor when unreadable).
local function screenScale()
	local uiH = select(2, pcall(function() return UIParent:GetHeight() end)) or 0
	local sh = positiveNumber(function() return select(2, GetPhysicalScreenSize()) end)
	local src = "GetPhysicalScreenSize()"
	if not sh then
		sh = positiveNumber(function() return GetScreenHeight() end)
		src = "GetScreenHeight()"
	end
	local ok, factor = pcall(function() return sh / uiH end)
	if ok then
		local ok2, good = pcall(function() return type(factor) == "number" and factor > 0 end)
		if ok2 and good then return factor, sh, uiH, src end
	end
	return nil, sh, uiH, nil
end
WTH.ScreenScale = screenScale

-- The screen-space rect of a frame: x1, y1 (top), x2, y2 (bottom) plus the conversion factor used,
-- or nil when it has no geometry. UI units -> the output pixels `client.sh click` takes. MEASURED 2026-09-29 (slice `leashverify`):
-- this client lays UIParent out at 768 UI units while the output is 720 px tall, so the old
-- `ui / uiScale()` (uiScale() = 1, so it divided by 1) reported every centre **6.7% too far right and
-- down** - it named the Find Group button at (409,528) where `IsMouseOver()` was true at (383,495),
-- exactly x0.9375 = 720/768, and a slice lost its join to that. The factor is the physical screen
-- height over UIParent's, READ rather than assumed, and it is printed beside every coordinate so a
-- driver can tell a real factor of 1 from an unreadable one. Verified on this headless setup, where the
-- game window fills the output; a windowed client would need the factor re-measured.
local function screenRect(f)
	local ok, l, t, w, h = pcall(function() return f:GetLeft(), f:GetTop(), f:GetWidth(), f:GetHeight() end)
	if not ok then l, t, w, h = nil, nil, nil, nil end
	if not l or not t or not w or not h then
		-- A frame anchored point-to-point answers nil to GetLeft/GetTop while Region:GetBoundsRect()
		-- still returns left, bottom, width, height - the mail frames are exactly this shape (measured on
		-- slice346-warbound, 2026-10-06: `GetLeft/GetTop/GetCenter` nil, `GetBoundsRect` = 27,188,83,42
		-- for MailFrameTab1), which is why the aiming in that item's rounds never landed. `bottom` is
		-- bottom-up from UIParent's bottom, so the top-down inset is bottom + height.
		local ok2, bl, bb, bw, bh = pcall(function() return f:GetBoundsRect() end)
		if ok2 and bl and bb and bw and bh then
			l, t, w, h = bl, bb + bh, bw, bh
		end
	end
	if not l or not t or not w or not h then return nil end
	local factor, _screenH, uiH = screenScale()
	local yTop = uiH - t
	if not factor then
		-- No screen size to convert with: report UI coordinates and say so, never a
		-- clickable-looking number that is 6.7% out.
		return l, yTop, l + w, yTop + h, nil
	end
	return l * factor, yTop * factor, (l + w) * factor, (yTop + h) * factor, factor
end
WTH.ScreenRect = screenRect

-- The frame's rect in the pixels `./client.sh click|move x y` takes: x, y (top-left edge), w, h and
-- the factor used, or nil when the frame has no geometry *or* the factor is unreadable.  A caller that
-- must aim at the frame takes the nil case as "do not click" - that is the whole point of returning
-- the factor rather than a coordinate that is 6.7% out.
function WTH.PixelRect(f)
	local x1, y1, x2, y2, factor = screenRect(f)
	if not x1 or not factor then return nil end
	return x1, y1, x2 - x1, y2 - y1, factor
end

-- UI units -> the pixels `client.sh move|click` takes, for a *point* rather than a frame - the
-- cursor (`GetCursorPosition()` is UI units, bottom-up: see `/wth queue`'s cursor oracle).  Same
-- factor as `screenRect`, so a driver can compare a cursor pixel with a frame rect directly.
function WTH.UItoPixel(x, y)
	local factor, _screenH, uiH = screenScale()
	if not factor or type(x) ~= "number" or type(y) ~= "number" then return nil end
	return x * factor, (uiH - y) * factor
end

-- One line describing a frame: name, type, text, checked/enabled/shown and the screen rect/centre.
-- Every read is pcall-guarded (a FontString has no GetChecked, a Region no IsEnabled) so the line is
-- best-effort rather than a crash, and the factor is always printed beside the coordinates.
local function frameFact(f)
	local name = (pcall(function() return f:GetName() end) and f:GetName()) or "?"
	local kind = (pcall(function() return f:GetObjectType() end) and f:GetObjectType()) or "?"
	local text = ""
	local ok, t = pcall(function() return f:GetText() end)
	if ok and type(t) == "string" then text = t end
	local checked, enabled = "", ""
	local okc, c = pcall(function() return f:GetChecked() end)
	if okc then checked = tostring(c) end
	local oke, e = pcall(function() return f:IsEnabled() end)
	if oke then enabled = tostring(e) end
	local shown = ""
	local oks, sh = pcall(function() return f:IsShown() end)
	if oks then shown = tostring(sh) end
	local x1, y1, x2, y2, factor = screenRect(f)
	if not x1 then return nil end
	return string.format("%s [%s] text=%q checked=%s enabled=%s shown=%s screen=%d,%d-%d,%d  centre=%d,%d factor=%s",
		name, kind, text, checked, enabled, shown, math.floor(x1), math.floor(y1), math.floor(x2), math.floor(y2),
		math.floor((x1 + x2) / 2), math.floor((y1 + y2) / 2),
		factor and string.format("%.4f", factor) or "?")
end
WTH.FrameFact = frameFact

-- Depth-first dump of a frame: its own text, its regions (FontStrings and
-- textures) and its children. `frames` collects flat frame records,
-- `texts` collects every non-empty FontString/button text with its path.
function WTH.DumpFrame(frame, path, depth, seen, frames, texts)
	if not WTH.IsWidget(frame) then return end
	if seen[frame] then return end
	if depth > 8 then return end
	seen[frame] = true

	local objectType = safeCall(frame, "GetObjectType")
	local frameName = safeCall(frame, "GetName")
	if type(frameName) ~= "string" or frameName == "" then frameName = nil end
	local rec = {
		path = path,
		name = WTH.Nullable(frameName),
		objectType = WTH.Nullable(objectType),
		shown = WTH.Nullable(safeCall(frame, "IsShown")),
		visible = WTH.Nullable(safeCall(frame, "IsVisible")),
		frameStrata = WTH.Nullable(safeCall(frame, "GetFrameStrata")),
		frameLevel = WTH.Nullable(safeCall(frame, "GetFrameLevel")),
		parent = WTH.NULL,
		text = WTH.NULL,
		textColor = WTH.NULL,
		regions = WTH.Arr(),
	}
	local parent = safeCall(frame, "GetParent")
	if WTH.IsWidget(parent) then rec.parent = WTH.Nullable(safeCall(parent, "GetName")) end

	local ownText = safeCall(frame, "GetText")
	if type(ownText) == "string" then
		rec.text = ownText
		if ownText ~= "" and objectType ~= "FontString" then
			texts[#texts + 1] = { path = path, name = frameName, objectType = objectType, text = ownText, shown = rec.shown }
		end
		local color = safeCallMulti(frame, "GetTextColor")
		if color then rec.textColor = WTH.Arr({ color[1], color[2], color[3], color[4] }, 4) end
	end

	local regions = safeList(frame, "GetRegions")
	for i = 1, #regions do
		local region = regions[i]
		if WTH.IsWidget(region) then
			local rType = safeCall(region, "GetObjectType")
			local regionName = safeCall(region, "GetName")
			if type(regionName) ~= "string" or regionName == "" then regionName = nil end
			local entry = {
				index = i,
				objectType = WTH.Nullable(rType),
				name = WTH.Nullable(regionName),
			}
			if rType == "FontString" then
				local text = safeCall(region, "GetText")
				entry.text = WTH.Nullable(text)
				entry.shown = WTH.Nullable(safeCall(region, "IsShown"))
				entry.visible = WTH.Nullable(safeCall(region, "IsVisible"))
				entry.font = WTH.Nullable(safeCall(region, "GetFont"))
				local color = safeCallMulti(region, "GetTextColor")
				if color then entry.textColor = WTH.Arr({ color[1], color[2], color[3], color[4] }, 4) end
				if type(text) == "string" and text ~= "" then
					local rPath = path .. "/" .. (regionName or ("region" .. i))
					texts[#texts + 1] = { path = rPath, name = WTH.Nullable(regionName), objectType = rType, text = text, shown = entry.shown }
				end
			elseif rType == "Texture" then
				entry.texture = WTH.Nullable(safeCall(region, "GetTexture"))
				entry.atlas = WTH.Nullable(safeCall(region, "GetAtlas"))
				entry.shown = WTH.Nullable(safeCall(region, "IsShown"))
			end
			rec.regions[#rec.regions + 1] = entry
		end
	end

	frames[#frames + 1] = rec

	local children = safeList(frame, "GetChildren")
	for i = 1, #children do
		local child = children[i]
		local childName = safeCall(child, "GetName")
		WTH.DumpFrame(child, path .. "/" .. tostring(childName or ("child" .. i)), depth + 1, seen, frames, texts)
	end
end

-------------------------------------------------------------------------------
-- event dispatch
-------------------------------------------------------------------------------

local handlers = {}
local eventFrame

local function onEvent(_, event, ...)
	local list = handlers[event]
	if not list then return end
	for i = 1, #list do
		local ok, err = pcall(list[i], event, ...)
		if not ok then
			WTH.AddError(event, err)
			if event == "PLAYER_LOGOUT" then break end
		end
	end
end

function WTH.RegisterEvent(event)
	if state.registered[event] then return true end
	if not eventFrame then return false end
	local ok = pcall(eventFrame.RegisterEvent, eventFrame, event)
	if ok then
		state.registered[event] = true
	else
		state.unavailableEvents[#state.unavailableEvents + 1] = event
	end
	return ok
end

function WTH.AddHandler(event, fn)
	handlers[event] = handlers[event] or {}
	handlers[event][#handlers[event] + 1] = fn
	WTH.RegisterEvent(event)
end

-------------------------------------------------------------------------------
-- lifecycle wiring
-------------------------------------------------------------------------------

local created = pcall(function()
	eventFrame = CreateFrame("Frame")
end)
if created and eventFrame then
	eventFrame:SetScript("OnEvent", onEvent)
	local okPump = pcall(function() pump = CreateFrame("Frame") end)
	if okPump and pump then
		pump.armed = false
		pumpOnUpdate = function(self, elapsed)
			self.elapsed = (self.elapsed or 0) + (elapsed or 0)
			if self.elapsed < FLUSH_INTERVAL then return end
			self.elapsed = 0
			self.armed = false
			self:SetScript("OnUpdate", nil)
			if state.dirty then WTH.Persist("throttled") end
		end
	else
		pump = nil
	end
else
	WTH.AddError("CreateFrame", "frame API unavailable - harness cannot record")
end

WTH.AddHandler("ADDON_LOADED", function(_, loadedAddon)
	if loadedAddon ~= ADDON_NAME then return end
	if type(WowTestHarnessDB) ~= "table" then WowTestHarnessDB = {} end
	WTH.Print("v" .. WTH.version .. " loaded (schema " .. WTH.schema .. "); watching=" .. tostring(state.config.watching))
end)

-- Runs before the module handlers registered later (insertion order).
WTH.AddHandler("PLAYER_LOGIN", function()
	WTH.InitSession()
end)

-- SavedVariables are written by the client right after PLAYER_LOGOUT.
WTH.AddHandler("PLAYER_LOGOUT", function()
	local ok, payload = WTH.Persist("PLAYER_LOGOUT")
	if not ok then WTH.AddError("PLAYER_LOGOUT", payload) end
end)

-------------------------------------------------------------------------------
-- /wth commands owned by Core
-------------------------------------------------------------------------------

WTH.RegisterCommand("dump", "print a summary and persist the JSON dump", function()
	local ok, payload = WTH.Persist("dump")
	if not ok then
		WTH.Print("persist FAILED: " .. tostring(payload))
		return
	end
	WTH.Print(string.format("persisted %d bytes (events=%d probes=%d errors=%d dropped=%d)",
		#payload, #state.events, #state.probes, #state.errors, state.dropped))
	if WTH.LFG and WTH.LFG.SummaryText and state.lastCapture then
		for _, line in ipairs(WTH.LFG.SummaryText(state.lastCapture)) do WTH.Print(line) end
	end
	WTH.Print("written on /reload or logout -> WTF/Account/<ACCOUNT>/SavedVariables/" .. ADDON_NAME .. ".lua")
end)

WTH.RegisterCommand("watch", "on|off - start/stop recording events", function(rest)
	local what = string.lower(rest or "")
	if what == "on" then
		state.config.watching = true
	elseif what == "off" then
		state.config.watching = false
	else
		WTH.Print("usage: /wth watch on|off (currently " .. tostring(state.config.watching) .. ")")
		return
	end
	if state.session then state.session.watching = state.config.watching end
	WTH.Persist("watch")
	WTH.Print("watching=" .. tostring(state.config.watching))
end)

WTH.RegisterCommand("clear", "forget everything recorded so far", function()
	state.events = {}
	state.probes = {}
	state.mailSamples = {}
	state.errors = {}
	state.seq = 0
	state.dropped = 0
	state.lastCapture = nil
	WTH.Persist("clear")
	WTH.Print("cleared (seq reset, journal emptied)")
end)

WTH.RegisterCommand("status", "configuration, counters and frame/event discovery", function()
	WTH.Print("watching=" .. tostring(state.config.watching) .. " schema=" .. WTH.schema .. " interface=" .. tostring(WTH.interface))
	local s = state.session or {}
	WTH.Print(string.format("character=%s realm=%s class=%s started=%s",
		WTH.ValueString(s.character), WTH.ValueString(s.realm), WTH.ValueString(s.class),
		WTH.ValueString(s.started and s.started.date)))
	WTH.Print(string.format("events=%d probes=%d errors=%d dropped=%d seq=%d",
		#state.events, #state.probes, #state.errors, state.dropped, state.seq))
	WTH.Print("last persist: " .. tostring(state.lastPersistBytes) .. " bytes at "
		.. WTH.ValueString(state.lastPersist and state.lastPersist.date))
	local reg, absent = {}, {}
	for name in pairs(state.registered) do reg[#reg + 1] = name end
	table.sort(reg)
	for i = 1, #state.unavailableEvents do absent[#absent + 1] = state.unavailableEvents[i] end
	WTH.Print("events registered: " .. table.concat(reg, ", "))
	if #absent > 0 then WTH.Print("events NOT in this client: " .. table.concat(absent, ", ")) end
	if WTH.LFG and WTH.LFG.StatusText then
		for _, line in ipairs(WTH.LFG.StatusText()) do WTH.Print(line) end
	end
end)
