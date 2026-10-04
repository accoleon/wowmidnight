-------------------------------------------------------------------------------
-- WowTestHarness / Modules/QueueProbe.lua   (slice deadmines-queuefix)
--
-- WHY: the headless client has no pointer, so the Dungeon Finder row click -
-- the only thing that fills the queue frame's selection, which JoinLFG reads -
-- can never happen. This module locates the row frames, records what they are
-- (name, kind, text, checked, scripts, parent, Lua fields) and tries the queue
-- sequence WITHOUT a pointer, recording GetLFGInfoServer/GetLFGMode after each
-- step. Results ride the harness's existing saved JSON: records in bucket
-- "probes" with event="QSCAN" / "QTRY" / "QJOIN". Read them with
--   ./client.sh <slice> addon dump        (which runs /wth dump + /reload)
--
-- Install (slice-local, never root tooling): copy this file to
--   <client>/_retail_/Interface/AddOns/WowTestHarness/Modules/QueueProbe.lua
-- and add the same line to that addon's .toc, after Modules/LFG.lua.
-------------------------------------------------------------------------------

local ADDON_NAME, WTH = ...

local QP = {}
WTH.QueueProbe = QP

-- Frame roots the modern Group Finder lives under, and the needles used to
-- sweep _G for anything else that could be a row/button.
local ROOTS = { "PVEFrame", "GroupFinderFrame", "LFGQueueFrame", "ScenarioQueueFrame", "LFGListFrame" }
local NEEDLES = { "QueueFrame", "DungeonButton", "LFGDungeon", "SpecificDungeon", "GroupFinder", "LFGQueue", "LFGList" }
-- Lua fields a FrameXML row carries the dungeon id in, in this client family.
local FIELD_HINTS = { "lfgID", "LFGID", "LFGDungeonID", "dungeonID", "DungeonID", "dungeonId", "id", "ID" }

local MAX_WALK_NODES = 600

local function sc(fn, ...)
	local ok, v = pcall(fn, ...)
	if ok then return v end
	return nil
end

local function luaFields(f)
	local out = {}
	pcall(function()
		for k, v in pairs(f) do
			if type(k) == "string" then
				local tv = type(v)
				if tv == "string" or tv == "number" or tv == "boolean" then
					out[#out + 1] = tostring(k) .. "=" .. tostring(v)
				elseif tv == "table" then
					out[#out + 1] = tostring(k) .. "=<table>"
				elseif tv == "function" then
					out[#out + 1] = tostring(k) .. "=<function>"
				end
			end
		end
	end)
	table.sort(out)
	if #out > 80 then
		local trimmed = {}
		for i = 1, 80 do trimmed[i] = out[i] end
		trimmed[#trimmed + 1] = "..." .. tostring(#out - 80) .. " more"
		return trimmed
	end
	return out
end

local function frameInfo(f)
	if not WTH.IsWidget(f) then return nil end
	local rec = {}
	rec.name = sc(function() return f:GetName() end)
	rec.kind = sc(function() return f:GetObjectType() end)
	rec.text = sc(function()
		local t = f:GetText()
		if type(t) == "string" and t ~= "" then return t end
		return nil
	end)
	rec.checked = sc(function() return f:GetChecked() end)
	rec.enabled = sc(function() return f:IsEnabled() end)
	rec.shown = sc(function() return f:IsShown() end)
	rec.protected = sc(function() return f:IsProtected() end)
	rec.onClick = sc(function() return f:GetScript("OnClick") ~= nil end)
	rec.onMouseDown = sc(function() return f:GetScript("OnMouseDown") ~= nil end)
	rec.onEnter = sc(function() return f:GetScript("OnEnter") ~= nil end)
	rec.parent = sc(function()
		local p = f:GetParent()
		if p then return p:GetName() end
		return nil
	end)
	rec.fields = WTH.Arr(luaFields(f))
	return rec
end

-- Breadth-first collection of every widget under `root` (bounded).
local function collect(root, maxDepth, out, seen, rootName)
	local queue, count = { { root, 0 } }, 0
	while #queue > 0 and count < MAX_WALK_NODES do
		local node = table.remove(queue, 1)
		local f, d = node[1], node[2]
		if WTH.IsWidget(f) and not seen[f] then
			seen[f] = true
			count = count + 1
			local info = frameInfo(f)
			if info then
				info.depth = d
				info.root = rootName
				out[#out + 1] = info
			end
			if d < maxDepth then
				local n = sc(function() return f:GetNumChildren() end) or 0
				for c = 1, math.min(tonumber(n) or 0, 150) do
					local ch = sc(function() return select(c, f:GetChildren()) end)
					if ch then queue[#queue + 1] = { ch, d + 1 } end
				end
			end
		end
	end
end

local function globalsMatching()
	local names = {}
	for k in pairs(_G) do
		if type(k) == "string" then
			for n = 1, #NEEDLES do
				if string.find(k, NEEDLES[n], 1, true) then
					names[#names + 1] = k
					break
				end
			end
		end
	end
	table.sort(names)
	return names
end

local function snapshot()
	local out = {}
	out.info = WTH.Call("GetLFGInfoServer", 1).formatted
	out.mode = WTH.Call("GetLFGMode", 1).formatted
	out.roles = WTH.Call("GetLFGRoles").formatted
	out.proposal = WTH.Call("GetLFGProposal").formatted
	return out
end

local function newRecord(event)
	WTH.state.seq = WTH.state.seq + 1
	return {
		seq = WTH.state.seq,
		origin = "probe",
		phase = "manual",
		delay = 0,
		event = event,
		t = WTH.Now(),
	}
end

-------------------------------------------------------------------------------
-- /wth qscan - dump the Dungeon Finder frame tree into the saved JSON
-------------------------------------------------------------------------------
WTH.RegisterCommand("qscan", "dump the Dungeon Finder frame tree (names, fields, scripts) into the saved JSON", function()
	local rec = newRecord("QSCAN")
	rec.rootsPresent = WTH.Arr()
	rec.frames = WTH.Arr()
	rec.globals = WTH.Arr()
	local seen = {}
	for i = 1, #ROOTS do
		local r = rawget(_G, ROOTS[i])
		if WTH.IsWidget(r) then
			rec.rootsPresent[#rec.rootsPresent + 1] = ROOTS[i]
			collect(r, 10, rec.frames, seen, ROOTS[i])
		end
	end
	local names = globalsMatching()
	for i = 1, #names do
		local g = rawget(_G, names[i])
		local entry = { name = names[i], kind = type(g) }
		if WTH.IsWidget(g) then
			local info = frameInfo(g)
			if info then
				entry.text = info.text
				entry.checked = info.checked
				entry.shown = info.shown
				entry.onClick = info.onClick
				entry.fields = info.fields
			end
		end
		rec.globals[#rec.globals + 1] = entry
	end
	WTH.AddRecord("probes", rec, WTH.maxProbes)
	WTH.MarkDirty(true)
	WTH.Print(string.format("qscan: %d root(s) present, %d frame(s), %d global name(s)",
		#rec.rootsPresent, #rec.frames, #rec.globals))
end)

-------------------------------------------------------------------------------
-- /wth qtry <dungeonId> - try every pointer-free selection route, in order,
-- recording GetLFGInfoServer after each step
-------------------------------------------------------------------------------
WTH.RegisterCommand("qtry", "try the pointer-free queue sequence for a dungeon id (e.g. /wth qtry 6)", function(arg)
	local id = tonumber(string.match(tostring(arg or ""), "%d+"))
	if not id then
		WTH.Print("qtry: give a dungeon id, e.g. /wth qtry 6")
		return
	end
	local rec = newRecord("QTRY")
	rec.dungeonId = id
	rec.steps = WTH.Arr()
	local function step(label)
		local s = snapshot()
		s.label = label
		rec.steps[#rec.steps + 1] = s
	end

	step("baseline")
	step("GetLFGDungeonInfo(" .. id .. ")=" .. tostring(WTH.Call("GetLFGDungeonInfo", id).formatted))

	pcall(SetLFGDungeon, id)
	step("after SetLFGDungeon(" .. id .. ")")
	pcall(SetLFGDungeonEnabled, id, true)
	step("after SetLFGDungeonEnabled(" .. id .. ", true)")
	pcall(SetLFGRoles, false, false, true)
	step("after SetLFGRoles(false,false,true)")

	-- Find candidate rows anywhere under the queue roots (and matching globals).
	local seen, widgets = {}, {}
	for i = 1, #ROOTS do
		local r = rawget(_G, ROOTS[i])
		if WTH.IsWidget(r) then collect(r, 10, widgets, seen, ROOTS[i]) end
	end
	-- collect() records info tables; we need the widgets again for handlers.
	local candidates, candidateInfo = {}, WTH.Arr()
	local function consider(f)
		if not WTH.IsWidget(f) or seen[f] == "considered" then return end
		seen[f] = "considered"
		local t = sc(function()
			local x = f:GetText()
			if type(x) == "string" then return x end
			return nil
		end)
		local fieldHit = false
		pcall(function()
			for j = 1, #FIELD_HINTS do
				local v = f[FIELD_HINTS[j]]
				if v ~= nil and tonumber(v) == id then fieldHit = true end
			end
		end)
		local nameHit = type(t) == "string" and string.find(string.lower(t), "deadmine", 1, true) ~= nil
		if fieldHit or nameHit then
			local info = frameInfo(f)
			if info then
				info.matchText = nameHit
				info.matchField = fieldHit
				candidateInfo[#candidateInfo + 1] = info
			end
			candidates[#candidates + 1] = f
		end
	end
	local seenW = {}
	for i = 1, #ROOTS do
		local r = rawget(_G, ROOTS[i])
		if WTH.IsWidget(r) then
			local q = { r }
			local n = 0
			while #q > 0 and n < MAX_WALK_NODES do
				local f = table.remove(q, 1)
				if WTH.IsWidget(f) and not seenW[f] then
					seenW[f] = true
					n = n + 1
					consider(f)
					local c = sc(function() return f:GetNumChildren() end) or 0
					for k = 1, math.min(tonumber(c) or 0, 150) do
						local ch = sc(function() return select(k, f:GetChildren()) end)
						if ch then q[#q + 1] = ch end
					end
				end
			end
		end
	end
	rec.matches = candidateInfo
	step("after locating " .. #candidates .. " candidate row(s)")

	local clicked = nil
	for i = 1, #candidates do
		if sc(function() return candidates[i]:GetScript("OnClick") ~= nil end) then
			clicked = candidates[i]
			break
		end
	end
	if clicked then
		local ok1, err1 = pcall(function()
			clicked:GetScript("OnClick")(clicked, "LeftButton")
		end)
		step("after row OnClick(insecure) ok=" .. tostring(ok1) .. " err=" .. tostring(err1))
		local ok2, err2 = pcall(function() clicked:Click() end)
		step("after row Click() ok=" .. tostring(ok2) .. " err=" .. tostring(err2))
	else
		step("no candidate row carries an OnClick script")
	end

	step("pre-join")
	pcall(JoinLFG, 1)
	step("after JoinLFG(1)")
	rec.final = snapshot()

	WTH.AddRecord("probes", rec, WTH.maxProbes)
	WTH.MarkDirty(true)
	WTH.Print("qtry: done, " .. tostring(#rec.steps) .. " step(s), " .. tostring(#candidates) .. " candidate(s)")
end)

-------------------------------------------------------------------------------
-- /wth qjoin <dungeonId> - the working route once known: select the row then
-- JoinLFG. Records the same step journal as qtry (used for the run evidence).
-------------------------------------------------------------------------------
WTH.RegisterCommand("qjoin", "select the dungeon row (no pointer) then JoinLFG - the working queue route", function(arg)
	local id = tonumber(string.match(tostring(arg or ""), "%d+")) or 6
	local rec = newRecord("QJOIN")
	rec.dungeonId = id
	rec.steps = WTH.Arr()
	local function step(label)
		local s = snapshot()
		s.label = label
		rec.steps[#rec.steps + 1] = s
	end
	step("baseline")

	local row, rowName = nil, nil
	local names = globalsMatching()
	local function consider(f)
		if row then return end
		local t = sc(function()
			local x = f:GetText()
			if type(x) == "string" then return x end
			return nil
		end)
		local fieldHit = false
		pcall(function()
			for j = 1, #FIELD_HINTS do
				local v = f[FIELD_HINTS[j]]
				if v ~= nil and tonumber(v) == id then fieldHit = true end
			end
		end)
		if fieldHit or (type(t) == "string" and string.find(string.lower(t), "deadmine", 1, true)) then
			if sc(function() return f:GetScript("OnClick") ~= nil end) then
				row = f
				rowName = sc(function() return f:GetName() end) or "?"
			end
		end
	end
	local seen = {}
	for i = 1, #ROOTS do
		local r = rawget(_G, ROOTS[i])
		if WTH.IsWidget(r) then
			local q = { r }
			local n = 0
			while #q > 0 and n < MAX_WALK_NODES do
				local f = table.remove(q, 1)
				if WTH.IsWidget(f) and not seen[f] then
					seen[f] = true
					n = n + 1
					consider(f)
					if not row then
						local c = sc(function() return f:GetNumChildren() end) or 0
						for k = 1, math.min(tonumber(c) or 0, 150) do
							local ch = sc(function() return select(k, f:GetChildren()) end)
							if ch then q[#q + 1] = ch end
						end
					end
				end
			end
		end
	end
	for i = 1, #names do
		if WTH.IsWidget(rawget(_G, names[i])) then consider(rawget(_G, names[i])) end
	end
	rec.rowName = rowName

	if not row then
		WTH.AddRecord("probes", rec, WTH.maxProbes)
		WTH.MarkDirty(true)
		WTH.Print("qjoin: no Deadmines row with an OnClick found")
		return
	end

	pcall(function()
		row:GetScript("OnClick")(row, "LeftButton")
	end)
	step("after OnClick on " .. tostring(rowName))
	pcall(JoinLFG, 1)
	step("after JoinLFG(1)")
	rec.final = snapshot()
	WTH.AddRecord("probes", rec, WTH.maxProbes)
	WTH.MarkDirty(true)
	WTH.Print("qjoin: clicked " .. tostring(rowName) .. " then JoinLFG(1)")
end)

-------------------------------------------------------------------------------
-- The finder's OWN entry points (found by qscan, 2026-10-04): the classic
-- Dungeon Finder frame is LFDQueueFrame, and FrameXML exposes the very
-- functions a real click runs:
--   LFDQueueFrame_SetType(id) / _SetTypeSpecificDungeon() /
--   _SetTypeRandomDungeon(id) / _Join() / _Update()
-- plus per-row handlers LFDQueueFrameDungeonChoiceEnableButton_OnClick and
-- LFDQueueFrameExpandOrCollapseButton_OnClick. These are the "frame-local
-- setters" - no pointer needed. The commands below drive them one step at a
-- time, recording LFDQueueFrame.type, the Type dropdown text, the Find Group
-- button's enabled state and GetLFGInfoServer after each call.
-------------------------------------------------------------------------------

local function lfdType()
	local f = rawget(_G, "LFDQueueFrame")
	if type(f) == "table" then return f.type end
	return nil
end

local function dropdownText()
	local d = rawget(_G, "LFDQueueFrameTypeDropdown")
	if WTH.IsWidget(d) then
		local ok, t = pcall(function() return d:GetText() end)
		if ok then return t end
	end
	return nil
end

local function enabledOf(name)
	local b = rawget(_G, name)
	if WTH.IsWidget(b) then
		local ok, e = pcall(function() return b:IsEnabled() end)
		if ok then return e end
	end
	return nil
end

local function snap2()
	local s = snapshot()
	s.lfdType = lfdType()
	s.dropdown = dropdownText()
	s.findGroupEnabled = enabledOf("LFDQueueFrameFindGroupButton")
	s.queuedFor = WTH.Call("GetLFGQueueStats", 1).formatted
	return s
end

-- The specific-dungeon rows live under LFDQueueFrame.Specific's ScrollBox
-- (new-style data provider). Walk it for rows carrying a dungeon id / text.
local function specificRows()
	local out = WTH.Arr()
	local f = rawget(_G, "LFDQueueFrame")
	local host
	if type(f) == "table" and type(f.Specific) == "table" then
		host = f.Specific.ScrollBox or f.Specific.ScrollFrame
	end
	if not WTH.IsWidget(host) then return out end
	local q, n, seen = { host }, 0, {}
	while #q > 0 and n < 500 do
		local w = table.remove(q, 1)
		if WTH.IsWidget(w) and not seen[w] then
			seen[w] = true
			n = n + 1
			local info = frameInfo(w)
			if info then
				local did
				pcall(function()
					did = w.dungeonID or w.dungeonId or w.id or w.lfgID
				end)
				info.rowDungeonID = did
				local texts = {}
				pcall(function()
					local regions = { w:GetRegions() }
					for i = 1, #regions do
						local r = regions[i]
						if WTH.IsWidget(r) then
							local ok, t = pcall(function() return r:GetText() end)
							if ok and type(t) == "string" and t ~= "" then texts[#texts + 1] = t end
						end
					end
				end)
				info.regionTexts = WTH.Arr(texts)
				out[#out + 1] = info
			end
			local c = sc(function() return w:GetNumChildren() end) or 0
			for k = 1, math.min(tonumber(c) or 0, 100) do
				local ch = sc(function() return select(k, w:GetChildren()) end)
				if ch then q[#q + 1] = ch end
			end
		end
	end
	return out
end

local function callGlobal(name, ...)
	local fn = rawget(_G, name)
	if type(fn) ~= "function" then return name .. "=absent" end
	local args = { ... }
	local t = { pcall(fn, unpack(args)) }
	local parts = {}
	for i = 1, #t do parts[i] = tostring(t[i]) end
	return name .. "(" .. tostring(#args) .. " arg) -> " .. table.concat(parts, ", ")
end

-- /wth qframe - record the finder's selection state + the specific rows
WTH.RegisterCommand("qframe", "record LFDQueueFrame.type, Type dropdown, Find Group enabled, and the specific row list", function()
	local rec = newRecord("QFRAME")
	rec.state = snap2()
	rec.specificRows = specificRows()
	rec.setType = type(rawget(_G, "LFDQueueFrame_SetType"))
	rec.setTypeSpecific = type(rawget(_G, "LFDQueueFrame_SetTypeSpecificDungeon"))
	rec.setTypeRandom = type(rawget(_G, "LFDQueueFrame_SetTypeRandomDungeon"))
	rec.join = type(rawget(_G, "LFDQueueFrame_Join"))
	WTH.AddRecord("probes", rec, WTH.maxProbes)
	WTH.MarkDirty(true)
	WTH.Print("qframe: type=" .. tostring(rec.state.lfdType) .. " dropdown=" .. tostring(rec.state.dropdown)
		.. " findGroup=" .. tostring(rec.state.findGroupEnabled) .. " rows=" .. tostring(#rec.specificRows))
end)

-- /wth qsettype <id> - LFDQueueFrame_SetType(id)
WTH.RegisterCommand("qsettype", "LFDQueueFrame_SetType(<id>) - the finder's own type setter", function(arg)
	local id = tonumber(string.match(tostring(arg or ""), "%d+"))
	local rec = newRecord("QSETTYPE")
	rec.arg = id
	rec.result = callGlobal("LFDQueueFrame_SetType", id)
	rec.state = snap2()
	WTH.AddRecord("probes", rec, WTH.maxProbes)
	WTH.MarkDirty(true)
	WTH.Print("qsettype: " .. rec.result .. " -> type=" .. tostring(rec.state.lfdType)
		.. " dropdown=" .. tostring(rec.state.dropdown))
end)

-- /wth qspecific - LFDQueueFrame_SetTypeSpecificDungeon() + record rows
WTH.RegisterCommand("qspecific", "LFDQueueFrame_SetTypeSpecificDungeon() and record the specific rows", function()
	local rec = newRecord("QSPECIFIC")
	rec.result = callGlobal("LFDQueueFrame_SetTypeSpecificDungeon")
	rec.state = snap2()
	rec.specificRows = specificRows()
	WTH.AddRecord("probes", rec, WTH.maxProbes)
	WTH.MarkDirty(true)
	WTH.Print("qspecific: " .. rec.result .. " -> type=" .. tostring(rec.state.lfdType)
		.. " rows=" .. tostring(#rec.specificRows))
end)

-- /wth qtick <id> - tick the specific row whose dungeon id matches, via the
-- frame's own enable-button handler
WTH.RegisterCommand("qtick", "tick the specific dungeon row with this id (no pointer)", function(arg)
	local id = tonumber(string.match(tostring(arg or ""), "%d+"))
	if not id then WTH.Print("qtick: give a dungeon id"); return end
	local rec = newRecord("QTICK")
	rec.dungeonId = id
	-- search the specific list (any depth) and the globals for a row with this id
	local row
	local rows = specificRows()
	local f = rawget(_G, "LFDQueueFrame")
	local host
	if type(f) == "table" and type(f.Specific) == "table" then
		host = f.Specific.ScrollBox or f.Specific.ScrollFrame
	end
	if WTH.IsWidget(host) then
		local q, n, seen = { host }, 0, {}
		while #q > 0 and n < 800 and not row do
			local w = table.remove(q, 1)
			if WTH.IsWidget(w) and not seen[w] then
				seen[w] = true
				n = n + 1
				local did
				pcall(function() did = w.dungeonID or w.dungeonId or w.id or w.lfgID end)
				if tonumber(did) == id and sc(function() return w:GetScript("OnClick") ~= nil end) then
					row = w
				end
				local c = sc(function() return w:GetNumChildren() end) or 0
				for k = 1, math.min(tonumber(c) or 0, 100) do
					local ch = sc(function() return select(k, w:GetChildren()) end)
					if ch then q[#q + 1] = ch end
				end
			end
		end
	end
	rec.specificRows = rows
	rec.rowFound = row and true or false
	rec.rowName = row and sc(function() return row:GetName() end) or nil
	if row then
		local ok1, err1 = pcall(function() row:GetScript("OnClick")(row, "LeftButton") end)
		rec.onClickResult = tostring(ok1) .. " " .. tostring(err1)
		local ok2, err2 = pcall(function() row:Click() end)
		rec.clickResult = tostring(ok2) .. " " .. tostring(err2)
		local ok3, err3 = pcall(function()
			local h = rawget(_G, "LFDQueueFrameDungeonChoiceEnableButton_OnClick")
			if type(h) == "function" then h(row) end
		end)
		rec.choiceHandlerResult = tostring(ok3) .. " " .. tostring(err3)
	end
	rec.state = snap2()
	WTH.AddRecord("probes", rec, WTH.maxProbes)
	WTH.MarkDirty(true)
	WTH.Print("qtick: rowFound=" .. tostring(rec.rowFound) .. " state=" .. tostring(rec.state.info))
end)

-- /wth qjoin - the finder's own Join (what the Find Group button runs)
WTH.RegisterCommand("qjoin2", "LFDQueueFrame_Join() - what the Find Group button's OnClick runs", function()
	local rec = newRecord("QJOIN2")
	rec.stateBefore = snap2()
	rec.result = callGlobal("LFDQueueFrame_Join")
	rec.state = snap2()
	WTH.AddRecord("probes", rec, WTH.maxProbes)
	WTH.MarkDirty(true)
	WTH.Print("qjoin2: " .. rec.result .. " -> info=" .. tostring(rec.state.info) .. " mode=" .. tostring(rec.state.mode))
end)

-- /wth qleave - leave any queue (undo for a mis-join)
WTH.RegisterCommand("qleave", "LeaveLFG - leave the queue", function()
	local rec = newRecord("QLEAVE")
	local t = { pcall(LeaveLFG, 1) }
	local parts = {}
	for i = 1, #t do parts[i] = tostring(t[i]) end
	rec.result = table.concat(parts, ", ")
	rec.state = snap2()
	WTH.AddRecord("probes", rec, WTH.maxProbes)
	WTH.MarkDirty(true)
	WTH.Print("qleave: " .. rec.result .. " -> info=" .. tostring(rec.state.info))
end)
