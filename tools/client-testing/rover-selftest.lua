-- rover-selftest.lua - Modules/Rover.lua (item 686) against the REAL Core.lua + RPC.lua and a stub client
-- with a fake LibRover.
--
--   run: lua5.1 tools/client-testing/rover-selftest.lua
--
-- Checks: (a) during a job every docs/librover-port.md section 4a API answers from the case profile and,
-- after done / error / a thrown error, every original is restored (identity) with taxi .known back;
-- (b) route -> running, rpoll -> running then done once the fake Lib's OnUpdate calls the handler;
-- (c) a faction mismatch is refused and runs no search; (d) the encoded route equals the harness
-- API.encode_route output (tools/librover-harness/lua/stubs.lua, extracted unchanged) apart from
-- oracle; (e) the timeout reaches state:"error", err:"timeout". The verbs run through RPC.lua's own
-- CHAT_MSG_ADDON handler and the chunked WTHR reply, so the wire path is the shipped one.

local ADDON = "tools/client-testing/addons/WowTestHarness/"
local STUBS = "tools/librover-harness/lua/stubs.lua"

local asserts, fails = 0, 0
local function check(ok, what, detail)
	asserts = asserts + 1
	if ok then
		print("ok   " .. what)
	else
		fails = fails + 1
		print("FAIL " .. what .. (detail and ("\n     " .. tostring(detail)) or ""))
	end
end

local function deepEq(a, b, path)
	path = path or "$"
	if type(a) ~= type(b) then return false, path .. ": " .. type(a) .. " vs " .. type(b) end
	if type(a) ~= "table" then
		if a ~= b then return false, path .. ": " .. tostring(a) .. " vs " .. tostring(b) end
		return true
	end
	for k, v in pairs(a) do
		local ok, why = deepEq(v, b[k], path .. "." .. tostring(k))
		if not ok then return false, why end
	end
	for k in pairs(b) do
		if a[k] == nil then return false, path .. "." .. tostring(k) .. ": missing" end
	end
	return true
end

-- a minimal JSON decoder for the replies ------------------------------------------------------------
local function jdecode(s)
	local i = 1
	local function ws() i = s:find("%S", i) or #s + 1 end
	local value
	local function str()
		local j, out = i + 1, {}
		while true do
			local c = s:sub(j, j)
			if c == '"' then i = j + 1 return table.concat(out) end
			if c == "\\" then
				local n = s:sub(j + 1, j + 1)
				local map = { n = "\n", t = "\t", r = "\r", b = "\b", f = "\f" }
				if n == "u" then out[#out + 1] = string.char(tonumber(s:sub(j + 2, j + 5), 16)) j = j + 6
				else out[#out + 1] = map[n] or n j = j + 2 end
			else out[#out + 1] = c j = j + 1 end
		end
	end
	function value()
		ws()
		local c = s:sub(i, i)
		if c == "{" then
			local t = {}
			i = i + 1 ws()
			if s:sub(i, i) == "}" then i = i + 1 return t end
			while true do
				ws() local k = str() ws() i = i + 1 t[k] = value() ws()
				local d = s:sub(i, i) i = i + 1
				if d == "}" then return t end
			end
		elseif c == "[" then
			local t = {}
			i = i + 1 ws()
			if s:sub(i, i) == "]" then i = i + 1 return t end
			while true do
				t[#t + 1] = value() ws()
				local d = s:sub(i, i) i = i + 1
				if d == "]" then return t end
			end
		elseif c == '"' then return str()
		elseif s:sub(i, i + 3) == "true" then i = i + 4 return true
		elseif s:sub(i, i + 4) == "false" then i = i + 5 return false
		elseif s:sub(i, i + 3) == "null" then i = i + 4 return nil
		else
			local num = s:match("^-?[%d%.eE+-]+", i)
			i = i + #num
			return tonumber(num)
		end
	end
	return value()
end

-- the stub client ------------------------------------------------------------------------------------
local clock = 1000
local timers, sent = {}, {}
local handlers = {}

_G.SlashCmdList = {}
_G.GetTime = function() return clock end
_G.CreateVector2D = function(x, y) return { x = x, y = y } end
_G.UnitName = function() return "Dummy" end
_G.GetBuildInfo = function() return "12.1.5", "70448" end
_G.C_Timer = { After = function(d, fn) timers[#timers + 1] = { d = d, fn = fn } end }
_G.C_ChatInfo = {
	RegisterAddonMessagePrefix = function() end,
	SendAddonMessage = function(prefix, text) sent[#sent + 1] = text return true end,
}

-- fake geometry: ui 1 = map 0, ui 2 = map 870, ui 3 = map 1 (a dungeon, mapType 4); 20000-yard squares
local UIOF = { [0] = 1, [870] = 2, [1] = 3 }
local MAPOF = { [1] = 0, [2] = 870, [3] = 1 }
_G.Enum = { UIMapType = { Continent = 2 } }
_G.C_Map = {
	-- the client's vector is TC order (x = TC x, y = TC y; item 687 run 5); u runs with TC x, v with TC y
	GetMapPosFromWorldPos = function(map, vec, ui)
		local tcx, tcy = vec.x, vec.y
		if ui == 5 then return 5, { x = (tcx + 9000) / 2000, y = (tcy - 0) / 2000 } end   -- section (k)'s child zone
		return UIOF[map], { x = (tcx + 10000) / 20000, y = (tcy + 10000) / 20000 }
	end,
	GetMapInfoAtPosition = function() return nil end,   -- no child: worldToUi keeps the continent answer
	GetWorldPosFromMapPos = function(ui, vec)
		return MAPOF[ui], { x = vec.x * 20000 - 10000, y = vec.y * 20000 - 10000 }
	end,
	GetMapInfo = function(ui) return { mapID = ui, mapType = ui == 3 and 4 or 3 } end,
	GetPlayerMapPosition = function() return { x = 0.99, y = 0.99 } end,
	GetBestMapForUnit = function() return 77 end,
}

-- the originals: distinct sentinels, so an identity check means something
local function orig(name) return function() return "original " .. name end end
_G.UnitLevel, _G.UnitFactionGroup, _G.UnitRace, _G.UnitClass = orig("lvl"), function() return "Alliance" end, orig("race"), orig("class")
_G.IsSpellKnown, _G.PlayerHasToy, _G.IsQuestFlaggedCompleted = orig("spell"), orig("toy"), orig("qf")
_G.GetSpellCooldown, _G.GetBindLocation, _G.UnitBuff = orig("scd"), orig("bind"), orig("buff")
_G.UnitPosition, _G.GetPlayerMapPosition, _G.GetCurrentPlayerPosition = orig("upos"), orig("gpmp"), orig("gcpp")
_G.UnitOnTaxi, _G.IsFlying, _G.IsSwimming, _G.IsSubmerged, _G.IsIndoors = orig("taxi"), orig("fly"), orig("swim"), orig("sub"), orig("indoors")
_G.GetUnitSpeed, _G.HasFlyingMount, _G.GetServerTime = orig("speed"), orig("hfm"), orig("gst")
_G.GetZoneText, _G.GetRealZoneText, _G.GetSubZoneText, _G.GetMinimapZoneText = orig("zone"), orig("realzone"), orig("subzone"), orig("minizone")
_G.C_Item = { GetItemCount = orig("cnt"), IsUsableItem = orig("usable") }
_G.C_QuestLog = { IsQuestFlaggedCompleted = orig("cqf"), IsOnQuest = orig("ioq") }
_G.C_Spell = { GetSpellCooldown = orig("cscd") }
_G.C_Container = { GetItemCooldown = orig("icd") }
_G.C_UnitAuras = { GetPlayerAuraBySpellID = orig("aura") }
_G.C_DateAndTime = { GetCurrentCalendarTime = orig("cal") }
_G.C_Calendar = { GetNumDayEvents = orig("nde"), GetDayEvent = orig("gde") }

local Lib = {
	ready = true,
	cfg = { use_hearth = "orig-hearth", other = "orig-other" },
	nodes = {
		taxi = {
			{ name = "Stormwind", taxinodeID = 2, known = false },
			{ name = "Elsewhere", taxinodeID = 99 },          -- known stays nil
			{ name = "Orgrimmar", taxinodeID = 23, known = true },
		},
		inn = { { name = "Trade District Inn", m = 1, x = 0.5, y = 0.5 } },
	},
	searches = 0,
}
function Lib:GetCFG(f) return self.cfg[f] end
function Lib:GetPlayerPosition() return 0.12, 0.34, 55 end
function Lib:Abort() self.aborted = (self.aborted or 0) + 1 self.calculating = false end
function Lib:FindPath(am, ax, ay, bm, bx, by, handler, extra, force_new, quiet)
	self.searches = self.searches + 1
	if self.throw then error("boom in FindPath", 0) end
	self.lastArgs = { am, ax, ay, bm, bx, by, force_new, quiet }
	self.handler = handler
	self.calculating = true
end
local FIXTURE
function Lib:OnUpdate()
	if not self.calculating then return end
	self.calculating = false
	local h = self.handler
	if self.mode then FIXTURE[2].link = { mode = self.mode } end
	h("success", FIXTURE)
end
local ZGV = {
	LibRover = Lib,
	GetPlayerPreciseLevel = orig("zlvl"),
	InPhase = orig("phase"),
	RaceClassMatch = orig("rcm"),
	WorldEventIDs = { [100] = "LOVE IS IN THE AIR" },
	Parser = { ConditionEnv = { hasbuff = orig("hb"), questactive = orig("qa"), haveq = orig("hq") } },
}
_G.ZygorGuidesViewer = ZGV

-- load the shipped addon files ---------------------------------------------------------------------------
local WTH = {
	Print = function() end,
	RegisterCommand = function() end,
	AddHandler = function(ev, fn) handlers[ev] = fn end,
	Call = function() return { ok = false, error = "not present" } end,
	AddUnavailableApi = function() end,
}
for _, f in ipairs({ "Core.lua", "Modules/RPC.lua", "Modules/Rover.lua" }) do
	local chunk = assert(loadfile(ADDON .. f), "cannot load " .. f)
	chunk("WowTestHarness", WTH)
	if f == "Core.lua" then -- Core installs the real dispatcher; the modules' handlers are captured here instead
		WTH.AddHandler = function(ev, fn) handlers[ev] = fn end
	end
end
local Rover = assert(WTH.Rover, "Rover.lua did not publish WTH.Rover")

-- the wire: a request through the shipped CHAT_MSG_ADDON handler, the chunked reply back -------------------
local reqId = 0
local function pump()
	for _ = 1, 50 do
		local run = {}
		for i = #timers, 1, -1 do if timers[i].d < 5 then run[#run + 1] = table.remove(timers, i) end end
		if #run == 0 then return end
		for _, t in ipairs(run) do t.fn() end
	end
end
local function rpc(verb, payload)
	reqId = reqId + 1
	sent = {}
	handlers.CHAT_MSG_ADDON(nil, "WTHQ", reqId .. "\t" .. verb .. "\t" .. (payload or ""), "WHISPER", "Dummy")
	pump()
	local parts, total = {}, nil
	for _, m in ipairs(sent) do
		local id, seq, tot, piece = m:match("^(%d+)\t(%d+)/(%d+)\t(.*)$")
		assert(id == tostring(reqId), "reply for another request: " .. m)
		parts[tonumber(seq)] = piece
		total = tonumber(tot)
	end
	assert(total and #parts == total, "incomplete reply for " .. verb)
	local body = table.concat(parts)
	return body:sub(1, 1) == "1", jdecode(body:sub(2)), #body
end

-- the case ---------------------------------------------------------------------------------------------
local function newCase(over)
	local c = {
		id = "t-01",
		start = { map = 870, x = 1709.9, y = -1608.7, z = 200.0 },
		dest = { map = 0, x = -8343.3, y = 871.5, z = 95.0 },
		player = {
			level = 70, faction = "Alliance", race = "Human", class = "Warrior",
			known_spells = { 3561 }, items = { ["6948"] = 1, ["64488"] = 2 },
			completed_quests = { 67030 }, active_quests = { 100 }, known_taxi_nodes = { 2 },
			cooldowns = { ["6948"] = 120, ["3561"] = 0 }, bind = { map = 0, x = -8842.1, y = 626.0, z = 94.1 },
			auras = { 8326 },
		},
		world = { active_events = { "Love is in the Air" }, phases = { "Gala" }, time_utc = "2026-10-17T12:00:00Z" },
		config = { use_hearth = false, use_taxi = true, pathfinding_comfort = 0 },
		pricing = "librover",
		zones = { zone = "Stormwind City", realzone = "Stormwind City", subzone = "Trade District", minizone = "Trade District" },
	}
	for k, v in pairs(over or {}) do c[k] = v end
	return c
end
_G.WowTestHarnessRover = { set = "selftest", cases = {
	["t-01"] = newCase(),
	["t-horde"] = newCase({ id = "t-horde", player = (function() local p = newCase().player p.faction = "Horde" return p end)() }),
} }

-- every patched target, to compare identities before / during / after
local TARGETS = {
	{ _G, "UnitLevel" }, { _G, "UnitFactionGroup" }, { _G, "UnitRace" }, { _G, "UnitClass" }, { _G, "IsSpellKnown" },
	{ _G, "PlayerHasToy" }, { _G, "IsQuestFlaggedCompleted" }, { _G, "GetSpellCooldown" }, { _G, "GetBindLocation" },
	{ _G, "UnitBuff" }, { _G, "UnitPosition" }, { _G, "GetPlayerMapPosition" }, { _G, "GetCurrentPlayerPosition" },
	{ _G, "UnitOnTaxi" }, { _G, "IsFlying" }, { _G, "IsSwimming" }, { _G, "IsSubmerged" }, { _G, "IsIndoors" },
	{ _G, "GetUnitSpeed" }, { _G, "HasFlyingMount" }, { _G, "GetServerTime" },
	{ _G, "GetZoneText" }, { _G, "GetRealZoneText" }, { _G, "GetSubZoneText" }, { _G, "GetMinimapZoneText" },
	{ C_Item, "GetItemCount" }, { C_Item, "IsUsableItem" }, { C_QuestLog, "IsQuestFlaggedCompleted" }, { C_QuestLog, "IsOnQuest" },
	{ C_Spell, "GetSpellCooldown" }, { C_Container, "GetItemCooldown" }, { C_UnitAuras, "GetPlayerAuraBySpellID" },
	{ C_Map, "GetPlayerMapPosition" }, { C_Map, "GetBestMapForUnit" },
	{ C_DateAndTime, "GetCurrentCalendarTime" }, { C_Calendar, "GetNumDayEvents" }, { C_Calendar, "GetDayEvent" },
	{ Lib, "GetPlayerPosition" }, { Lib, "GetCFG" }, { ZGV, "GetPlayerPreciseLevel" }, { ZGV, "InPhase" }, { ZGV, "RaceClassMatch" },
	{ ZGV.Parser.ConditionEnv, "hasbuff" }, { ZGV.Parser.ConditionEnv, "questactive" }, { ZGV.Parser.ConditionEnv, "haveq" },
}
local function snapshot()
	local s = {}
	for i, t in ipairs(TARGETS) do s[i] = t[1][t[2]] end
	return s
end
local function sameIdentity(a, b)
	for i = 1, #TARGETS do if a[i] ~= b[i] then return false, TARGETS[i][2] end end
	return true
end
local function taxiKnown() return { Lib.nodes.taxi[1].known, Lib.nodes.taxi[2].known, Lib.nodes.taxi[3].known } end

local before, knownBefore = snapshot(), taxiKnown()

-- fixture for the encoder: start -> walk (ui 2) -> instance portal (ui 3) -> instance walk (ui 3) -> exit (ui 1) -> dest
FIXTURE = {
	{ m = 2, x = 0.5, y = 0.5, cost = 0, text = "Start" },
	{ m = 2, x = 0.6, y = 0.4, cost = 30, text = "|cff00ff00Walk|r to the gate", link = { mode = "walk" } },
	{ m = 3, x = 0.1, y = 0.2, cost = 50, text = "Enter the tram", link = { mode = "tram" } },
	{ m = 3, x = 0.9, y = 0.8, cost = 90, text = "Ride", link = { mode = "walk" } },
	{ m = 1, x = 0.3, y = 0.7, cost = 100, text = "Exit\nhere", link = { mode = "portal" } },
	{ m = 1, x = 0.31, y = 0.71, cost = 130, text = "Arrive", link = { mode = "walk" } },
}

-- (b) route -> running; rpoll -> running; the Lib's OnUpdate -> done ---------------------------------------
do
	local ok, r = rpc("rcases")
	check(ok and r.count == 2 and r.set == "selftest" and r.faction == "A", "rcases: count, set name and this character's faction", r.count)
	local sv = _G.WowTestHarnessRover
	ok, r = rpc("route", "t-01")
	check(ok and r.state == "running" and r.job == "1", "route returns {job, state:running} at once", r.state)
	check(Lib.searches == 1 and Lib.lastArgs[1] == 0 and Lib.lastArgs[7] == true and Lib.lastArgs[8] == true,
		"FindPath(0,..., force_new, quiet) was called once with the player-position sentinel")
	local ui, upos = C_Map.GetMapPosFromWorldPos(0, CreateVector2D(-8343.3, 871.5))
	local u, v = upos.x, upos.y
	check(Lib.lastArgs[4] == ui and math.abs(Lib.lastArgs[5] - u) < 1e-9 and math.abs(Lib.lastArgs[6] - v) < 1e-9,
		"the destination is the case's dest through C_Map.GetMapPosFromWorldPos")

	-- (a) during the job: every section-4a API answers from the profile
	local during = snapshot()
	local changed = 0
	for i = 1, #TARGETS do if during[i] ~= before[i] then changed = changed + 1 end end
	check(changed == #TARGETS, "all " .. #TARGETS .. " 4a targets are replaced during the job", changed)
	check(UnitLevel() == 70 and ZGV:GetPlayerPreciseLevel() == 70, "level: UnitLevel and GetPlayerPreciseLevel")
	check(select(1, UnitRace()) == "Human" and select(1, UnitClass()) == "Warrior" and select(2, UnitClass()) == "WARRIOR", "race and class")
	check(UnitFactionGroup("player") == "Alliance", "faction")
	check(IsSpellKnown(3561) == true and IsSpellKnown(1) == false, "known spells")
	check(C_Item.GetItemCount(6948) == 1 and C_Item.GetItemCount(5) == 0 and C_Item.IsUsableItem(6948) == true and C_Item.IsUsableItem(5) == false
		and PlayerHasToy(64488) == true and PlayerHasToy(5) == false, "items and toys")
	check(C_QuestLog.IsQuestFlaggedCompleted(67030) == true and IsQuestFlaggedCompleted(67030) == true and IsQuestFlaggedCompleted(1) == false
		and C_QuestLog.IsOnQuest(100) == true and C_QuestLog.IsOnQuest(101) == false, "completed and active quests")
	check(ZGV.Parser.ConditionEnv.questactive(100) == true and ZGV.Parser.ConditionEnv.haveq(7, 100) == true and ZGV.Parser.ConditionEnv.haveq(7) == false,
		"questactive / haveq conditions")
	local st, du = GetSpellCooldown(3561)
	local c2 = C_Spell.GetSpellCooldown(6948)
	local ist, idu = C_Container.GetItemCooldown(6948)
	check(du == 0 and c2.duration == 120 and c2.startTime == clock and idu == 120 and ist == clock, "cooldowns: spell, C_Spell, item")
	check(GetBindLocation() == "Trade District Inn", "bind (nearest inn on the bind's map)", GetBindLocation())
	check(C_UnitAuras.GetPlayerAuraBySpellID(8326) ~= nil and C_UnitAuras.GetPlayerAuraBySpellID(1) == nil and ZGV.Parser.ConditionEnv.hasbuff(8326) == true
		and ZGV.Parser.ConditionEnv.hasbuff(1) == false, "auras")
	local px, py, pz, pm = UnitPosition("player")
	local gu, gv, gm = Lib:GetPlayerPosition()
	local pos = C_Map.GetPlayerMapPosition(2, "player")
	local mu, mv = GetPlayerMapPosition("player")
	local eui, eu, ev = C_Map.GetMapPosFromWorldPos(870, CreateVector2D(1709.9, -1608.7)) -- the start
	check(px == 1709.9 and py == -1608.7 and pz == 200.0 and pm == 870, "UnitPosition = start (TC order)")
	check(gm == eui and gu == eu.x and gv == eu.y and pos.x == eu.x and pos.y == eu.y and mu == eu.x and mv == eu.y
		and C_Map.GetBestMapForUnit("player") == eui, "all five position APIs plus Lib:GetPlayerPosition = start in UiMap terms")
	check(GetZoneText() == "Stormwind City" and GetRealZoneText() == "Stormwind City" and GetSubZoneText() == "Trade District"
		and GetMinimapZoneText() == "Trade District", "zone texts: the case's zones sidecar, not the real character's")
	local zok, zr = rpc("rzone")
	check(not zok and zr.err == "busy", "rzone: refused while a job overrides the zone texts", zr and zr.err)
	check(UnitOnTaxi() == false and IsFlying() == false and IsSwimming() == false and IsSubmerged() == false and IsIndoors() == false
		and select(2, GetUnitSpeed("player")) == 7 and HasFlyingMount() == false, "fixed defaults: on ground, not on a taxi, no mount")
	check(Lib:GetCFG("use_hearth") == false and Lib:GetCFG("use_taxi") == true and Lib:GetCFG("other") == "orig-other", "GetCFG: the case's keys, the library's for the rest")
	check(ZGV.InPhase("Gala") == true and ZGV.InPhase("x") == false, "phases")
	check(C_Calendar.GetNumDayEvents(0, 1) == 1 and C_Calendar.GetDayEvent(0, 1, 1).title == "Love is in the Air"
		and C_Calendar.GetDayEvent(0, 1, 1).eventID == 100 and C_Calendar.GetDayEvent(0, 1, 1).calendarType == "HOLIDAY", "calendar events")
	check(C_DateAndTime.GetCurrentCalendarTime().year == 2026 and GetServerTime() == os.time({ year = 2026, month = 10, day = 17, hour = 12, min = 0, sec = 0 }),
		"world.time_utc drives the calendar and GetServerTime")
	local k = taxiKnown()
	check(k[1] == true and k[2] == nil and k[3] == true, "taxi: only the profile's node is marked known during the job")

	ok, r = rpc("rpoll", "1")
	check(ok and r.state == "running" and r.route == nil, "rpoll: running before the Lib answers")
	Lib:OnUpdate(0.016)
	ok, r = rpc("rpoll", "1")
	check(ok and r.state == "done" and r.route and r.route.oracle == "client" and r.route.case_id == "t-01" and r.route.found == true and #r.route.hops == 3,
		"rpoll: done after OnUpdate, route.oracle == client", r.state)
	check(r.ui and r.ui.dest and r.ui.dest.m == ui and math.abs(r.ui.dest.u - u) < 1e-4 and r.ui.start and r.ui.start.m ~= nil,
		"rpoll ui: the start/dest UiMap + fractions the client chose (item 687)")
	local same, why = sameIdentity(before, snapshot())
	check(same, "done: every original restored (identity)", why)
	local k2 = taxiKnown()
	check(k2[1] == knownBefore[1] and k2[2] == knownBefore[2] and k2[3] == knownBefore[3], "done: taxi .known restored")
	ok, r = rpc("rzone")
	check(ok and r.zone == "original zone" and r.realzone == "original realzone" and r.subzone == "original subzone"
		and r.minizone == "original minizone" and r.indoors == true, "rzone: the real character's zone texts once no job runs", r and r.zone)
	-- a case with no zones sidecar answers "" (the offline stubs), never the real character's zone
	local nz = newCase()
	nz.zones = nil
	local restoreNz = Rover.Install(nz, Lib, ZGV, false)
	check(GetZoneText() == "" and GetRealZoneText() == "" and GetSubZoneText() == "" and GetMinimapZoneText() == "",
		"zone texts: no sidecar -> \"\" like stubs.lua", GetZoneText())
	restoreNz()
	check(select(1, sameIdentity(before, snapshot())), "no-sidecar install: originals restored")

	-- (d) the encoder against the harness' own encode_route, extracted unchanged from stubs.lua
	local text = assert(io.open(STUBS)):read("*a")
	local a = assert(text:find("local KIND = ", 1, true))
	local fnStart = assert(text:find("function API.encode_route", 1, true))
	local _, b = assert(text:find("\nend\n", fnStart, true))
	local API = {}
	local env = { API = API, H = { uimap = { [3] = { type = 4 }, [1] = { type = 3 }, [2] = { type = 3 } } }, error = error, ipairs = ipairs,
		tostring = tostring, math = math, table = table, string = string }
	function API.ui_to_world(m, uu, vv)
		local map, vec = C_Map.GetWorldPosFromMapPos(m, CreateVector2D(uu, vv))
		return map, vec.x, vec.y
	end
	local fn = assert(loadstring(text:sub(a, b), "@stubs.lua:encode_route"))
	setfenv(fn, env)
	fn()
	local case = sv.cases["t-01"]
	local want = API.encode_route(case, "success", FIXTURE)
	local got = Rover.EncodeRoute(case, "success", FIXTURE)
	got.oracle = nil
	local eq, diff = deepEq(want, got)
	check(eq, "encode_route equals the harness encode_route for the same fixture (apart from oracle)", diff)
	check(#got.hops == 3 and got.hops[2].dst.map ~= nil, "the fixture exercised the instance merge (4 raw hops -> 3)")
	local nf = Rover.EncodeRoute(case, "failure", nil)
	check(nf.found == false and WTH.JSON.Encode(nf):find('"hops":[]', 1, true) ~= nil, "not-found encodes hops as []", WTH.JSON.Encode(nf))
end

-- (a) a thrown error: FindPath raises -> state error, restored --------------------------------------------
do
	Lib.throw = true
	local ok, r = rpc("route", "t-01")
	check(ok == false and r.err and r.err:find("boom"), "a FindPath error answers ok=0 with the message", r.err)
	local same, why = sameIdentity(before, snapshot())
	local k = taxiKnown()
	check(same and k[1] == knownBefore[1] and k[2] == knownBefore[2] and k[3] == knownBefore[3], "thrown error: originals and taxi .known restored", why)
	Lib.throw = false
end

-- (a) an encode error (unmapped link mode) -> state error, restored --------------------------------------
do
	Lib.mode = "bogus"
	local ok, r = rpc("route", "t-01")
	check(ok and r.state == "running", "route again after the error")
	local job = r.job
	Lib:OnUpdate(0.016)
	ok, r = rpc("rpoll", job)
	check(ok and r.state == "error" and r.err and r.err:find("UNMAPPED"), "an encode error ends in state:error with the cause", r.err)
	local same, why = sameIdentity(before, snapshot())
	check(same, "encode error: originals restored", why)
	Lib.mode = nil
	FIXTURE[2].link = { mode = "walk" }
end

-- (c) a faction mismatch is refused and runs no search ---------------------------------------------------
do
	local searches = Lib.searches
	local ok, r = rpc("route", "t-horde")
	check(ok == false and r.err == "faction_mismatch" and Lib.searches == searches, "faction_mismatch: ok=0, no search run")
	check(select(1, sameIdentity(before, snapshot())), "faction_mismatch: nothing was overridden")
	ok, r = rpc("route", "nope")
	check(ok == false and r.err == "unknown_case", "unknown case is refused")
end

-- (e) the timeout -----------------------------------------------------------------------------------------
do
	local ok, r = rpc("route", "t-01")
	check(ok and r.state == "running", "route for the timeout case")
	local job = r.job
	local ok2, r2 = rpc("route", "t-01")
	check(ok2 == false and r2.err == "busy", "a second route while one runs is refused (busy)")
	local fire
	for i = #timers, 1, -1 do if timers[i].d == Rover.TIMEOUT then fire = table.remove(timers, i) break end end -- the newest job's
	check(fire ~= nil, "a timeout timer was armed (60 s)")
	clock = clock + 61
	fire.fn()
	ok, r = rpc("rpoll", job)
	check(ok and r.state == "error" and r.err == "timeout" and r.elapsed_s >= 60, "timeout: state error, err timeout", r.err)
	check(select(1, sameIdentity(before, snapshot())), "timeout: originals restored")
	Lib.calculating = false
end

-- the job that succeeded leaves no stale timer effect: its timeout firing late changes nothing --------------
do
	local ok, r = rpc("route", "t-01")
	local job = r.job
	Lib:OnUpdate(0.016)
	for _, t in ipairs(timers) do if t.d == Rover.TIMEOUT then t.fn() end end
	ok, r = rpc("rpoll", job)
	check(ok and r.state == "done", "a late timeout does not overwrite a finished job", r.state)
end

-- (f) staged (item 687): player state, position and taxi are the real character's; config and world still override
do
	local realLevel, realPos, realSpell, realBind, realZone = UnitLevel, UnitPosition, IsSpellKnown, GetBindLocation, GetZoneText
	local realCE = ZGV.Parser.ConditionEnv.questactive
	local ok, r = rpc("route", "t-01 staged")
	check(ok and r.state == "running" and r.staged == true and type(r.real) == "table", "route <id> staged: running, reports the real start (UnitPosition + UnitLevel)", r.state)
	check(UnitLevel == realLevel and UnitPosition == realPos and IsSpellKnown == realSpell and GetBindLocation == realBind
		and GetZoneText == realZone and ZGV.Parser.ConditionEnv.questactive == realCE, "staged: player state, position, zone texts and conditions are not overridden")
	local k = taxiKnown()
	check(k[1] == knownBefore[1] and k[2] == knownBefore[2] and k[3] == knownBefore[3], "staged: taxi .known untouched")
	check(Lib:GetCFG("use_hearth") == false and ZGV.InPhase("Gala") == true and UnitOnTaxi() == false
		and GetServerTime() == os.time({ year = 2026, month = 10, day = 17, hour = 12, min = 0, sec = 0 }), "staged: config, world and on-ground defaults still apply")
	local job = r.job
	Lib:OnUpdate(0.016)
	ok, r = rpc("rpoll", job)
	check(ok and r.state == "done" and r.staged == true and r.route and r.route.case_id == "t-01", "staged rpoll: done, marked staged", r.state)
	check(select(1, sameIdentity(before, snapshot())), "staged: originals restored")
	ok, r = rpc("route", "t-01 bogus")
	check(ok == false and r.err:find("usage"), "an unknown route mode is refused")
end

-- (h) item 687: the early dispatchers reach a file-local captured at Zygor's load (LibRover-1.0.lua:71-72)
do
	check(Rover.dispatch == "off", "dispatch: off without the SavedVariables opt-in")
	local origLevel, origKnown, origQf = UnitLevel, IsSpellKnown, C_QuestLog.IsQuestFlaggedCompleted
	_G.WowTestHarnessRover.dispatch = true
	handlers.ADDON_LOADED(nil, "WowTestHarness")
	check(Rover.dispatch == "early" and UnitLevel ~= origLevel and IsSpellKnown ~= origKnown
		and C_QuestLog.IsQuestFlaggedCompleted ~= origQf, "dispatch: opt-in wraps before Zygor loads", Rover.dispatch)
	local capLevel, capKnown, capQf = UnitLevel, IsSpellKnown, C_QuestLog.IsQuestFlaggedCompleted   -- what LibRover captures
	check(capLevel() == "original lvl" and capKnown(3561) == "original spell", "dispatch: idle wrappers answer the originals")
	local ok, r = rpc("route", "t-01")
	check(ok and r.state == "running", "dispatch: route running", r.state)
	check(capLevel() == 70 and capKnown(3561) == true and capKnown(1) == false, "dispatch: the captured locals answer the case profile")
	Lib:OnUpdate(0.016)
	ok, r = rpc("rpoll", r.job)
	check(ok and r.state == "done", "dispatch: rpoll done", r.state)
	local seen = {}
	for _, t in ipairs(r.trace or {}) do seen[t] = true end
	check(seen["UnitLevel(nil)=70"] and seen["IsSpellKnown(3561)=true"] and seen["IsSpellKnown(1)=false"],
		"dispatch: rpoll trace lists the overridden calls", table.concat(r.trace or {}, " "))
	check(capLevel() == "original lvl" and UnitLevel == capLevel and IsSpellKnown == capKnown
		and C_QuestLog.IsQuestFlaggedCompleted == capQf, "dispatch: restore leaves the wrappers idle and in place")
	ok, r = rpc("rcases", "")
	check(ok and r.dispatch == "early", "dispatch: rcases reports it", r and r.dispatch)
	check(#r.dispatched >= 3 and r.dispatched[1] == "UnitLevel", "dispatch: rcases lists the wrapped names", table.concat(r.dispatched or {}, ","))
end

-- (i) item 687: WowTestHarnessRover.trace caps the trace and leaves names out of it (still dispatched)
do
	_G.WowTestHarnessRover.trace = { max = 1, skip = { "UnitLevel" } }
	local capLevel, capKnown = UnitLevel, IsSpellKnown   -- the wrappers, as LibRover captured them
	local ok, r = rpc("route", "t-01")
	check(ok and r.state == "running", "trace cfg: route running", r.state)
	check(capLevel() == 70, "trace cfg: a skipped name is still dispatched")
	capKnown(3561); capKnown(1)   -- two distinct traced calls: the cap keeps one, drops one
	Lib:OnUpdate(0.016)
	ok, r = rpc("rpoll", r.job)
	local joined = table.concat(r.trace or {}, " ")
	check(ok and #(r.trace or {}) == 1 and not joined:find("UnitLevel"), "trace cfg: max 1, UnitLevel skipped", joined)
	check((r.trace_dropped or 0) >= 1, "trace cfg: rpoll counts the calls the cap cut", r.trace_dropped)
	ok, r = rpc("rcases", "")
	check(ok and r.trace_max == 1 and r.trace_skip and r.trace_skip[1] == "UnitLevel", "trace cfg: rcases reports it",
		tostring(r.trace_max))
	_G.WowTestHarnessRover.trace = nil
end

-- (j) item 687 run 8: outside a job the dispatchers answer the startup profile (LibRover builds its walk/fly graph at
-- startup), a job puts it back, and rpoll flags a case whose speeds pick the other graph
do
	local capLevel, capKnown, capCd = UnitLevel, IsSpellKnown, C_Spell.GetSpellCooldown
	Rover.ApplyStartup({ case = "t-01", level = 12, known_spells = { 90265 }, completed_quests = {} })
	check(capLevel() == 12 and capKnown(90265) == true and capKnown(3561) == false and capCd(1) == "original cscd",
		"startup: idle wrappers answer the startup profile (GetSpellCooldown stays real)")
	local findPath = Lib.FindPath
	function Lib:FindPath(...)   -- the mock CheckMaxSpeeds: Master Riding through the captured local
		self.speeds = { Azeroth = { 7, capKnown(90265) and 8.5 or 0 }, Argus = { 7, 0 } }
		return findPath(self, ...)
	end
	Lib.speeds, Rover.startupSpeeds = { Azeroth = { 7, 8.5 }, Argus = { 7, 0 } }, nil   -- built with riding: fly
	local ok, r = rpc("route", "t-01")   -- t-01 knows 3561 only: no riding
	Lib:OnUpdate(0.016)
	ok, r = rpc("rpoll", r.job)
	check(ok and r.speeds and r.speeds.match == false and r.speeds.startup == "Argus=walk,Azeroth=fly"
		and r.speeds.case == "Argus=walk,Azeroth=walk", "startup: rpoll flags a case the startup graph does not fit",
		r.speeds and (r.speeds.startup .. " vs " .. r.speeds.case))
	check(capLevel() == 12 and capKnown(90265) == true, "startup: the job puts the startup answers back")
	Rover.ApplyStartup({ case = "t-01", level = 70, known_spells = { 3561 }, completed_quests = {} })
	Lib.speeds, Rover.startupSpeeds = { Azeroth = { 7, 0 }, Argus = { 7, 0 } }, nil      -- built without: walk
	ok, r = rpc("route", "t-01")
	Lib:OnUpdate(0.016)
	ok, r = rpc("rpoll", r.job)
	check(ok and r.speeds and r.speeds.match == true, "startup: a case with the startup's speeds matches", r.speeds and r.speeds.case)
	ok, r = rpc("rcases", "")
	check(ok and r.startup == "t-01" and r.startup_speeds == "Argus=walk,Azeroth=walk", "startup: rcases reports it",
		tostring(r.startup) .. " " .. tostring(r.startup_speeds))
	Lib.FindPath = findPath
end

-- (k) item 687 run 9: worldToUi descends from the continent to the child GetMapInfoAtPosition names (start + dest)
do
	local atPos = C_Map.GetMapInfoAtPosition
	local seen = {}
	C_Map.GetMapInfoAtPosition = function(ui, u, v)
		seen[#seen + 1] = ui
		if ui == 1 then return { mapID = 5 } end   -- ui 1 (map 0) -> zone 5; zone 5 has no child
		return nil
	end
	local findPath = Lib.FindPath
	local ok, r = rpc("route", "t-01")
	check(ok and Lib.lastArgs[4] == 5 and math.abs(Lib.lastArgs[5] - (-8343.3 + 9000) / 2000) < 1e-9
		and math.abs(Lib.lastArgs[6] - 871.5 / 2000) < 1e-9, "descent: the dest is on the child zone, fractions from it",
		tostring(Lib.lastArgs[4]))
	local n = 0
	for _, ui in ipairs(seen) do if ui == 5 then n = n + 1 end end
	check(n >= 1, "descent: it asks the child for a grandchild and stops at nil")
	Lib:OnUpdate(0.016)
	rpc("rpoll", r.job)
	C_Map.GetMapInfoAtPosition = function(ui) return { mapID = ui } end   -- a map naming itself: no loop
	ok, r = rpc("route", "t-01")
	check(ok and Lib.lastArgs[4] == 1, "descent: a map that names itself stays", tostring(Lib.lastArgs[4]))
	Lib:OnUpdate(0.016)
	rpc("rpoll", r.job)
	C_Map.GetMapInfoAtPosition = atPos
	Lib.FindPath = findPath
end

-- (l) item 687 run 13: a continent that names no child at the point (The Exodar, map 530, on Kalimdor 12) takes the
-- direct child whose box holds it; a zone that names no child keeps itself
do
	local mapInfo, atPos = C_Map.GetMapInfo, C_Map.GetMapInfoAtPosition
	C_Map.GetMapInfoAtPosition = function() return nil end
	C_Map.GetMapInfo = function(ui) return { mapID = ui, mapType = ui == 1 and Enum.UIMapType.Continent or 3 } end
	C_Map.GetMapChildrenInfo = function(ui)
		if ui == 1 then return { { mapID = 6 }, { mapID = 5 } } end   -- 6: box elsewhere (its fraction > 1)
		return {}
	end
	local findPath = Lib.FindPath
	local ok, r = rpc("route", "t-01")
	check(ok and Lib.lastArgs[4] == 5 and math.abs(Lib.lastArgs[5] - (-8343.3 + 9000) / 2000) < 1e-9,
		"continent fallback: the dest is on the child zone whose box holds it", tostring(Lib.lastArgs[4]))
	Lib:OnUpdate(0.016)
	rpc("rpoll", r.job)
	C_Map.GetMapInfo = function(ui) return { mapID = ui, mapType = 3 } end
	ok, r = rpc("route", "t-01")
	check(ok and Lib.lastArgs[4] == 1, "continent fallback: a zone with no named child stays", tostring(Lib.lastArgs[4]))
	Lib:OnUpdate(0.016)
	rpc("rpoll", r.job)
	C_Map.GetMapInfo, C_Map.GetMapInfoAtPosition, C_Map.GetMapChildrenInfo = mapInfo, atPos, nil
	Lib.FindPath = findPath
end

if fails > 0 then
	print("rover-selftest: FAIL (" .. fails .. " of " .. asserts .. " assertions)")
	os.exit(1)
end
print("rover-selftest: ok (" .. asserts .. " assertions)")
