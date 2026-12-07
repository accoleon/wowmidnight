-------------------------------------------------------------------------------
-- WowTestHarness / Modules/Screen.lua
--
-- The addon half of the pixel bridge (roadmap item 243): a static, ONE-row bar of 41 one-pixel
-- textures at the client window's top-left corner, whose colors are the state.  The loop the user
-- specified is (ids 25-30 are the selected-frame group: the frame's screen rect, IsEnabled and mouse
-- focus, so a driver can aim at a protected control and know whether it is clickable; ids 31-35 carry
-- the Mythic+ state, which no chat route can deliver during a keystone).
--
--     addon paints the matrix  ->  grim -g "0,0 41x1" -t ppm  ->  read-state.py  ->  JSON
--
-- so nothing here ever moves or resizes: the width is fixed and the origin is
-- (0,0), which is what lets the reader's crop be a constant.  A field this client
-- cannot supply is written as field id 0 (the decoder skips those) rather than
-- dropped, so the geometry never depends on the client's API surface.
--
-- The wire format - magic cells, header, checksum, and the affine convention
-- `value = raw * scale + offset` - is specified by tools/client-testing/read-state.py,
-- which is both the decoder and the reference encoder (`build_bar`).  FIELDS below
-- must stay in step with that file's table cell for cell; `read-state.py --selftest`
-- loads THIS file under a stubbed client and decodes what it paints, so a drift
-- between the two tables fails the test rather than the capture.
--
--   /wth bar              toggle the bar (default: on, 4 Hz)
--   /wth bar once         paint one frame now and print what it carried
--   /wth bar rate <sec>   set the refresh interval (0 = only on demand)
--   /wth bar info         geometry, sequence, and which fields this client lacks
--
-- Design rules (kept from Core.lua): plain Lua 5.1, no libraries, every client
-- API call pcall-guarded, and nothing is written to SavedVariables from here -
-- a missing API must not mark the document dirty or the client would write the
-- file every frame.
-------------------------------------------------------------------------------

local ADDON_NAME, WTH = ...

local Screen = {}
WTH.Screen = Screen

-- One row of 41 cells = 6 header + the 35 fields below.  Mirrors
-- read-state.py's BAR_CELLS/BAR_ORIGIN; the decoder checks the magic and the
-- declared field count, so a mismatch is reported as a bad bar, not as values.
Screen.cells = 41
Screen.origin = { 0, 0 }

local VERSION = 1
local MAGIC = { { 255, 0, 255 }, { 0, 255, 255 }, { 255, 255, 0 } }

-- id, name, offset, scale   ->   raw = round((value - offset) / scale)
-- The inverse of read-state.py's FIELDS table.  x/y carry the +17067 bias because
-- a cell is unsigned and the map spans +/-17067 yd; z is biased +2000 at 0.1 yd.
local FIELDS = {
	{  1, "health",            0,      1    },
	{  2, "health_max",        0,      1    },
	{  3, "power",             0,      1    },
	{  4, "power_max",         0,      1    },
	{  5, "x",            -17067,      1    },
	{  6, "y",            -17067,      1    },
	{  7, "z",             -2000,      0.1  },
	{  8, "facing",            0,      0.01 },
	{  9, "target_health",     0,      1    },
	{ 10, "target_health_max", 0,      1    },
	{ 11, "target_level",      0,      1    },
	{ 12, "aura_count",        0,      1    },
	{ 13, "aura_remaining",    0,      0.1  },
	{ 14, "cooldown_a",        0,      0.1  },
	{ 15, "cooldown_b",        0,      0.1  },
	{ 16, "cooldown_c",        0,      0.1  },
	{ 17, "cooldown_d",        0,      0.1  },
	{ 18, "bag_free",          0,      1    },
	{ 19, "bag_items",         0,      1    },
	{ 20, "lfg_state",         0,      1    },
	-- The LFG quartet (added for the 2026-10-01 ready-popup A/B, roadmap item 321): the popup's
	-- DRAWN role is the assertion - the bug drew "Damage" while the server sent 0x02/0x04 - and
	-- the other three say what this client was doing at that moment.  Ids 21-24 continue the table,
	-- so read-state.py's FIELDS must gain the same four.
	{ 21, "lfg_role_queued",   0,      1    },
	{ 22, "lfg_role_drawn",    0,      1    },
	{ 23, "lfg_seconds_left",  0,      1    },
	{ 24, "lfg_dungeon_id",    0,      1    },
	-- The selected-frame group (added for the 2026-10-06 mail hunt, roadmap item 347).  It answers the
	-- two questions a headless driver has to ask before it can *aim* at a protected control: where is the
	-- frame in the pixels `./client.sh move|click x y` takes, and is it enabled / under the cursor.  The
	-- frame is the one Modules/UIFrame.lua selects (`/wth ui mouse|select <name>`), which is why these
	-- six readers are a snapshot rather than six independent probes - Screen.Paint calls UIFrame.Sample()
	-- once per frame and they read it.  A frame with no geometry, no IsEnabled, or no readable UI->screen
	-- factor writes field id 0 here, never a 6.7%-out coordinate (`WTH.PixelRect` refuses that).
	{ 25, "ui_sel_x",          0,      1    },
	{ 26, "ui_sel_y",          0,      1    },
	{ 27, "ui_sel_w",          0,      1    },
	{ 28, "ui_sel_h",          0,      1    },
	{ 29, "ui_sel_enabled",    0,      1    },
	{ 30, "ui_sel_hover",      0,      1    },
	-- The Mythic+ state: during a running keystone the client is in chat messaging lockdown and no chat
	-- route reaches the server, so the bar carries it.  No run -> mplus_map is nil -> field id 0.
	{ 31, "mplus_map",         0,      1    },
	{ 32, "mplus_level",       0,      1    },
	{ 33, "mplus_deaths",      0,      1    },
	{ 34, "mplus_time_lost",   0,      1    },
	{ 35, "chat_lockdown",     0,      1    },
}
Screen.fields = FIELDS

-------------------------------------------------------------------------------
-- reading the client (defensive: absent API -> the field is simply unavailable)
-------------------------------------------------------------------------------

-- All returns of `name(...)`, positionally, or an empty table when the API is
-- missing or raised.  Core's WTH.Call records into the journal, which would make
-- the document dirty on every frame; this one is deliberately silent.
local function api(name, ...)
	local fn = WTH.ResolveGlobal(name)
	if type(fn) ~= "function" then return {} end
	local ok, t = pcall(function(...) return { fn(...) } end, ...)
	if ok and type(t) == "table" then return t end
	return {}
end

local function num(v)
	-- 12.1 marks some client values **secret**: comparing one raises ("attempt to compare local 'v'
	-- (a secret number value, while execution tainted by ...)") and the taint spreads, so no test
	-- here can be trusted to run - measured on a real client 2026-09-30 (slice `bar243`), where this
	-- line was what stopped `Paint()` before it wrote a single cell. Such a value is *unreadable*,
	-- and the only honest encoding is "unavailable" (field id 0) rather than a guess. `issecretvalue`
	-- is the client's own test (12.1); when it is absent this degrades to the plain checks, which is
	-- why the caller ALSO pcalls the whole normalisation (a secret boolean in a comparison, or the
	-- arithmetic below on a secret number, raises just as well).
	if type(v) ~= "number" then return nil end
	if issecretvalue and issecretvalue(v) then return nil end
	if v ~= v then return nil end
	return v
end

-- Read one field through its reader, treating *any* failure as "unavailable": the reader may
-- compare a secret value (`cooldown`'s `enable == false`, every branch of `lfgState`), and the
-- affine arithmetic below raises on a secret number too. One raising reader must cost that one
-- field, not the whole frame - Core.lua's own rule ("every API use is pcall-guarded ... degrades
-- into a recorded 'absent' entry"), applied where it matters most.
local function readField(name)
	local reader = Screen.Readers[name]
	local ok, v = pcall(function() return num(reader and reader() or nil) end)
	if not ok then return nil end
	return v
end

-- How many UI units one *screen pixel* is worth. The client's UI space is not the framebuffer:
-- measured on a real sway client 2026-09-30 (slice `bar243b`) `GetScreenWidth()` is 1365.333 for a
-- 1280-px framebuffer, i.e. one UI unit is 0.9375 px, so 26 one-unit cells covered 24.375 px - the
-- last cells fell off the frame and the rest were resampled. A cell must therefore be this many
-- units wide/tall to be exactly one pixel. The ratio comes from the client's own numbers; when the
-- physical size is unusable (that client reports height -1) the width alone answers, and equal
-- numbers mean the identity.
local function pixelStep()
	local sw = num(api("GetScreenWidth")[1]) or 0
	local pw = num(api("GetPhysicalScreenSize")[1]) or 0
	if sw > 0 and pw > 0 and sw ~= pw then return sw / pw end
	return 1
end

-- UnitPosition returns world yards in this client.  A normalized (0..1) pair - the
-- old GetPlayerMapPosition shape - is rejected rather than encoded as yards: the
-- two are indistinguishable once written into a cell, and a plausible wrong
-- position is worse than an absent one.
local function position()
	local x, y, z = num(api("UnitPosition", "player")[1]), num(api("UnitPosition", "player")[2]), num(api("UnitPosition", "player")[3])
	if x == nil or y == nil then return nil end
	if math.abs(x) < 2 and math.abs(y) < 2 then return nil end
	return x, y, z
end

-- count, and the seconds until the soonest expiry (nil when nothing is timed).
local function auras()
	local now = num(api("GetTime")[1])
	local count, soonest = 0, nil
	for i = 1, 40 do
		local d = api("C_UnitAuras.GetAuraDataByIndex", "player", i)[1]
		if type(d) ~= "table" then break end
		count = count + 1
		local exp = num(d.expirationTime)
		if exp and exp > 0 and now then
			local rem = exp - now
			if rem >= 0 and (soonest == nil or rem < soonest) then soonest = rem end
		end
	end
	return count, soonest
end

-- Remaining cooldown of action bar slot `slot`, in seconds, or nil when the slot
-- is empty/unusable.  GetActionCooldown returns (start, duration, enable).
local function cooldown(slot)
	local t = api("GetActionCooldown", slot)
	local start, duration, enable = num(t[1]), num(t[2]), t[3]
	if not start or not duration or duration <= 0 or enable == false then return nil end
	local now = num(api("GetTime")[1])
	if not now then return nil end
	local rem = start + duration - now
	if rem < 0 then rem = 0 end
	return rem
end

local function bags()
	local free, used = 0, 0
	for b = 0, 4 do
		local f = num(api("C_Container.GetContainerNumFreeSlots", b)[1])
		local slots = num(api("C_Container.GetContainerNumSlots", b)[1])
		if f then free = free + f end
		if f and slots then used = used + (slots - f) end
	end
	if free == 0 and used == 0 then return nil, nil end
	return free, used
end

-- 0 idle · 1 a dungeon-finder proposal is up · 2 queued/listed · 3 inside an instance.
-- The values are this module's reading of the APIs LFG.lua already proved exist in
-- 12.1 (GetLFGProposal / GetLFGMode / IsInInstance), not a client enum.
local function lfgState()
	if api("GetLFGProposal")[1] ~= nil then return 1 end
	local inst = api("IsInInstance")
	if inst[1] == true and inst[2] ~= "none" then return 3 end
	local mode = api("GetLFGMode", 1)[1]
	if type(mode) == "string" and mode ~= "" then return 2 end
	return 0
end

-- One value from the frame snapshot Modules/UIFrame.lua just took, or nil (field id 0) when the module
-- is not loaded - the offline encoder selftest loads this file alone, and a missing frame probe must
-- leave the geometry of the bar untouched rather than fail a paint.
local function frameSample(name)
	local UI = WTH.UIFrame
	if type(UI) ~= "table" or type(UI.sample) ~= "table" then return nil end
	return UI.sample[name]
end

local function activeRun()
	return num(api("C_ChallengeMode.GetActiveChallengeMapID")[1]) ~= nil
end

Screen.Readers = {
	health = function() return num(api("UnitHealth", "player")[1]) end,
	health_max = function() return num(api("UnitHealthMax", "player")[1]) end,
	power = function() return num(api("UnitPower", "player")[1]) end,
	power_max = function() return num(api("UnitPowerMax", "player")[1]) end,
	x = function() return (position()) end,
	y = function() local _, y = position() return y end,
	z = function() local _, _, z = position() return z end,
	facing = function() return num(api("GetPlayerFacing")[1]) end,
	target_health = function()
		if api("UnitExists", "target")[1] ~= true then return nil end
		return num(api("UnitHealth", "target")[1])
	end,
	target_health_max = function()
		if api("UnitExists", "target")[1] ~= true then return nil end
		return num(api("UnitHealthMax", "target")[1])
	end,
	target_level = function()
		if api("UnitExists", "target")[1] ~= true then return nil end
		return num(api("UnitLevel", "target")[1])
	end,
	aura_count = function() local c = auras() return c end,
	aura_remaining = function() local _, rem = auras() return rem end,
	cooldown_a = function() return cooldown(1) end,
	cooldown_b = function() return cooldown(2) end,
	cooldown_c = function() return cooldown(3) end,
	cooldown_d = function() return cooldown(4) end,
	bag_free = function() local f = bags() return f end,
	bag_items = function() local _, u = bags() return u end,
	lfg_state = function() return lfgState() end,
	lfg_role_queued = function()
		local t = api("GetLFGRoles")
		if t[1] == nil then return nil end
		if t[2] == true then return 1 end
		if t[3] == true then return 2 end
		if t[4] == true then return 4 end
		return 0
	end,
	lfg_role_drawn = function()
		local label = rawget(_G, "LFGDungeonReadyDialogRoleLabel")
		if type(label) ~= "table" or type(label.GetText) ~= "function" then return nil end
		local ok, txt = pcall(function() return label:GetText() end)
		if not ok or type(txt) ~= "string" or txt == "" then return nil end
		local lower = string.lower(txt)
		for i = 1, 3 do
			local key = ({ "TANK", "HEALER", "DAMAGER" })[i]
			local word = rawget(_G, key)
			if type(word) == "string" and word ~= "" and string.find(lower, string.lower(word), 1, true) then
				return i
			end
		end
		return nil
	end,
	lfg_seconds_left = function()
		if Screen.proposalShownAt == nil then return nil end
		local now = num(api("GetTime")[1])
		if not now then return nil end
		local rem = 40 - (now - Screen.proposalShownAt)
		if rem < 0 then rem = 0 end
		return rem
	end,
	lfg_dungeon_id = function() return num(api("GetPartyLFGID")[1]) end,
	-- The Mythic+ group: each value is a number or unavailable (nil, secret or absent API -> field id 0).
	-- The client keeps the last run's keystone level and death count after the run ends, so the three run
	-- values are unavailable whenever no challenge map is active.
	mplus_map = function() return num(api("C_ChallengeMode.GetActiveChallengeMapID")[1]) end,
	mplus_level = function() return activeRun() and num(api("C_ChallengeMode.GetActiveKeystoneInfo")[1]) or nil end,
	mplus_deaths = function() return activeRun() and num(api("C_ChallengeMode.GetDeathCount")[1]) or nil end,
	mplus_time_lost = function() return activeRun() and num(api("C_ChallengeMode.GetDeathCount")[2]) or nil end,
	chat_lockdown = function()
		local v = api("C_ChatInfo.InChatMessagingLockdown")[1]
		if type(v) ~= "boolean" then return nil end
		if issecretvalue and issecretvalue(v) then return nil end
		return v and 1 or 0
	end,
	-- The selected-frame group: one snapshot per paint (Screen.Paint calls UIFrame.Sample() below), so
	-- these six readers are lookups, not six rect computations.  Guarded by the module check because
	-- this file must also load under the offline encoder selftest, where UIFrame.lua is not loaded and
	-- the fields must simply come through as id 0.
	ui_sel_x = function() return frameSample("ui_sel_x") end,
	ui_sel_y = function() return frameSample("ui_sel_y") end,
	ui_sel_w = function() return frameSample("ui_sel_w") end,
	ui_sel_h = function() return frameSample("ui_sel_h") end,
	ui_sel_enabled = function() return frameSample("ui_sel_enabled") end,
	ui_sel_hover = function() return frameSample("ui_sel_hover") end,
}

-------------------------------------------------------------------------------
-- painting
-------------------------------------------------------------------------------

local bar, cells = nil, {}
Screen.seq = 0
Screen.proposalShownAt = nil
Screen.rate = 0.25

local function ensureBar()
	if bar then return bar end
	local ok, f = pcall(CreateFrame, "Frame", "WthStateBar", UIParent)
	if not ok or type(f) ~= "table" then return nil end
	bar = f
	-- The ready-popup countdown for lfg_seconds_left: LFG_PROPOSAL_SHOW opens a fixed 40 s window
	-- (BigWigs LFGTimer.lua and EllesmereUI both hard-code 40), so record the show time and count
	-- down from it.  OnEvent is independent of the OnUpdate paint pump set in Screen.SetEnabled.
	pcall(function()
		bar:RegisterEvent("LFG_PROPOSAL_SHOW")
		bar:SetScript("OnEvent", function() Screen.proposalShownAt = num(api("GetTime")[1]) end)
	end)
	f:SetPoint("TOPLEFT", UIParent, "TOPLEFT", Screen.origin[1], Screen.origin[2])
	local step = pixelStep()
	Screen.pixelStepUsed = step
	f:SetSize(Screen.cells * step, step)
	f:SetFrameStrata("TOOLTIP")
	f:SetFrameLevel(100)
	pcall(f.EnableMouse, f, false)
	-- The bar must be ONE SCREEN PIXEL per cell whatever the client's UI scale is:
	-- a scaled frame would blend neighbouring cells and the decoder would see colors
	-- that are not the painted ones (it reports that as a bad checksum, correctly).
	pcall(f.SetIgnoreParentScale, f, true)
	pcall(f.SetIgnoreParentAlpha, f, true)
	pcall(f.SetScale, f, 1)
	for i = 1, Screen.cells do
		local t = f:CreateTexture(nil, "ARTWORK")
		t:SetPoint("TOPLEFT", f, "TOPLEFT", (i - 1) * step, 0)
		t:SetSize(step, step)
		pcall(t.SetSnapToPixelGrid, t, false)
		pcall(t.SetTexelSnappingBias, t, 0)
		cells[i] = t
	end
	return bar
end

-- XOR of two bytes, spelled out instead of written with an operator, because this file has to load
-- under a *plain* lua5.1 for the cross-language test in read-state.py --selftest, and Lua 5.1 has no
-- bitwise operators (it ships the `bit` library, which the client has too - but a file that needs
-- `bit` cannot be run by that test).  Arithmetic on the two bytes is the portable spelling; the
-- offline cross-language test is the only thing that would notice the difference, and it fails hard
-- when the operators are used.
local function xor(a, b)
	local res, bit = 0, 1
	while a > 0 or b > 0 do
		local abit, bbit = a % 2, b % 2
		if abit ~= bbit then res = res + bit end
		a, b = math.floor(a / 2), math.floor(b / 2)
		bit = bit * 2
	end
	return res
end

-- Encode + paint one frame.  Returns the cell list and the names of the fields
-- this client could not supply (also kept in Screen.last* for /wth bar info).
function Screen.Paint()
	local f = ensureBar()
	if not f then return nil end
	-- The frame group (ids 25-30) is ONE probe per paint, not six: UIFrame.Sample() snapshots the
	-- selected frame's rect and state into its own table and the six readers above just read it.
	-- Guarded because this file also loads under the offline encoder selftest (no UIFrame there).
	if type(WTH.UIFrame) == "table" and type(WTH.UIFrame.Sample) == "function" then pcall(WTH.UIFrame.Sample) end
	local valueCells, unavailable = {}, {}
	for i = 1, #FIELDS do
		local id, name, offset, scale = FIELDS[i][1], FIELDS[i][2], FIELDS[i][3], FIELDS[i][4]
		local reader = Screen.Readers[name]
		local v = readField(name)
		if v == nil then
			valueCells[i] = { 0, 0, 0 } -- id 0: the decoder skips it, the geometry stays
			unavailable[#unavailable + 1] = name
		else
			local raw = math.floor((v - offset) / scale + 0.5)
			if raw < 0 then raw = 0 elseif raw > 65535 then raw = 65535 end
			valueCells[i] = { math.floor(raw / 256), raw % 256, id }
		end
	end
	Screen.seq = (Screen.seq + 1) % 65536
	local checksum = 0
	for i = 1, #valueCells do checksum = xor(checksum, xor(valueCells[i][1], valueCells[i][2])) end
	local list = { MAGIC[1], MAGIC[2], MAGIC[3],
	               { VERSION, #FIELDS, 0 },
	               { math.floor(Screen.seq / 256), Screen.seq % 256, 255 },
	               { checksum % 256, 0, 0 } }
	for i = 1, #valueCells do list[#list + 1] = valueCells[i] end
	for i = 1, #list do
		local c = list[i]
		if cells[i] then cells[i]:SetColorTexture(c[1] / 255, c[2] / 255, c[3] / 255, 1) end
	end
	Screen.lastCells, Screen.lastUnavailable = list, unavailable
	Screen.lastAt = num(api("GetTime")[1]) or 0
	return list
end

local acc = 0
local function pump(_, elapsed)
	if not Screen.enabled then return end
	acc = acc + (elapsed or 0)
	if Screen.rate <= 0 or acc < Screen.rate then return end
	acc = 0
	Screen.Paint()
end

function Screen.SetEnabled(on)
	Screen.enabled = on and true or false
	local f = on and ensureBar() or bar
	if not f then
		WTH.Print("the bar cannot be created in this client (no frame API)")
		return false
	end
	if Screen.enabled then
		f:Show()
		f:SetScript("OnUpdate", pump)
		Screen.Paint()
	else
		f:SetScript("OnUpdate", nil)
		f:Hide()
	end
	return true
end

function Screen.Info()
	local x, y = Screen.origin[1], Screen.origin[2]
	WTH.Print(string.format("bar: %s, %d cells at %d,%d, %.2fs, seq=%d",
		Screen.enabled and "on" or "off", Screen.cells, x, y, Screen.rate, Screen.seq))
	-- The geometry the cells are laid out on is the number that decides whether the capture can be
	-- pixel-exact: one UI unit is *not* one screen pixel on this client (measured 2026-09-30,
	-- slice bar243b: GetScreenWidth() 1365.333 for a 1280-px framebuffer, i.e. 0.9375 px per unit,
	-- which is why 26 one-unit cells covered only 24.375 px). Printed here so a single in-game
	-- command answers it, beside the client's own numbers.
	local sw, sh = num(api("GetScreenWidth")[1]), num(api("GetScreenHeight")[1])
	local phys = api("GetPhysicalScreenSize")
	WTH.Print(string.format("geometry: screen %.3fx%.3f, physical %sx%s, ui units per screen px = %.6f (cells are laid out on it)",
		sw or -1, sh or -1, tostring(num(phys[1])), tostring(num(phys[2])), Screen.pixelStepUsed or 1))
	local uiScale = api("GetCVar", "useUiScale")[1]
	local uiValue = api("GetCVar", "uiScale")[1]
	WTH.Print("client ui scale cvar: useUiScale=" .. tostring(uiScale) .. " uiScale=" .. tostring(uiValue)
		.. " (the bar ignores it: ignoreParentScale + scale 1)")
	if Screen.lastUnavailable and #Screen.lastUnavailable > 0 then
		WTH.Print("unavailable on this client: " .. table.concat(Screen.lastUnavailable, ", "))
	else
		WTH.Print("unavailable on this client: none of the " .. #FIELDS .. " fields")
	end
	WTH.Print("read it with: ./client.sh <slice> read")
end

WTH.RegisterCommand("bar", "on|off|once|rate <sec>|info - the encoded state bar (item 243)", function(rest)
	local what, arg = string.match(rest or "", "^%s*(%S*)%s*(.-)%s*$")
	local a = string.lower(what or "")
	if a == "" or a == "toggle" then
		Screen.SetEnabled(not Screen.enabled)
		WTH.Print("bar " .. (Screen.enabled and "on" or "off"))
	elseif a == "on" then
		Screen.SetEnabled(true)
		WTH.Print("bar on")
	elseif a == "off" then
		Screen.SetEnabled(false)
		WTH.Print("bar off")
	elseif a == "once" then
		local list = Screen.Paint()
		if not list then WTH.Print("no frame API - cannot paint") return end
		local hex = {}
		for i = 1, #list do
			hex[#hex + 1] = string.format("%02x%02x%02x", list[i][1], list[i][2], list[i][3])
		end
		WTH.Print("painted " .. #list .. " cells: " .. table.concat(hex, " "))
		if Screen.lastUnavailable and #Screen.lastUnavailable > 0 then
			WTH.Print("unavailable: " .. table.concat(Screen.lastUnavailable, ", "))
		end
	elseif a == "rate" then
		local secs = tonumber(arg)
		if not secs or secs < 0 then WTH.Print("usage: /wth bar rate <seconds>") return end
		Screen.rate = secs
		WTH.Print(string.format("bar rate %.2fs", secs))
	elseif a == "info" then
		Screen.Info()
	else
		WTH.Print("usage: /wth bar on|off|once|rate <sec>|info")
	end
end)

-- Enabled from load, like the event recorder: an unattended slice should be readable
-- without anyone typing a slash command first.  Nothing is painted before the client's
-- frame API exists, and the bar is a TOOLTIP-strata overlay that ignores the mouse.
Screen.enabled = false
WTH.AddHandler("PLAYER_LOGIN", function()
	Screen.SetEnabled(true)
end)
