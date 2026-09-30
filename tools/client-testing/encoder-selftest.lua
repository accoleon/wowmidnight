--! tools/client-testing/encoder-selftest.lua
--
-- Run the addon's Modules/Screen.lua against a stubbed client API and write the bar it
-- paints as a P6 PPM on stdout.  `read-state.py --selftest` pipes this through the
-- decoder: the wire format is written by two languages, so the Python half's own
-- `build_bar` cannot prove the Lua half agrees with it (that is the drift this file
-- exists to catch - the addon's FIELDS table and the decoder's are separate literals).
--
--     lua5.1 tools/client-testing/encoder-selftest.lua | python3 tools/client-testing/read-state.py
--
-- The stub's values are the fixed vector read-state.py's LUA_EXPECTED asserts, including
-- two deliberate holes: an empty action slot and a slot whose cooldown has just expired
-- (the first must come through as field id 0 - skipped, geometry unchanged - and the
-- second as a real zero).

local function dirname(p)
	return (tostring(p or ""):match("^(.*)/[^/]*$")) or "."
end

local HERE = dirname(arg and arg[0] or ".")
local ENCODER = HERE .. "/addons/WowTestHarness/Modules/Screen.lua"

-- ---------------- the values the encoder must read --------------------------
local V = {
	health = 4321, health_max = 5000, power = 1234, power_max = 2000,
	x = 56.68, y = -100.4, z = -19.2691, facing = 1.5,
	target_health = 999, target_health_max = 1000, target_level = 80,
	aura_count = 2, aura_remaining = 3.5,
	cooldown_a = 12.0, cooldown_c = 1.5,
	bag_free = 41, bag_items = 59,
}
-- 12.1 *secret* values: comparing or doing arithmetic on one raises and taints the caller
-- ("attempt to compare local 'v' (a secret number value)"), which is what stopped the encoder on
-- its first field on a real client (2026-09-30). A secret value is unreadable, so the encoder must
-- encode it as "unavailable" (field id 0) instead of touching it - and the stub marks one field
-- that way so the guard cannot regress silently: with the guard missing the field arrives as a real
-- (clamped) number and the decode no longer matches LUA_EXPECTED.
local SECRET = 424242
_G.issecretvalue = function(v) return v == SECRET end

local NOW = 1000.0

-- ---------------- the client stub -------------------------------------------
local frames = {}

local function newTexture()
	local t = {}
	t.SetPoint = function() end
	t.SetSize = function() end
	t.SetSnapToPixelGrid = function() end
	t.SetTexelSnappingBias = function() end
	t.SetColorTexture = function(self, r, g, b, a) self.rgb = { r, g, b, a } end
	return t
end

local function newFrame()
	local f = {}
	f.textures = {}
	f.SetPoint = function() end
	f.SetSize = function() end
	f.SetFrameStrata = function() end
	f.SetFrameLevel = function() end
	f.EnableMouse = function() end
	f.SetIgnoreParentScale = function() end
	f.SetIgnoreParentAlpha = function() end
	f.SetScale = function() end
	f.Show = function() end
	f.Hide = function() end
	f.SetScript = function() end
	f.CreateTexture = function(self)
		local t = newTexture()
		self.textures[#self.textures + 1] = t
		return t
	end
	frames[#frames + 1] = f
	return f
end

_G.UIParent = newFrame()
_G.CreateFrame = function() return newFrame() end
_G.GetTime = function() return NOW end
_G.UnitHealth = function(unit)
	if unit == "player" then return V.health end
	if unit == "target" then return V.target_health end
end
_G.UnitHealthMax = function(unit)
	if unit == "player" then return V.health_max end
	if unit == "target" then return V.target_health_max end
end
_G.UnitPower = function() return V.power end
_G.UnitPowerMax = function() return V.power_max end
_G.UnitExists = function(unit) return unit == "target" end
_G.UnitLevel = function() return SECRET end   -- a value 12.1 marks secret: unreadable, so field id 0
_G.UnitPosition = function() return V.x, V.y, V.z end
_G.GetPlayerFacing = function() return V.facing end
_G.GetCVar = function(key)
	if key == "useUiScale" then return "1" end
	if key == "uiScale" then return "1" end
	return "0"
end
_G.C_UnitAuras = {
	GetAuraDataByIndex = function(_, index)
		if index == 1 then return { expirationTime = NOW + 12.0 } end
		if index == 2 then return { expirationTime = NOW + V.aura_remaining } end
		return nil
	end,
}
-- slot 1: 12.0 s left · slot 2: just expired (a real 0.0, not an absent field) ·
-- slot 3: 1.5 s left · slot 4: empty, so the field must arrive as id 0
_G.GetActionCooldown = function(slot)
	if slot == 1 then return NOW, 12.0, true end
	if slot == 2 then return NOW - 10.0, 1.0, true end
	if slot == 3 then return NOW, 1.5, true end
	return 0, 0, false
end
_G.C_Container = {
	GetContainerNumFreeSlots = function(bag) if bag == 0 then return V.bag_free, 0 end return nil end,
	GetContainerNumSlots = function(bag) if bag == 0 then return V.bag_free + V.bag_items end return nil end,
}
-- no proposal, not in an instance, no queue mode -> lfg_state = 0
_G.GetLFGProposal = function() return nil end
_G.GetLFGMode = function() return nil end
_G.IsInInstance = function() return false, "none" end

-- ---------------- the harness Core.lua provides -------------------------------
local WTH = {}
WTH.commands = {}
WTH.handlers = {}
WTH.Print = function(msg) io.stderr:write("[WTH] " .. tostring(msg) .. "\n") end
WTH.RegisterCommand = function(name, _help, fn) WTH.commands[name] = fn end
WTH.AddHandler = function(event, fn)
	WTH.handlers[event] = WTH.handlers[event] or {}
	WTH.handlers[event][#WTH.handlers[event] + 1] = fn
end
function WTH.ResolveGlobal(name)
	if type(name) ~= "string" then return nil end
	local cur = _G
	for part in name:gmatch("[^%.]+") do
		if type(cur) ~= "table" then return nil end
		cur = cur[part]
	end
	return cur
end
_G.WowTestHarness = WTH

local chunk = assert(loadfile(ENCODER), "cannot load " .. ENCODER)
chunk("WowTestHarness", WTH)

-- A reader that *raises*: the shape a secret-value comparison has inside a reader (or the affine
-- arithmetic on a secret number, which raises just as well). One raising field must cost that field
-- only - before the pcall in `readField` it aborted the whole frame, which is what a real client
-- measured on 2026-09-30. `issecretvalue` above covers the number-of-a-known-shape case; this
-- covers the general one.
WTH.Screen.Readers.facing = function() error("emulated secret-value comparison") end

-- A module the .toc does not list never loads in a real client, and the failure looks like a bug in
-- the module (no bar, no textures) rather than a missing manifest line - this file loads Screen.lua
-- by path, so it is the one place that would otherwise not notice. Check the whole manifest.
do
	local toc = HERE .. "/addons/WowTestHarness/WowTestHarness.toc"
	local listed, order = {}, {}
	for line in io.lines(toc) do
		line = line:gsub("%s+$", "")
		if line ~= "" and not line:match("^##") then
			listed[line] = true
			order[#order + 1] = line
		end
	end
	local missing = {}
	local function scan(dir, prefix)
		local pipe = io.popen("ls -1 '" .. dir .. "' 2>/dev/null")
		if not pipe then return end
		for entry in pipe:lines() do
			if entry:match("%.lua$") then
				local rel = prefix .. entry
				if not listed[rel] then missing[#missing + 1] = rel end
			end
		end
		pipe:close()
	end
	scan(HERE .. "/addons/WowTestHarness", "")
	scan(HERE .. "/addons/WowTestHarness/Modules", "Modules/")
	if #missing > 0 then
		io.stderr:write("the .toc does not list: " .. table.concat(missing, ", ") .. "\n")
		io.stderr:write("  listed: " .. table.concat(order, ", ") .. "\n")
		os.exit(1)
	end
end

-- PLAYER_LOGIN is what enables the bar in the real client, so drive the same path.
for _, fn in ipairs(WTH.handlers["PLAYER_LOGIN"] or {}) do
	local ok, err = pcall(fn)
	if not ok then io.stderr:write("PLAYER_LOGIN handler failed: " .. tostring(err) .. "\n") end
end

-- The bar is the frame that got textures (UIParent is created by the stub too, and has none).
local bar, most = nil, -1
for _, f in ipairs(frames) do
	if #f.textures > most then bar, most = f, #f.textures end
end
local cells = bar and bar.textures or {}
if #cells == 0 then
	io.stderr:write("the addon painted nothing (no frame/texture was created)\n")
	os.exit(1)
end

local bytes = {}
for i = 1, #cells do
	local c = cells[i].rgb
	if not c then
		io.stderr:write("cell " .. i .. " was never painted\n")
		os.exit(1)
	end
	bytes[#bytes + 1] = string.char(
		math.floor(c[1] * 255 + 0.5), math.floor(c[2] * 255 + 0.5), math.floor(c[3] * 255 + 0.5))
end

io.write(string.format("P6\n%d 1\n255\n", #bytes))
io.write(table.concat(bytes))
