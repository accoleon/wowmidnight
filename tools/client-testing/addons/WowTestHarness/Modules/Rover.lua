-------------------------------------------------------------------------------
-- WowTestHarness / Modules/Rover.lua  (roadmap item 686, LibRover port T3a)
--
-- Makes the REAL in-client LibRover answer a case from tools/librover-harness/cases/** as a
-- route.schema object with oracle:"client". Three RPC verbs ride the item-560 `.wth get` bridge:
--
--   route <case_id>   start an async job, reply at once {"job":"<n>","state":"running"}
--   rpoll <job>       {"job","state":"running|done|error","route":{...},"err":...,"elapsed_s","why":...,"trace":[...],"speeds":{match,startup,case}}
--   rcases            {"count":N,"set":"<name>","faction":"A|H","dispatch":"off|early|late","dispatched":[...],"startup":"<case_id>"}
--   rzone             {"zone","realzone","subzone","minizone","indoors","map","x","y","z"} - the REAL character's (item 687)
--
-- The case profile is NEVER in a request (the .wth request limit is 255 bytes); it is read from the
-- SavedVariables table WowTestHarnessRover.cases[case_id], preloaded by
-- tools/librover-harness/client-oracle preload.
--
-- For one job's lifetime every docs/librover-port.md section 4a player-state API answers from the
-- case profile; the originals are restored when the job reaches done or error, and on any Lua error.
-- Known limits (file-local captures that cannot be overridden): GetFactionInfoByID
-- (LibRover-1.0.lua:49) and GetAchievementInfo (:4774); see tools/librover-harness/README.md (Client oracle limits).
-- IsSpellKnown, UnitLevel, C_QuestLog.IsQuestFlaggedCompleted and C_Spell.GetSpellCooldown are file-locals
-- too (LibRover-1.0.lua:71-72); with WowTestHarnessRover.dispatch set they reach it through the early
-- dispatchers below (item 687).
-------------------------------------------------------------------------------
local ADDON_NAME, WTH = ...

local Rover = {}
WTH.Rover = Rover
Rover.TIMEOUT = 60

local _time = time or (os and os.time)
local _date = date or (os and os.date)
local KEEP_JOBS = 8

-------------------------------------------------------------------------------
-- world <-> UiMap. The harness' world coordinates are TrinityCore order {x north, y west}, and so is the client's
-- C_Map world vector (x = TC x, y = TC y). Item 687 run 5 measured it live: the swapped order this file first
-- assumed put every override destination mirrored across x=y (staged hop dst (4943.31,-3649.6) for the Shadow
-- Labyrinth portal at TC (-3649.6,4943.31); EK 67,41 for a dest at EK 43,77). All world<->UiMap order lives here.
-------------------------------------------------------------------------------
local function toVec(tx, ty) return CreateVector2D(tx, ty) end
local function fromVec(vec) return vec.x, vec.y end

-- GetMapPosFromWorldPos with no UiMap answers the CONTINENT (13 for Stormwind, 101 for Terokkar; item 687 run 9).
-- LibRover links a walk only between nodes on the same UiMap (Node.lua:454-455), so a start/end on the continent is
-- cut off from the zone's nodes ('Destination unreachable.'). Descend as far as C_Map.GetMapInfoAtPosition names a
-- child, the way the in-game GetBestMapForUnit names the zone; no child (Darnassus on 12, 1186) keeps the parent.
-- A continent can name no child where a zone of another world map sits on it (The Exodar, map 530, on Kalimdor 12:
-- GetMapInfoAtPosition(12, ...) answers 12; item 687 run 13), so a continent then tries its direct children: the one
-- whose box holds the point, nearest its centre (the harness heuristic's rule 3, stubs.lua world_to_ui_heuristic).
local function boxChild(map, vec, ui)
	local info = C_Map.GetMapInfo(ui)
	if not (info and info.mapType == Enum.UIMapType.Continent and C_Map.GetMapChildrenInfo) then return nil end
	local best, bpos, bd
	for _, c in ipairs(C_Map.GetMapChildrenInfo(ui) or {}) do
		local cui, cpos = C_Map.GetMapPosFromWorldPos(map, vec, c.mapID)
		if cpos and (cui or c.mapID) == c.mapID and cpos.x >= 0 and cpos.x <= 1 and cpos.y >= 0 and cpos.y <= 1 then
			local d = math.max(math.abs(cpos.x - 0.5), math.abs(cpos.y - 0.5))
			if not bd or d < bd or (d == bd and c.mapID < best) then best, bpos, bd = c.mapID, cpos, d end
		end
	end
	return best, bpos
end

local function worldToUi(map, x, y)
	local vec = toVec(x, y)
	local ui, pos = C_Map.GetMapPosFromWorldPos(map, vec)
	if not ui or not pos then return nil end
	for _ = 1, 4 do
		local info = C_Map.GetMapInfoAtPosition(ui, pos.x, pos.y)
		local child = info and info.mapID
		local cui, cpos
		if child and child ~= ui then
			cui, cpos = C_Map.GetMapPosFromWorldPos(map, vec, child)
			cui = cui or child
		else
			cui, cpos = boxChild(map, vec, ui)
		end
		if not cui or not cpos then break end
		ui, pos = cui, cpos
	end
	return ui, pos.x, pos.y
end

local function uiToWorld(ui, u, v)
	local map, vec = C_Map.GetWorldPosFromMapPos(ui, CreateVector2D(u, v))
	if not map or not vec then return nil end
	local x, y = fromVec(vec)
	return map, x, y
end

-------------------------------------------------------------------------------
-- route encoding: API.encode_route of tools/librover-harness/lua/stubs.lua:440-481, unchanged apart from
-- oracle:"client" (the schema field is set by the caller) and the client's own C_Map for ui_to_world.
-------------------------------------------------------------------------------
local KIND = { walk = "walk", fly = "fly", swim = "walk", portal = "portal", courtesy = "portal", teleport = "portal", mole = "portal",
	ship = "ship", ferry = "ship", zeppelin = "zeppelin", tram = "tram", taxi = "taxi",
	spell = "spell", astralrecall = "spell", mageteleport = "spell",
	useitem = "item", ghearth = "item", dhearth = "item", whistle = "item", hearth = "hearth" }

local function clean(text)
	text = tostring(text or ""):gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("\n", " / "):gsub("\r", "")
	return text
end

local function isInterior(ui)
	local info = C_Map.GetMapInfo and C_Map.GetMapInfo(ui)
	return info and (info.mapType == 4 or info.mapType == 6) or false
end

function Rover.EncodeRoute(case, outcome, results)
	if outcome ~= "success" then
		return { found = false, total_cost_s = 0, hops = WTH.Arr and WTH.Arr({}, 0) or {} } -- [] not {} in JSON
	end
	local function pos(node, i)
		if i == 1 then return { map = case.start.map, x = case.start.x, y = case.start.y, z = case.start.z } end
		if i == #results then return { map = case.dest.map, x = case.dest.x, y = case.dest.y, z = case.dest.z } end
		local m, x, y = uiToWorld(node.m, node.x, node.y)
		if not m then error("node " .. i .. " has no world position (UiMap " .. tostring(node.m) .. ")", 0) end
		return { map = m, x = x, y = y, z = 0 }
	end
	local hops = {}
	for i = 2, #results do
		local node, prev = results[i], results[i - 1]
		local mode = node.link and node.link.mode
		local kind = KIND[mode]
		if not kind then error("UNMAPPED link mode '" .. tostring(mode) .. "' at node " .. i .. " (" .. clean(node.text) .. ")", 0) end
		hops[#hops + 1] = { kind = kind, content_key = nil, title = clean(node.text), src = pos(prev, i - 1), dst = pos(node, i),
			cost_s = math.max(0, (node.cost or 0) - (prev.cost or 0)), interior = isInterior(node.m) }
	end
	local merged, i = {}, 1
	while i <= #hops do
		local h = hops[i]
		if h.interior then
			local j = i
			while j < #hops and hops[j].interior do j = j + 1 end
			local last = hops[j]
			local cost = 0
			for k = i, j do cost = cost + hops[k].cost_s end
			merged[#merged + 1] = { kind = h.kind, content_key = nil, title = h.title, src = h.src, dst = last.dst, cost_s = cost }
			i = j + 1
		else
			merged[#merged + 1] = h
			i = i + 1
		end
	end
	hops = merged
	for _, h in ipairs(hops) do h.interior = nil end
	return { found = true, total_cost_s = results[#results].cost or 0, hops = hops }
end

-------------------------------------------------------------------------------
-- the override layer
-------------------------------------------------------------------------------
-- Early dispatchers (item 687). LibRover captures these as file-locals when Zygor loads, so a later _G patch
-- never reaches it, and the client has no debug.setupvalue. WowTestHarness loads before ZygorGuidesViewer
-- (alphabetical, no dependencies): on our own ADDON_LOADED, when the preloaded SavedVariables opt in
-- (WowTestHarnessRover.dispatch, written by `client-oracle preload`), each is wrapped once and LibRover captures
-- the wrapper; P.set then fills the wrapper's slot. Off by default: the insecure wrappers taint whatever Blizzard
-- code reads them, so an ordinary session never gets them.
-- WowTestHarnessRover.dispatch is true (all four) or a list of the names to wrap, so one dispatcher can be
-- isolated; while a job runs, every overridden call through a wrapper is logged once per distinct call into
-- job.trace (rpoll "trace", "Name(arg)=result"), to show which gate LibRover hit. WowTestHarnessRover.trace
-- {max=N, skip={names}} raises the cap and leaves names out of the trace (still dispatched), so the calls past a
-- flood of one name show; rpoll "trace_dropped" counts the distinct calls the cap cut.
local dispatch = {}   -- wrapper -> slot {orig, fn}
Rover.dispatch = "off"  -- off | early (installed before Zygor loaded) | late (Zygor already captured the originals)
Rover.dispatched = {}   -- the wrapped names, in install order
Rover.startup = nil     -- the startup profile's case id (client-oracle preload --startup), nil = the real character
Rover.startupSpeeds = nil  -- LibRover's walk/fly graph key as the first job found it (built at LibRover's startup)
local TRACE_MAX = 80   -- the default cap; WowTestHarnessRover.trace.max overrides it
local traceMax, traceSkip = TRACE_MAX, {}
local trace           -- the running job's {n, seen, list, dropped}, nil when no job runs

local function traceRet(v)
	if type(v) == "table" then return "{dur=" .. tostring(v.duration) .. "}" end
	return tostring(v)
end
local function record(key, a1, ...)
	if trace and not traceSkip[key] then
		local k = key .. "(" .. tostring(a1) .. ")=" .. traceRet((...))
		if not trace.seen[k] then
			trace.seen[k] = true
			if trace.n < traceMax then
				trace.n = trace.n + 1
				trace.list[trace.n] = k
			else
				trace.dropped = trace.dropped + 1
			end
		end
	end
	return ...
end

-- read at each job start, so a test (or a later preload) can change it without reinstalling the dispatchers
local function loadTraceConfig()
	local sv = _G.WowTestHarnessRover
	local t = type(sv) == "table" and sv.trace
	traceMax, traceSkip = TRACE_MAX, {}
	if type(t) ~= "table" then return end
	if tonumber(t.max) then traceMax = tonumber(t.max) end
	for _, name in ipairs(type(t.skip) == "table" and t.skip or {}) do traceSkip[name] = true end
end

local function installDispatchers(want)
	local zygor = C_AddOns and C_AddOns.IsAddOnLoaded and C_AddOns.IsAddOnLoaded("ZygorGuidesViewer")
	local only
	if type(want) == "table" then
		only = {}
		for _, name in ipairs(want) do only[name] = true end
	end
	for _, e in ipairs({ { _G, "UnitLevel" }, { _G, "IsSpellKnown" }, { C_QuestLog, "IsQuestFlaggedCompleted" }, { C_Spell, "GetSpellCooldown" } }) do
		local tbl, key = e[1], e[2]
		local orig = type(tbl) == "table" and tbl[key]
		if type(orig) == "function" and (not only or only[key]) then
			local slot = { orig = orig, key = key }
			local w = function(...)
				local fn = slot.fn
				if fn and trace then return record(key, (...), fn(...)) end
				return (fn or slot.orig)(...)
			end
			dispatch[w] = slot
			tbl[key] = w
			Rover.dispatched[#Rover.dispatched + 1] = key
		end
	end
	Rover.dispatch = zygor and "late" or "early"
end
-- LibRover picks the walk or fly variant of its baked graph once, at startup (LibRover-1.0.lua:1413, :1774-1779), from
-- IsSpellKnown/UnitLevel/IsQuestFlaggedCompleted; outside a job the dispatchers answer the startup profile, so that graph
-- is the cases' and not the character's (item 687 run 8: Master Riding built a fly graph a no-riding job searched at fly 0)
local function applyStartup(st)
	local function has(list, id)
		id = tonumber(id)
		for _, v in ipairs(list or {}) do if tonumber(v) == id then return true end end
		return false
	end
	local answer = {
		UnitLevel = function() return st.level end,
		IsSpellKnown = function(id) return has(st.known_spells, id) end,
		IsQuestFlaggedCompleted = function(id) return has(st.completed_quests, id) end,
	}
	for _, slot in pairs(dispatch) do
		if answer[slot.key] then slot.fn = answer[slot.key] end
	end
	Rover.startup = st.case or "?"
end
Rover.ApplyStartup = applyStartup
if WTH.AddHandler then
	WTH.AddHandler("ADDON_LOADED", function(_, loadedAddon)
		if loadedAddon ~= ADDON_NAME or Rover.dispatch ~= "off" then return end
		local sv = _G.WowTestHarnessRover
		if type(sv) == "table" and sv.dispatch then
			installDispatchers(sv.dispatch)
			if type(sv.startup) == "table" then applyStartup(sv.startup) end
		end
	end)
end

-- "Azeroth=fly,Draenor=walk,..." - the same test as LibRover's cache-variant choice (LibRover-1.0.lua:1777)
local function speedsKey(Lib)
	if type(Lib.speeds) ~= "table" then return nil end
	local parts = {}
	for world, sp in pairs(Lib.speeds) do
		if type(sp) == "table" then parts[#parts + 1] = world .. "=" .. (((sp[2] or 0) > 1) and "fly" or "walk") end
	end
	table.sort(parts)
	return table.concat(parts, ",")
end

-- a patch list: {tbl, key, original}; Install sets, Restore puts every original back (identity).
local function patcher()
	local list = {}
	local P = {}
	-- set tbl[key] = fn, only when the client really has tbl[key] (an API that is absent is never called)
	function P.set(tbl, key, fn, always)
		if type(tbl) ~= "table" then return end
		local orig = tbl[key]
		if orig == nil and not always then return end
		list[#list + 1] = { tbl, key, orig }
		tbl[key] = fn
		local slot = dispatch[orig]
		if slot then
			list[#list + 1] = { slot, "fn", slot.fn }
			slot.fn = fn
		end
	end
	function P.restore()
		for i = #list, 1, -1 do
			local e = list[i]
			e[1][e[2]] = e[3]
		end
		list = {}
	end
	return P
end

local function listHas(list, id)
	id = tonumber(id)
	for _, v in ipairs(list or {}) do if tonumber(v) == id then return true end end
	return false
end

local function taxiMatch(Lib, profile)
	local known, byname = {}, {}
	for _, id in ipairs(profile.known_taxi_nodes or {}) do
		known[id] = true
		local info = C_TaxiMap and C_TaxiMap.GetTaxiNodeInfo and C_TaxiMap.GetTaxiNodeInfo(id)
		local nm = info and info.name
		if nm then byname[(nm:match("^([^,]+)") or nm):lower()] = true end
	end
	return known, byname
end

local function parseUtc(s)
	local Y, M, D, h, mi, sec = tostring(s or ""):match("^(%d+)-(%d+)-(%d+)T(%d+):(%d+):(%d+)")
	if not Y then return nil end
	return _time({ year = tonumber(Y), month = tonumber(M), day = tonumber(D), hour = tonumber(h), min = tonumber(mi), sec = tonumber(sec) })
end

-- Install the override for `case`; returns the restore function. `Lib` is the LibRover library.
-- `staged` keeps only config, world (phases, events, time) and the on-ground defaults: player state,
-- position and taxi knowledge are the real character's, set up with GM commands (item 687).
function Rover.Install(case, Lib, ZGV, staged)
	local P = patcher()
	local p, w, cfg = case.player, case.world or {}, case.config or {}
	local cooldowns, items = p.cooldowns or {}, p.items or {}
	local start = case.start
	local ui, u, v = worldToUi(start.map, start.x, start.y) -- before any patch: reads the real API

	local function count(id) return tonumber(items[tostring(id)]) or 0 end
	local function questDone(id) return listHas(p.completed_quests, id) end
	local function questOn(id) return listHas(p.active_quests, id) end
	local function hasAura(id) return listHas(p.auras, id) end
	local function remaining(id) return tonumber(cooldowns[tostring(id)]) or 0 end
	local function spellCd(id)
		local r = remaining(id)
		if r > 0 then return { startTime = GetTime(), duration = r, isEnabled = true, modRate = 1 } end
		return { startTime = 0, duration = 0, isEnabled = true, modRate = 1 }
	end
	local no = function() return false end

	if not staged then -- staged: the character really has this state (item 687)
		-- level, faction, race, class
		P.set(_G, "UnitLevel", function() return p.level end)
		if ZGV then P.set(ZGV, "GetPlayerPreciseLevel", function() return p.level end, true) end
		P.set(_G, "UnitFactionGroup", function() return p.faction end)
		P.set(_G, "UnitRace", function() return p.race, p.race end)
		P.set(_G, "UnitClass", function() return p.class, string.upper(p.class) end)
		if ZGV and ZGV.RaceClassMatch then
			P.set(ZGV, "RaceClassMatch", function(self, fit)
				if type(fit) == "table" then
					for _, f in ipairs(fit) do if ZGV:RaceClassMatch(f) then return true end end
					return false
				end
				fit = fit:upper()
				local neg = fit:sub(1, 1) == "!"
				if neg then fit = fit:sub(2) end
				fit = fit:gsub("UNDEAD", "SCOURGE"):gsub("LFDRAENEI", "LIGHTFORGEDDRAENEI"):gsub("HMTAUREN", "HIGHMOUNTAINTAUREN"):gsub("ZTROLL", "ZANDALARITROLL")
				local race, class, faction = p.race:upper(), p.class:upper(), p.faction:upper()
				local ret = race == fit or class == fit or faction == fit or race .. " " .. class == fit
				if neg then return not ret end
				return ret
			end)
		end
		-- known spells, items, toys
		P.set(_G, "IsSpellKnown", function(id) return listHas(p.known_spells, id) end)
		P.set(C_Item, "GetItemCount", count)
		P.set(C_Item, "IsUsableItem", function(id) return count(id) > 0 end)
		P.set(_G, "PlayerHasToy", function(id) return count(id) > 0 end)
		-- quests
		P.set(C_QuestLog, "IsQuestFlaggedCompleted", questDone)
		P.set(_G, "IsQuestFlaggedCompleted", questDone)
		P.set(C_QuestLog, "IsOnQuest", questOn)
		-- cooldowns
		P.set(_G, "GetSpellCooldown", function(id) local c = spellCd(id) return c.startTime, c.duration, 1 end)
		if C_Spell then P.set(C_Spell, "GetSpellCooldown", spellCd) end
		if C_Container then
			P.set(C_Container, "GetItemCooldown", function(id)
				local r = remaining(id)
				if r > 0 then return GetTime(), r, 1 end
				return 0, 0, 1
			end)
		end
		-- bind
		-- like the harness: the nearest inn node on the bind's map names the bind location
		P.set(_G, "GetBindLocation", function()
			local best, bd
			for _, node in ipairs(Lib.nodes and Lib.nodes.inn or {}) do
				if not node.garrlevel then
					local m, wx, wy = uiToWorld(node.m, node.x, node.y)
					if m == p.bind.map then
						local d = (wx - p.bind.x) ^ 2 + (wy - p.bind.y) ^ 2
						if not bd or d < bd then best, bd = node, d end
					end
				end
			end
			return best and best.name or "Unknown"
		end)
		-- auras
		if C_UnitAuras then
			P.set(C_UnitAuras, "GetPlayerAuraBySpellID", function(id) if hasAura(id) then return { spellId = tonumber(id) } end end)
		end
		P.set(_G, "UnitBuff", function(_, name)
			for _, a in ipairs(p.auras or {}) do
				local n = GetSpellInfo and GetSpellInfo(a)
				if n == name then return name, nil, nil, nil, nil, nil, nil, nil, nil, nil, a end
			end
		end)
		-- position (start): world coords from the case, UiMap fractions through the client's own transform
		P.set(_G, "UnitPosition", function() return start.x, start.y, start.z, start.map end)
		P.set(_G, "GetPlayerMapPosition", function() return u, v end)
		P.set(_G, "GetCurrentPlayerPosition", function() return ui, 0, u, v end)
		P.set(C_Map, "GetPlayerMapPosition", function() return CreateVector2D(u, v) end)
		P.set(C_Map, "GetBestMapForUnit", function() return ui end)
		P.set(Lib, "GetPlayerPosition", function() return u, v, ui end)
		-- zone texts (item 687): LibRover tags the start node with them (LibRover-1.0.lua:2887-2890) and Region.lua:72-79
		-- puts it in a zonematch region by them when the player cannot fly there, so the real character's zone would
		-- pin the start into the wrong region. case.zones is the sidecar the client measured at the start (`client-oracle
		-- zones`, merged by preload); without it "" (the offline stubs' answer, stubs.lua)
		local z = case.zones or {}
		P.set(_G, "GetZoneText", function() return z.zone or "" end)
		P.set(_G, "GetRealZoneText", function() return z.realzone or "" end)
		P.set(_G, "GetSubZoneText", function() return z.subzone or "" end)
		P.set(_G, "GetMinimapZoneText", function() return z.minizone or "" end)
	end
	-- fixed defaults: on the ground, not on a taxi, nothing mounted (docs/librover-port.md section 10)
	P.set(_G, "UnitOnTaxi", no)
	P.set(_G, "IsFlying", no)
	P.set(_G, "IsSwimming", no)
	P.set(_G, "IsSubmerged", no)
	P.set(_G, "IsIndoors", no)
	P.set(_G, "GetUnitSpeed", function() return 0, 7, 7, 4.72 end)
	P.set(_G, "HasFlyingMount", no)
	-- config: GetCFG answers the case's keys (LibRover-1.0.lua:2213-2217, 3101-3105)
	local origGetCFG = Lib.GetCFG
	P.set(Lib, "GetCFG", function(self, field)
		if cfg[field] ~= nil then return cfg[field] end
		return origGetCFG(self, field)
	end)
	-- conditions in data: hasbuff / questactive / haveq / isevent read the same profile
	if not staged then
		local CE = ZGV and ZGV.Parser and ZGV.Parser.ConditionEnv
		if CE then
			P.set(CE, "hasbuff", hasAura)
			P.set(CE, "questactive", questOn)
			P.set(CE, "haveq", function(...)
				for i = 1, select("#", ...) do if questOn((select(i, ...))) then return true end end
				return false
			end)
		end
	end
	if ZGV then
		P.set(ZGV, "InPhase", function(name)
			for _, ph in ipairs(w.phases or {}) do if ph == name then return true end end
			return false
		end)
	end
	-- events: world.active_events as running HOLIDAY events around world.time_utc (README.md Stubs)
	local events = w.active_events or {}
	local now = parseUtc(w.time_utc)
	if now and C_DateAndTime and C_Calendar then
		local function caltime(t)
			local d = _date("*t", t)
			return { year = d.year, month = d.month, monthDay = d.day, hour = d.hour, minute = d.min, weekday = d.wday }
		end
		local ids = {}
		if ZGV and ZGV.WorldEventIDs then for id, nm in pairs(ZGV.WorldEventIDs) do ids[nm] = id end end
		P.set(_G, "GetServerTime", function() return now end)
		P.set(C_DateAndTime, "GetCurrentCalendarTime", function() return caltime(now) end)
		P.set(C_Calendar, "GetNumDayEvents", function() return #events end)
		P.set(C_Calendar, "GetDayEvent", function(_, _, i)
			local name = events[i]
			return { calendarType = "HOLIDAY", title = name, eventID = ids[name:upper()],
				startTime = caltime(now - 86400), endTime = caltime(now + 86400) }
		end)
	end
	-- taxi knowledge: node.known = true on the profile's nodes; the previous value is restored
	local savedKnown = {}
	local known, byname = taxiMatch(Lib, p)
	if not staged then
		for _, node in ipairs(Lib.nodes and Lib.nodes.taxi or {}) do
			if (node.taxinodeID and known[node.taxinodeID]) or (node.name and byname[node.name:lower()]) then
				savedKnown[#savedKnown + 1] = { node, node.known }
				node.known = true
			end
		end
	end
	return function()
		P.restore()
		for i = #savedKnown, 1, -1 do savedKnown[i][1].known = savedKnown[i][2] end
		savedKnown = {}
	end, ui, u, v
end

-------------------------------------------------------------------------------
-- jobs
-------------------------------------------------------------------------------
local jobs, nextJob, active = {}, 0, nil

local function getLib()
	local ZGV = _G.ZygorGuidesViewer
	local Lib = ZGV and ZGV.LibRover
	if not Lib and LibStub then Lib = LibStub("LibRover-1.0", true) end
	return Lib, ZGV
end

local function now() return GetTime() end

local function finish(job, state, route, err)
	if job.state ~= "running" then return end
	job.state, job.route, job.err = state, route, err
	job.elapsed = now() - job.t0
	if trace == job.trace then trace = nil end
	if job.restore then
		local r = job.restore
		job.restore = nil
		r()
	end
	if active == job then active = nil end
end

local function myFaction()
	local f = UnitFactionGroup("player") -- the REAL one: no job is active when this is asked
	return f == "Alliance" and "A" or f == "Horde" and "H" or nil
end

local function casesTable()
	local sv = _G.WowTestHarnessRover
	return sv and sv.cases
end

function Rover.Start(caseId, staged)
	local cases = casesTable()
	if not cases then return nil, "no_preload" end
	local case = cases[caseId]
	if not case then return nil, "unknown_case" end
	if active then return nil, "busy" end
	local mine = UnitFactionGroup("player")
	if case.player.faction ~= mine then return nil, "faction_mismatch" end
	local Lib, ZGV = getLib()
	if not Lib then return nil, "no_librover" end
	if not (Lib.ready or Lib.ready == nil) then return nil, "librover_not_ready" end

	nextJob = nextJob + 1
	local job = { id = tostring(nextJob), case = case, state = "running", t0 = now(), staged = staged or nil }
	if staged then
		local x, y, z, m = UnitPosition("player")
		job.real = { map = m, x = x, y = y, z = z, level = UnitLevel("player") }
	end
	jobs[job.id] = job
	jobs[tostring(nextJob - KEEP_JOBS)] = nil
	active = job
	loadTraceConfig()
	job.trace = { n = 0, seen = {}, list = {}, dropped = 0 }
	trace = job.trace

	-- no job has run yet, so Lib.speeds is still the startup's (or an outside-job update under the same answers)
	if Rover.startupSpeeds == nil then Rover.startupSpeeds = speedsKey(Lib) or false end

	local ok, err = pcall(function()
		local restore, ui, su, sv = Rover.Install(case, Lib, ZGV, staged)
		job.restore = restore
		local bui, bu, bv = worldToUi(case.dest.map, case.dest.x, case.dest.y)
		-- the UiMap + fractions the client's transform chose for start and dest, for the offline comparison (item 687)
		local function at(m, a, b) return m and { m = m, u = a and tonumber(string.format("%.4f", a)), v = b and tonumber(string.format("%.4f", b)) } or false end
		job.ui = { start = at(ui, su, sv), dest = at(bui, bu, bv) }
		if not bui then error("dest has no UiMap: " .. tostring(case.dest.map), 0) end
		if Lib.calculating then Lib:Abort("rover job") end
		local started = Lib:FindPath(0, 0, 0, bui, bu, bv, function(code, res, _, why)
			if code ~= "success" and code ~= "failure" then return end
			if why ~= nil then job.why = tostring(why) end
			local eok, route = pcall(Rover.EncodeRoute, case, code, res)
			if eok then
				route.case_id, route.oracle = case.id, "client"
				finish(job, "done", route)
			else
				finish(job, "error", nil, tostring(route))
			end
		end, {}, true, true)
		if started == false and job.state == "running" then error("findpath_refused", 0) end
		-- FindPath ran CheckMaxSpeeds under the case's answers (LibRover-1.0.lua:2725): does the startup graph fit them?
		local mine = speedsKey(Lib)
		if mine and Rover.startupSpeeds then
			job.speeds = { match = mine == Rover.startupSpeeds, startup = Rover.startupSpeeds, case = mine }
		end
	end)
	if not ok then
		finish(job, "error", nil, tostring(err))
		return nil, tostring(err)
	end
	if job.state == "running" then
		C_Timer.After(Rover.TIMEOUT, function()
			if job.state == "running" then
				local L = getLib()
				if L and L.Abort then pcall(L.Abort, L, "rover timeout", true) end
				finish(job, "error", nil, "timeout")
			end
		end)
	end
	return job
end

-------------------------------------------------------------------------------
-- verbs
-------------------------------------------------------------------------------
local function trim(s) return (tostring(s or ""):gsub("^%s+", ""):gsub("%s+$", "")) end

local function verbRoute(payload)
	local id, mode = trim(payload):match("^(%S*)%s*(%S*)")
	if id == "" or (mode ~= "" and mode ~= "staged") then return { ok = false, err = "usage: route <case_id> [staged]" } end
	local job, err = Rover.Start(id, mode == "staged")
	if not job then return { ok = false, err = err } end
	return { job = job.id, state = job.state, staged = job.staged, real = job.real }
end

local function verbRpoll(payload)
	local id = trim(payload):match("^(%S+)")
	local job = id and jobs[id]
	if not job then return { ok = false, err = "unknown_job" } end
	local r = { job = job.id, state = job.state, elapsed_s = job.elapsed or (now() - job.t0) }
	if job.route then r.route = job.route end
	if job.err then r.err = job.err end
	if job.why then r.why = job.why end
	if job.ui then r.ui = job.ui end
	if job.speeds then r.speeds = job.speeds end
	if job.state ~= "running" and job.trace and job.trace.n > 0 then
		r.trace = WTH.Arr and WTH.Arr(job.trace.list, job.trace.n) or job.trace.list
	end
	if job.state ~= "running" and job.trace and job.trace.dropped > 0 then r.trace_dropped = job.trace.dropped end
	if job.staged then r.staged, r.real = true, job.real end
	return r
end

local function verbRcases()
	local sv = _G.WowTestHarnessRover
	local n = 0
	for _ in pairs(sv and sv.cases or {}) do n = n + 1 end
	local r = { count = n, set = sv and sv.set or nil, faction = myFaction(), dispatch = Rover.dispatch,
		dispatched = WTH.Arr and WTH.Arr(Rover.dispatched, #Rover.dispatched) or Rover.dispatched, trace_max = traceMax,
		startup = Rover.startup, startup_speeds = Rover.startupSpeeds or nil }
	local skipped = {}
	for name in pairs(traceSkip) do skipped[#skipped + 1] = name end
	table.sort(skipped)
	if #skipped > 0 then r.trace_skip = WTH.Arr and WTH.Arr(skipped, #skipped) or skipped end
	return r
end

-- the real character's zone texts and position, for the zones sidecar (item 687); refused while a job overrides them
local function verbRzone()
	if active then return { ok = false, err = "busy" } end
	local x, y, z, m = UnitPosition("player")
	return { zone = GetZoneText() or "", realzone = GetRealZoneText() or "", subzone = GetSubZoneText() or "",
		minizone = GetMinimapZoneText() or "", indoors = IsIndoors() and true or false, map = m, x = x, y = y, z = z }
end

-- a verb returns {ok = false, err = ...} to answer ok=0 (RPC.lua turns it into the 0 prefix)
local function wrap(fn) return fn end

if WTH.RPC and WTH.RPC.Register then
	WTH.RPC.Register("route", wrap(verbRoute))
	WTH.RPC.Register("rpoll", wrap(verbRpoll))
	WTH.RPC.Register("rcases", wrap(verbRcases))
	WTH.RPC.Register("rzone", wrap(verbRzone))
end
Rover.verbs = { route = verbRoute, rpoll = verbRpoll, rcases = verbRcases, rzone = verbRzone }
Rover.jobs = function() return jobs end
