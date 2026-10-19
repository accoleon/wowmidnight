-- WoW API stubs for the LibRover harness (item 680). Runs inside the stub env E (setfenv'd by loader.lua).
-- One function per group so item 681 extends them in place:
--   plumbing  time, frames, events, timers, string/table helpers, ZGV service stubs, config  (docs/librover-port.md s4b "plumbing")
--   player    s4a: player state; 680 reads case fields directly, 681 makes the whole profile drive it
--   world     s4b world state: events, phases, instance info
--   maps      s4b map names/ids + C_Map geometry (UiMap/UiMapAssignment via H) + the world<->UiMap converters
--   taxi      s4b taxi (TaxiNodes via H); LibTaxi itself is the real library
-- Anything not stubbed here is loud: reading it raises "UNSTUBBED: <name>" (loader.lua).
local E, H, ctx, loud, API = ...
local G = {}
API.hooks = {}

local start_ui_map  -- forward (set in G.maps)

-- ---------------------------------------------------------------------------------------------------------------
function G.plumbing()
  local clock = E.__clock
  E.WOW_PROJECT_ID, E.WOW_PROJECT_MAINLINE = 1, 1
  E.Constants = {TimerunningConsts = {}}
  E.securecallfunction = function(f, ...) return f(...) end
  -- UI-only calls LibTaxi captures as locals at load: the harness never opens a taxi map or presses a key
  E.hooksecurefunc = function() end
  E.IsControlKeyDown = function() return false end
  E.IsShiftKeyDown = function() return false end
  E.UnitGUID = function() return nil end
  E.NumTaxiNodes = function() return 0 end
  E.TaxiGetNodeSlot, E.TaxiNodeGetType, E.TaxiNodeName, E.TaxiNodePosition, E.TaxiNodeCost =
    function() end, function() end, function() end, function() end, function() end
  E.GetNumRoutes = function() return 0 end
  E.IsLoggedIn = function() return false end   -- HBD then skips its player-position timer
  E.GetLocale = function() return "enUS" end
  E.GetFramerate = function() return 60 end
  E.InCombatLockdown = function() return false end
  E.GetPlayerFacing = function() return 0 end

  -- frames / events: accepted and ignored (the harness never fires an event)
  local frame_mt = {__index = function(t, k) return function() end end}
  E.CreateFrame = function() return setmetatable({}, frame_mt) end
  E.CreateVector2D = function(x, y)
    return {x = x, y = y, GetXY = function(self) return self.x, self.y end}
  end
  E.C_Timer = {After = function() end, NewTimer = function() return {Cancel = function() end} end,
               NewTicker = function() return {Cancel = function() end} end}

  -- ZGV: the Zygor addon table. Real Zygor files are not loaded; only what the engine/LibTaxi touch is stubbed.
  local ZGV = loud("ZGV", {}, {LibRoverData = true, STARTUP_INTENSITY = true, DEV = true, FAILEDHEARTH = true})
  E.ZygorGuidesViewer = ZGV
  E.ZGV = ZGV
  ZGV.db = loud("ZGV.db", {
    profile = loud("ZGV.db.profile", {pathfinding = true, pathfinding_speed = 1, debug = false, debug_display = false, force_travel_cache = false, travel_do_full_linking_at_startup = false, debug_fake_darkiron = false,
      disable_travel_updates = true},   -- no live re-route while the harness ticks a finished search (item 687)
      {debug_librover_maxspeed = true, debug_librover_flightazeroth = true, debug_librover_flightnorthrend = true,
       debug_librover_flightpandaria = true, debug_librover_flightdraenor = true, debug_librover_flightlegion = true,
       debug_librover_flightbfa = true, debug_librover_flightsl = true, debug_librover_dragonriding = true}),
    char = {},                                   -- SavedVariables: a fresh character (no BakedCache, no house, no cantrip spots)
    global = loud("ZGV.db.global", {travelmode = 3, taxitimes = {}}),   -- taxitimes: LibTaxi:Startup (LibTaxi-1.0.lua:176)
  })
  ZGV.startups = {}
  ZGV.Modules = {Housing = {}}                 -- Housing.House == nil: the character owns no house
  ZGV.loading_screen_disabled = true
  ZGV.LIBROVER_MANAGED_STARTUP = false
  ZGV.Print = function(self, ...) H.log("ZGV:Print " .. tostring((select(1, ...)))) end
  ZGV.Error = function(self, ...) error("ZGV:Error " .. tostring((select(1, ...))), 0) end
  ZGV.Debug = function() end
  ZGV.ShowWaypoints = function() end
  ZGV.SendMessage = function() end
  ZGV.Pointer = loud("ZGV.Pointer", {PathFoundHandler = function() end, phasedMaps = {}, GetDefaultStepDist = function() return 5 end,
    SanitizePhase = function(_, map) return map end})   -- the real one returns map first (Pointer.lua:629-630)
  ZGV.AddMessageHandler = function() end   -- LibTaxi:Startup registers a gossip handler (LibTaxi-1.0.lua:149); no gossip here
  ZGV.DIR = "Interface\\AddOns\\ZygorGuidesViewer"   -- only builds a chat logo string (LibTaxi-1.0.lua:174)
  ZGV.Parser = loud("ZGV.Parser", {
    apply_colours = function(s) return s end,
    ConditionEnv = loud("ZGV.Parser.ConditionEnv", {}),
  })
  ZGV.InPhase = function(name)
    for _, p in ipairs(ctx.world.phases) do if p == name then return true end end
    return false
  end
  ZGV.OrderedPairs = function(t)
    local keys = {}
    for k in pairs(t) do keys[#keys + 1] = k end
    table.sort(keys, function(a, b)
      if type(a) == type(b) and (type(a) == "number" or type(a) == "string") then return a < b end
      return tostring(a) < tostring(b)
    end)
    local i = 0
    return function() i = i + 1 local k = keys[i] if k ~= nil then return k, t[k] end end
  end
  ZGV.TableKeys = function(t) local o = {} for k in pairs(t) do o[#o + 1] = k end return o end
  ZGV.ChainCall = function(obj) return setmetatable({}, {__index = function(_, k) return function(_, ...) obj[k](obj, ...) return _ end end}) end
  -- the real one (Functions.lua:655-663): iterate T through corofun's yields (LibTaxi's IterateCZNN yields c,z,n,node)
  local function CoroNext(w) local ok, a, b, c, d, e, f, g, h = coroutine.resume(w.coro, w.T) if not ok then return nil end return a, b, c, d, e, f, g, h end
  ZGV.CoroPairs = function(T, corofun) return CoroNext, {T = T, coro = coroutine.create(corofun)}, nil end
  E.C_Housing = loud("C_Housing", {GetVisitCooldownInfo = function() return nil end})   -- data_items.lua:258 captures it; no house in the profile
  -- no garrison in the profile: GetGarrisonInfo is nil as for a character without one (LibRover-1.0.lua:2172, and the
  -- Lunarfall portal {cond:} at data_transit.lua:2094 a taxi-linked route reaches since 713)
  E.C_Garrison = loud("C_Garrison", {GetGarrisonInfo = function() return nil end})
  E.C_HousingNeighborhood = loud("C_HousingNeighborhood", {GetNeighborhoodMapData = function() return {} end})   -- owns no plot
  E.BASE_MOVEMENT_SPEED = 7
  E.ERR_NEWTAXIPATH = "You have learned a new flight path."
  E.HOUSING_DASHBOARD_TELEPORT_TO_PLOT = "Teleport to Plot"
  E.HOUSING_DASHBOARD_RETURN = "Return"
  E.Enum = loud("Enum", {
    UIMapType = {Cosmos = 0, World = 1, Continent = 2, Zone = 3, Dungeon = 4, Micro = 5, Orphan = 6},
    GarrisonType = {Type_6_0 = 2, Type_6_0_Garrison = 2},
    HousingPlotOwnerType = {Self = 0, Other = 1},
  })
  E.GetText = function(s) return s end
  E.GetBuildInfo = function() return "12.1.0", "69933", "Oct 1 2026", 120100 end
  E.GetExpansionLevel = function() return 11 end
  -- the start's zone texts, measured in the client (`client-oracle zones`, the zones-<set>.json sidecar merged by
  -- harness.run_case); "" without it. LibRover's zonematch regions read them (LibRover-1.0.lua:2887-2890, item 687)
  local function zt(k) return function() local z = ctx.zones return z and z[k] or "" end end
  E.GetMinimapZoneText = zt("minizone")
  E.GetZoneText = zt("zone")
  E.GetRealZoneText = zt("realzone")
  E.GetSubZoneText = zt("subzone")
end

-- ---------------------------------------------------------------------------------------------------------------
function G.player()
  local p = ctx.player
  -- WoW's UnitPosition returns (game x = north, game y = west, z, map): TrinityCore order, which is the case's order
  E.UnitPosition = function() return ctx.start.x, ctx.start.y, ctx.start.z, ctx.start.map end
  E.C_UnitAuras = loud("C_UnitAuras", {GetPlayerAuraBySpellID = function(id)
    for _, a in ipairs(p.auras) do if a == tonumber(id) then return {spellId = a} end end
    return nil
  end})
  local function count(id) return tonumber(p.items[tostring(id)]) or 0 end
  E.C_Item = loud("C_Item", {GetItemCount = count, IsUsableItem = function(id) return count(id) > 0 end,
                             GetItemInfo = function(id) return "item" .. tostring(id) end})
  E.PlayerHasToy = function(id) return count(id) > 0 end   -- profile: a toy is an item with a count
  -- player.cooldowns (id -> remaining s) drives the item cooldown; {start, duration, enabled} as C_Container returns them
  E.C_Container = loud("C_Container", {GetItemCooldown = function(id)
    local r = tonumber(p.cooldowns[tostring(id)]) or 0
    if r > 0 then return E.GetTime(), r, 1 end
    return 0, 0, 1
  end})
  E.C_Traits = loud("C_Traits", {GetConfigIDByTreeID = function() return nil end})   -- no talent trees in the profile
  local function start_ui()
    local m, u, v = API.world_to_ui(ctx.start.map, ctx.start.x, ctx.start.y)
    return m, u, v
  end
  -- s4a "fixed defaults" (docs/librover-port.md section 10): on the ground, not on a taxi, not flying, nothing mounted
  E.UnitOnTaxi, E.IsFlying, E.IsSubmerged, E.IsSwimming, E.IsIndoors =
    function() return false end, function() return false end, function() return false end, function() return false end, function() return false end
  E.GetUnitSpeed = function() return 0, 7, 7, 4.72 end         -- standing; run, fly, swim
  E.C_PlayerInfo = loud("C_PlayerInfo", {GetGlidingInfo = function() return false end})
  -- the nearest inn node to the bound point (same map) names the bind location; resolved lazily, the node list exists after startup
  E.GetBindLocation = function()
    local best, bd
    for _, node in ipairs(E.LibRover.nodes.inn) do
      if not node.garrlevel then
        local m, wx, wy = API.ui_to_world(node.m, node.x, node.y)
        if m == p.bind.map then
          local d = (wx - p.bind.x) ^ 2 + (wy - p.bind.y) ^ 2
          if not bd or d < bd then best, bd = node, d end
        end
      end
    end
    return best and best.name or "Unknown"
  end
  local ZGV = E.ZygorGuidesViewer
  ZGV.GetPlayerPreciseLevel = function() return p.level end
  local function has_aura(spell)
    for _, a in ipairs(p.auras) do if a == tonumber(spell) then return true end end
    return false
  end
  -- ZGV.Parser.ConditionEnv: the data conds' helper functions. Covenants are not in the profile: all false.
  local CE = E.ZygorGuidesViewer.Parser.ConditionEnv
  CE.hasbuff = has_aura
  CE.haveq = function(...)   -- Parser.lua:664: quest in the log (profile active_quests); ids only, no ranges
    for i = 1, select("#", ...) do local id = tonumber((select(i, ...))) for _, q in ipairs(p.active_quests) do if q == id then return true end end end
    return false
  end
  -- ZygorGuidesViewer.lua:3098 without the cache: race / class / faction / "race class" token compare, "!" negates
  ZGV.RaceClassMatch = function(self, fit)
    if type(fit) == "table" then for _, v in ipairs(fit) do if ZGV:RaceClassMatch(v) then return true end end return false end
    fit = fit:upper()
    local neg = fit:sub(1, 1) == "!"
    if neg then fit = fit:sub(2) end
    fit = fit:gsub("UNDEAD", "SCOURGE"):gsub("LFDRAENEI", "LIGHTFORGEDDRAENEI"):gsub("HMTAUREN", "HIGHMOUNTAINTAUREN"):gsub("ZTROLL", "ZANDALARITROLL")
    local race, class, faction = p.race:upper(), p.class:upper(), p.faction:upper()
    local ret = race == fit or class == fit or faction == fit or race .. " " .. class == fit
    if neg then return not ret end
    return ret
  end
  CE.questactive = function(id) for _, q in ipairs(p.active_quests) do if q == id then return true end end return false end
  -- ZGV:FindEvent / ZGV.WorldEventIDs / ZGV.F.GetSecondsFromTime are the addon's own source, extracted and compiled
  -- unchanged (see G.world, load_addon_source); isevent is Parser.lua:583 verbatim in meaning
  CE.isevent = function(eventname) return ZGV:FindEvent(eventname) end
  ZGV.GetReputation = function() return {standing = 4} end   -- reputation is not in the profile: neutral, a new character's standing (Node.lua:351 gates on >=3; item 687)
  E.UnitChromieTimeID = function() return 0 end
  -- Parser.lua completedq / completedallq, numeric ids only (data conds use no objective ids); anything else is loud
  local function qdone(id)
    if not tonumber(id) then error("UNSTUBBED: ConditionEnv.completedq with non-numeric id " .. tostring(id), 0) end
    return E.C_QuestLog.IsQuestFlaggedCompleted(tonumber(id))
  end
  CE.completedq = function(...) for i = 1, select("#", ...) do if qdone((select(i, ...))) then return true end end return false end
  CE.completedallq = function(...) for i = 1, select("#", ...) do if not qdone((select(i, ...))) then return false end end return true end
  CE.readyq = function() return false end
  CE.achieved = function() return false end                 -- achievements are not in the profile
  CE.vaultextrataxis = function() return false end           -- Parser.lua:1490 = traitknown(...): no talent trees in the profile
  ZGV.IsLegionBoatLock = function() return false end
  ZGV.IsLegionOn = function() return qdone(44663) or p.level >= 50 end   -- ZygorGuidesViewer.lua:5905, verbatim logic
  ZGV.IsPOIActive = function() return false end   -- ZygorGuidesViewer.lua:5752 reads area POIs: none in the profile (item 687)
  E.C_Reputation = loud("C_Reputation", {GetFactionDataByID = function(id)   -- reputation is not in the profile: every faction neutral, as a new character
    return {name = "faction" .. tostring(id), description = "", reaction = 4, currentReactionThreshold = 0, nextReactionThreshold = 0,
            currentStanding = 0, atWarWith = false, canToggleAtWar = false, isHeader = false, isCollapsed = false,
            isHeaderWithRep = false, isWatched = false, isChild = false, factionID = id, hasBonusRepGain = false}
  end})
  CE.indoors = function() return false end
  CE.covenantfeature = function() return 0 end              -- covenant feature rank (Transport Network): no covenant in the profile
  for _, c in ipairs{"NightFae", "Venthyr", "Necrolord", "Kyrian"} do CE[c] = false end
  E.GetInstanceInfo = function() return "", "none", 0, "", 0, 0, false, ctx.start.map end
  E.UnitName = function() return "Harness" end
  E.UnitLevel = function() return p.level end
  E.UnitFactionGroup = function() return p.faction end
  E.UnitRace = function() return p.race, p.race end
  E.UnitClass = function() return p.class, string.upper(p.class) end
  E.IsSpellKnown = function(id) for _, s in ipairs(p.known_spells) do if s == id then return true end end return false end
  E.C_QuestLog = loud("C_QuestLog", {
    IsQuestFlaggedCompleted = function(id) for _, q in ipairs(p.completed_quests) do if q == id then return true end end return false end,
    IsOnQuest = function(id) for _, q in ipairs(p.active_quests) do if q == id then return true end end return false end,   -- LibRover PlayerIsOnQuest
    GetLogIndexForQuestID = function(id) for i, q in ipairs(p.active_quests) do if q == id then return i end end return nil end,   -- data.lua:1845 cond (item 687)
  })
  E.IsQuestFlaggedCompleted = E.C_QuestLog.IsQuestFlaggedCompleted
end

-- ---------------------------------------------------------------------------------------------------------------
-- compile one top-level declaration of an addon source file, unchanged, into E (pattern = start of the declaration,
-- terminator = the line that closes it)
local function load_addon_source(file, start_pat, end_pat)
  local text = H.read_addon_file(file)
  local a = assert(text:find(start_pat), "addon source not found: " .. start_pat)
  local _, b = assert(text:find(end_pat, a))
  local chunk = assert(loadstring(text:sub(a, b), "@" .. file .. ":" .. start_pat))
  setfenv(chunk, E)
  chunk()
end

function G.world()
  local ZGV = E.ZygorGuidesViewer
  local w = ctx.world
  local p = ctx.player
  -- world.time_utc drives the calendar and GetServerTime. os.time/os.date use one local zone on both sides, so the
  -- start/end offsets FindEvent compares are exact whatever the host zone is.
  local Y, M, D, h, mi, s = w.time_utc:match("^(%d+)-(%d+)-(%d+)T(%d+):(%d+):(%d+)")
  local now_tbl = {year = tonumber(Y), month = tonumber(M), day = tonumber(D), hour = tonumber(h), min = tonumber(mi), sec = tonumber(s)}
  local now_s = os.time(now_tbl)
  E.GetServerTime = function() return now_s end
  local function caltime(t)   -- a C_DateAndTime / calendar time table (what ZGV.F.GetSecondsFromTime reads)
    local d = os.date("*t", t)
    return {year = d.year, month = d.month, monthDay = d.day, hour = d.hour, minute = d.min, weekday = d.wday}
  end
  E.C_DateAndTime = loud("C_DateAndTime", {GetCurrentCalendarTime = function() return caltime(now_s) end})
  -- every world.active_events name is a running HOLIDAY event from a day ago to a day ahead; events are NOT derived
  -- from game_event dates or the DB (item 681 decision)
  local ids = {}
  load_addon_source("ZygorGuidesViewer.lua", "ZGV%.WorldEventIDs *= *{", "\n}")
  for id, nm in pairs(ZGV.WorldEventIDs) do ids[nm] = id end
  E.C_Calendar = loud("C_Calendar", {
    GetNumDayEvents = function() return #w.active_events end,
    GetDayEvent = function(_, _, i)
      local name = w.active_events[i]
      return {calendarType = "HOLIDAY", title = name, eventID = ids[name:upper()],
              startTime = caltime(now_s - 86400), endTime = caltime(now_s + 86400)}
    end,
  })
  ZGV.F = rawget(ZGV, "F") or loud("ZGV.F", {})
  load_addon_source("Functions.lua", "function ZGV%.F%.GetSecondsFromTime", "\nend")
  ZGV.IsSecret = function() return false end                    -- Functions.lua:2563 guards retail secret values: none here
  load_addon_source("ZygorGuidesViewer.lua", "function ZGV:FindEvent", "\nend")
  -- cooldowns: player.cooldowns (spell or item-spell id -> remaining seconds); remaining 0/absent = ready
  local function cooldown(id)
    local r = tonumber(p.cooldowns[tostring(id)]) or 0
    if r > 0 then return {startTime = E.GetTime(), duration = r, isEnabled = true, modRate = 1} end
    return {startTime = 0, duration = 0, isEnabled = true, modRate = 1}
  end
  E.C_Spell = loud("C_Spell", {
    GetSpellCooldown = cooldown,
    GetSpellInfo = function(id) return {name = "spell" .. tostring(id), spellID = id, iconID = 0} end,
  })
  E.GetAchievementInfo = function(id) return id, "achievement" .. tostring(id), 0, false end   -- not in the profile: never earned
  E.C_EventUtils = loud("C_EventUtils", {IsEventValid = function() return false end})
end

-- ---------------------------------------------------------------------------------------------------------------
-- maps: UiMap <-> world yards. World coordinates are TrinityCore order {x north, y west}; a UiMap position is
-- (u, v) fractions, u left->right (world y decreasing), v top->bottom (world x decreasing).
local function primary(uiMapID)
  local list = H.assign[uiMapID]
  return list and list[1]
end

local function ui_to_world(uiMapID, u, v)
  local a = primary(uiMapID)
  if not a then return nil end
  local fu = (u - a.umin_x) / (a.umax_x - a.umin_x)
  local fv = (v - a.umin_y) / (a.umax_y - a.umin_y)
  return a.map, a.rmax_x - fv * (a.rmax_x - a.rmin_x), a.rmax_y - fu * (a.rmax_y - a.rmin_y)
end
API.ui_to_world = ui_to_world

-- The UiMap a world point is "in". The real client knows by terrain area; the harness has only the assignment boxes,
-- which overlap. Rule (NOTES.md): candidates = zone/dungeon-type maps on that map whose box holds the point;
-- 1. drop a candidate whose box contains every other candidate's (the Great Sea, a continent-sized background zone);
-- 2. if some candidate's box lies inside another's (Ironforge inside Dun Morogh) only those inner ones stay;
-- 3. the candidate whose box centre is nearest (as a fraction of its size) wins (Blasted Lands over Swamp of Sorrows).
-- 4. no zone/dungeon terrain box holds the point (item 687): fall back, in order, to an orphan-type map's box (Mardum
--    672 on map 1481), a zone/dungeon WMO-group box (Oribos 1670, assigned only by WMO), then a continent's box.
-- 0. the case's own start/dest with a client-measured UiMap (case.uimaps, the harness' uimaps sidecar; item 687):
--    that map, fractions from its assignment box - the harness follows the client's choice there.
local function world_to_ui_heuristic(map, x, y)
  local function collect(types, wmo)
    local out = {}
    for id, list in pairs(H.assign) do
      local u = H.uimap[id]
      if u and u.system == 0 and types[u.type] then
        for _, a in ipairs(list) do
          if a.map == map and (a.wmo == 0) ~= (wmo or false) and x >= a.rmin_x and x <= a.rmax_x and y >= a.rmin_y and y <= a.rmax_y then
            out[#out + 1] = {id = id, a = a}
          end
        end
      end
    end
    return out
  end
  local cands = collect({[3] = true, [4] = true})
  if #cands == 0 then cands = collect({[6] = true}) end
  if #cands == 0 then cands = collect({[3] = true, [4] = true}, true) end
  if #cands == 0 then cands = collect({[2] = true}) end
  if #cands == 0 then return nil end
  local function contains(o, i)
    return o.a.rmin_x <= i.a.rmin_x and o.a.rmax_x >= i.a.rmax_x and o.a.rmin_y <= i.a.rmin_y and o.a.rmax_y >= i.a.rmax_y
  end
  local kept = {}
  for _, c in ipairs(cands) do
    local all = #cands > 1
    for _, o in ipairs(cands) do if o ~= c and not contains(c, o) then all = false break end end
    if not all then kept[#kept + 1] = c end
  end
  cands = #kept > 0 and kept or cands
  local inner = {}
  for _, c in ipairs(cands) do
    for _, o in ipairs(cands) do if o ~= c and contains(o, c) and not contains(c, o) then inner[#inner + 1] = c break end end
  end
  if #inner > 0 then cands = inner end
  local best, bd
  for _, c in ipairs(cands) do
    local a = c.a
    local fx = (x - (a.rmin_x + a.rmax_x) / 2) / (a.rmax_x - a.rmin_x)
    local fy = (y - (a.rmin_y + a.rmax_y) / 2) / (a.rmax_y - a.rmin_y)
    local d = math.max(math.abs(fx), math.abs(fy))
    if not bd or d < bd or (d == bd and c.id < best.id) then best, bd = c, d end
  end
  local a = primary(best.id)
  local fv = (a.rmax_x - x) / (a.rmax_x - a.rmin_x)
  local fu = (a.rmax_y - y) / (a.rmax_y - a.rmin_y)
  return best.id, a.umin_x + fu * (a.umax_x - a.umin_x), a.umin_y + fv * (a.umax_y - a.umin_y)
end

function API.world_to_ui(map, x, y)
  local m = ctx.uimaps
  local id = m and ((ctx.start and map == ctx.start.map and x == ctx.start.x and y == ctx.start.y and m.start)
    or (ctx.dest and map == ctx.dest.map and x == ctx.dest.x and y == ctx.dest.y and m.dest))
  local a = id and primary(id)
  if a and a.map == map then
    local fv = (a.rmax_x - x) / (a.rmax_x - a.rmin_x)
    local fu = (a.rmax_y - y) / (a.rmax_y - a.rmin_y)
    return id, a.umin_x + fu * (a.umax_x - a.umin_x), a.umin_y + fv * (a.umax_y - a.umin_y)
  end
  return world_to_ui_heuristic(map, x, y)
end

function G.maps()
  start_ui_map = function() return API.world_to_ui(ctx.start.map, ctx.start.x, ctx.start.y) end
  local function info(id)
    local u = H.uimap[id]
    if not u then return nil end
    return {mapID = id, name = u.name, mapType = u.type, parentMapID = u.parent, flags = u.flags}
  end
  E.C_Map = loud("C_Map", {
    GetMapInfo = info,
    GetMapChildrenInfo = function(parent)
      local out = {}
      for _, id in ipairs(H.children[parent] or {}) do out[#out + 1] = info(id) end
      return out
    end,
    GetBestMapForUnit = function() return (start_ui_map()) end,
    GetPlayerMapPosition = function()
      local m, u, v = start_ui_map()
      return m and E.CreateVector2D(u, v) or nil
    end,
    GetMapLevels = function(id)
      local u = H.uimap[id]
      if u and u.minlevel then return u.minlevel, u.maxlevel, 0, 0 end
    end,
    GetMapGroupID = function() return nil end,
    GetMapGroupMembersInfo = function() return nil end,
    GetWorldPosFromMapPos = function(id, vec)
      local m, x, y = ui_to_world(id, vec.x, vec.y)
      if not m then return nil end
      return m, E.CreateVector2D(x, y)
    end,
    GetMapWorldSize = function(id)
      local a = primary(id)
      if not a then return 0, 0 end
      local width = (a.rmax_y - a.rmin_y) / (a.umax_x - a.umin_x)
      local height = (a.rmax_x - a.rmin_x) / (a.umax_y - a.umin_y)
      return width, height
    end,
  })
end

-- ---------------------------------------------------------------------------------------------------------------
function G.maps2()
  local ZGV = E.ZygorGuidesViewer
  ZGV.CurrentMapID = (start_ui_map())   -- the addon keeps it at the player's best map; port conds read it (item 687)
  ZGV.GetCurrentMapID = function() return (start_ui_map()) or 0 end   -- MapCoords.lua:229
  local cache = {}
  ZGV.GetMapInfo = function(id)
    if not id then return end
    if cache[id] == nil then cache[id] = E.C_Map.GetMapInfo(id) or false end
    return cache[id] or nil
  end
  ZGV.GetMapContinent = function(id)
    local info = ZGV.GetMapInfo(id)
    while info do
      if info.mapType == 4 then return info.mapID, "dungeon"
      elseif info.mapType == 6 then return info.mapID, "orphan"
      elseif info.mapType == 2 then return info.mapID, info.name end
      info = ZGV.GetMapInfo(info.parentMapID)
    end
    return id, "Unknown continent"
  end
  ZGV.GetMapFloorNameByID = function(id) local i = ZGV.GetMapInfo(id) return i and i.name end
  ZGV.GetItemInfo = function(self, id) return "item" .. tostring(id) end            -- ZGV:GetItemInfo(id): titles only
  ZGV.Localizers = loud("ZGV.Localizers", {GetQuestData = function() return nil end,     -- quest/NPC names: titles only
                                           GetTranslatedNPC = function(self, id, name) return name end})
  ZGV.GetMapNameByID = function(id) local i = ZGV.GetMapInfo(id) return i and i.name end
  -- MapCoords: MAPDATA[uiMap] = {instance, left, top, width, height} straight from HBD's table (same numbers);
  -- Mdist is MapCoords.lua:378 verbatim in meaning (flat straight-line yards, nil across continents)
  local MAPDATA = setmetatable({}, {__index = function(t, id)
    local d = ZGV.HBD and ZGV.HBD.mapData[id]
    if d and d[1] ~= 0 and d[2] ~= 0 then
      local row = {d.instance, d[3], d[4], d[1], d[2]}
      rawset(t, id, row)
      return row
    end
  end})
  local function Mdist(map1, x1, y1, map2, x2, y2, keepSquared)
    local dm1 = MAPDATA[map1]
    if not dm1 or not x1 or not x2 then return nil, nil, nil, "err, no start" end
    local dx, dy
    if map1 == map2 then
      dx, dy = (x1 - x2) * dm1[4], (y1 - y2) * dm1[5]
    else
      local dm2 = MAPDATA[map2]
      if not dm2 then return nil, nil, nil, "err, dest unknown" end
      if dm1[1] ~= dm2[1] then return nil, nil, nil, "err, diff continent", dm1[1], dm2[1] end
      dx = (dm2[2] - dm2[4] * x2) - (dm1[2] - dm1[4] * x1)
      dy = (dm2[3] - dm2[5] * y2) - (dm1[3] - dm1[5] * y1)
    end
    if keepSquared then return dx * dx + dy * dy, dx, dy end
    return math.sqrt(dx * dx + dy * dy), dx, dy
  end
  ZGV.MapCoords = loud("ZGV.MapCoords", {MAPDATA = MAPDATA, Mdist = Mdist})
end

-- engine link mode -> route schema kind (docs/librover-port.md s5 "Kind mapping"). An unmapped mode is an error, not a guess.
local KIND = {walk = "walk", fly = "fly", swim = "walk", portal = "portal", courtesy = "portal", teleport = "portal", mole = "portal",
  ship = "ship", ferry = "ship", zeppelin = "zeppelin", tram = "tram", taxi = "taxi",
  spell = "spell", astralrecall = "spell", mageteleport = "spell",
  useitem = "item", ghearth = "item", dhearth = "item", whistle = "item", hearth = "hearth"}

local function clean(text)
  text = tostring(text or ""):gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("\n", " / "):gsub("\r", "")
  return text
end

function API.encode_route(case, outcome, results)
  if outcome ~= "success" then return {found = false, total_cost_s = 0, hops = {}} end
  local function pos(node, i)
    if i == 1 then return {map = case.start.map, x = case.start.x, y = case.start.y, z = case.start.z} end
    if i == #results then return {map = case.dest.map, x = case.dest.x, y = case.dest.y, z = case.dest.z} end
    local m, x, y = API.ui_to_world(node.m, node.x, node.y)
    if not m then error("node " .. i .. " has no world position (UiMap " .. tostring(node.m) .. ")", 0) end
    return {map = m, x = x, y = y, z = 0}      -- z is not recoverable from UiMap coordinates
  end
  local hops = {}
  for i = 2, #results do
    local node, prev = results[i], results[i - 1]
    local mode = node.link and node.link.mode
    local kind = KIND[mode]
    if not kind then error("UNMAPPED link mode '" .. tostring(mode) .. "' at node " .. i .. " (" .. clean(node.text) .. ")", 0) end
    hops[#hops + 1] = {kind = kind, content_key = nil, title = clean(node.text), src = pos(prev, i - 1), dst = pos(node, i),
                       cost_s = math.max(0, (node.cost or 0) - (prev.cost or 0)), interior = H.uimap[node.m] and (H.uimap[node.m].type == 4 or H.uimap[node.m].type == 6)}
  end
  -- An instance transit (Deeprun Tram: portal in, walk inside, portal out) is one hop from the entrance to the exit,
  -- reported with the entering hop's kind, title and src. HARNESS --raw-instances keeps every hop (NOTES.md).
  if not H.raw_instances then
    local merged, i = {}, 1
    while i <= #hops do
      local h = hops[i]
      if h.interior then
        local j = i
        while j < #hops and hops[j].interior do j = j + 1 end
        local last = hops[j]
        local cost = 0
        for k = i, j do cost = cost + hops[k].cost_s end
        merged[#merged + 1] = {kind = h.kind, content_key = nil, title = h.title, src = h.src, dst = last.dst, cost_s = cost}
        i = j + 1
      else
        merged[#merged + 1] = h
        i = i + 1
      end
    end
    hops = merged
  end
  for _, h in ipairs(hops) do h.interior = nil end
  return {found = true, total_cost_s = results[#results].cost or 0, hops = hops}
end

function G.taxi() end

-- hooks run between file loads (harness plan) -------------------------------------------------------------------
function API.hooks.stub_libs()
  local LibStub = E.LibStub
  local timer = LibStub:NewLibrary("AceTimer-3.0", 1)
  function timer:Embed(target) target.ScheduleTimer, target.ScheduleRepeatingTimer, target.CancelTimer = self.ScheduleTimer, self.ScheduleRepeatingTimer, self.CancelTimer end
  function timer.ScheduleTimer() return {} end
  function timer.ScheduleRepeatingTimer() return {} end
  function timer.CancelTimer() end
  local bz = LibStub:NewLibrary("LibBabble-SubZone-3.0", 1)
  local identity = setmetatable({}, {__index = function(_, k) return k end})
  function bz:GetUnstrictLookupTable() return identity end
  function bz:GetLookupTable() return identity end
  function bz:GetReverseLookupTable() return identity end
end
function API.hooks.before_hbd() end
function API.hooks.after_hbd()
  E.ZygorGuidesViewer.HBD = E.LibStub("HereBeDragons-ZGV")
end

-- driver --------------------------------------------------------------------------------------------------------
function API.drive(case)
  local Lib = E.LibRover
  Lib.UpdateConfig = function(self) for k, v in pairs(ctx.config) do self.cfg[k] = v end end
  -- LibTaxi:Startup (LibTaxi-1.0.lua:131-183), which the addon runs before LibRover's startup thread reaches
  -- InitializeTaxis (ZygorGuidesViewer.lua:824): its MergeData gives each taxi node its taxinodeID and taxicosts (:927),
  -- the neighbour table LibRover links taxis by (LibRover-1.0.lua:1197-1201). The real Startup runs (it also sets the
  -- file's ZGV/LibRover locals); its UI-only steps (open-map import, map/taxi hooks) are no-ops here. The save starts
  -- empty (a fresh SavedVariables), so MarkKnownTaxis leaves known nil; known ids are marked below.
  local LT = E.LibStub("LibTaxi-1.0")
  for _, m in ipairs{"ImportTaxiDataFromGame", "HookMapChange", "HookTaxiAborts", "HookTakeTaxiNode"} do LT[m] = function() end end
  LT:Startup({})
  Lib:DoStartup()
  local frames = 0
  while Lib.startup_thread do
    Lib:StartupStep(50)
    frames = frames + 1
    if frames > 200000 then error("startup did not finish", 0) end
  end
  -- player.known_taxi_nodes (TaxiNodes ids): a taxi node's .known is what LibRover_Node:IsTaxiKnown reads (Node.lua:346).
  -- LibTaxi's own source of it is a scan of the open taxi map (not run here), so the harness sets known=true on the listed
  -- ids' nodes (LibTaxi data taxinodeID) and leaves every other node unscanned (nil = "maybe", as a fresh character).
  -- A node matches by taxinodeID (set in LibTaxi data for some) or, failing that, by the name before the comma of the
  -- DB2 TaxiNodes row ("Stormwind, Elwynn" -> "Stormwind"): a heuristic, as LibTaxi's own matching (LibTaxi.lua:899) is.
  local known, byname, marked = {}, {}, 0
  for _, id in ipairs(ctx.player.known_taxi_nodes) do
    known[id] = true
    local row = H.taxi[id]
    if row and row.name then byname[(row.name:match("^([^,]+)")):lower()] = true end
  end
  for _, node in ipairs(Lib.nodes.taxi) do
    if (node.taxinodeID and known[node.taxinodeID]) or (node.name and byname[node.name:lower()]) then node.known = true marked = marked + 1 end
  end
  H.log("known taxi nodes marked " .. marked .. "/" .. #ctx.player.known_taxi_nodes)
  local tlinks, tcosts = 0, 0
  for _, node in ipairs(Lib.nodes.taxi) do
    if node.taxicosts then tcosts = tcosts + 1 end
    for _, np in ipairs(node.n or {}) do if np[2] and np[2].mode == "taxi" then tlinks = tlinks + 1 end end
  end
  H.log("taxi nodes " .. #Lib.nodes.taxi .. " taxi links " .. tlinks .. " with-taxicosts " .. tcosts)
  H.log("startup frames " .. frames .. " ready=" .. tostring(Lib.ready))

  local bm, bu, bv = API.world_to_ui(case.dest.map, case.dest.x, case.dest.y)
  -- the UiMap + fractions chosen for start and dest; the client oracle reports its own as rpoll ui (item 687)
  local sm, su, sv = API.world_to_ui(case.start.map, case.start.x, case.start.y)
  H.log(string.format("ui start %s %s %s dest %s %s %s", tostring(sm), su and string.format("%.4f", su) or "-", sv and string.format("%.4f", sv) or "-",
    tostring(bm), bu and string.format("%.4f", bu) or "-", bv and string.format("%.4f", bv) or "-"))
  if not bm then error("dest has no UiMap: " .. case.dest.map .. " " .. case.dest.x .. "," .. case.dest.y, 0) end
  -- a start with no UiMap is FindPath's own "no start location" failure (the client reports it and returns too):
  -- found:false, not a crash in its C_Scenario/GetPlayerFacing report path (item 687)
  if not API.world_to_ui(case.start.map, case.start.x, case.start.y) then
    H.log("start has no UiMap: " .. case.start.map .. " " .. case.start.x .. "," .. case.start.y .. " -> found:false")
    return API.encode_route(case, "failure")
  end
  local outcome, results, reason
  Lib:FindPath(0, 0, 0, bm, bu, bv, function(code, res, data, why)
    if code == "success" or code == "failure" then outcome, results, reason = code, res, why end
  end, {})
  local ticks = 0
  while not outcome and ticks < 200000 do
    Lib:OnUpdate(1 / 60)
    ticks = ticks + 1
  end
  H.log("search ticks " .. ticks .. " outcome=" .. tostring(outcome) .. " reason=" .. tostring(reason))
  API.last_results = results
  return API.encode_route(case, outcome, results)
end

return G
