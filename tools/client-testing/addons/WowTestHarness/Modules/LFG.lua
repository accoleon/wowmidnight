-------------------------------------------------------------------------------
-- WowTestHarness / Modules/LFG.lua
--
-- Dungeon-Finder ("LFG") capture: on every LFG event it records
--   * the event name and payload,
--   * GetLFGProposal() in full (positional + best-effort named),
--   * GetLFGProposalMember(i) for every proposed member (the per-member role
--     string the server sent for this client),
--   * the roles this client queued with (GetLFGRoles / GetLFGInfoServer),
--   * and, the point of the whole harness, the DRAWN text: every
--     LFGDungeonReady* frame found in _G is walked and every FontString/region
--     text inside it is dumped. LFGDungeonReadyDialogRoleLabel is the
--     FontString the client fills from the proposal role, so it is also
--     captured by name under drawn.knownTexts.
--
-- Ground truth for the client behaviour (retail, Blizzard_GroupFinder):
--   LFGDungeonReadyPopup_Update() does
--     local ..., role, ... = GetLFGProposal();
--     if role == "NONE" then role = "DAMAGER" end        -- out-of-range -> DAMAGER
--     LFGDungeonReadyDialogRoleLabel:SetText(_G[role])   -- <- the drawn text
-- so proposal role "NONE" (or any unexpected value) renders as "Damage" even
-- for a player who queued as tank/healer. derived.* encodes exactly that
-- comparison; proposal.*/members.* carry the raw server values.
-------------------------------------------------------------------------------

local ADDON_NAME, WTH = ...

local LFG = {}
WTH.LFG = LFG

-- Anything the ready popup is built from is named LFGDungeonReady*.
local READY_PREFIX = "LFGDungeonReady"

-- Documented globals; probed even when the _G scan finds nothing.
local GUESSED_READY_FRAMES = {
	"LFGDungeonReadyPopup",
	"LFGDungeonReadyDialog",
	"LFGDungeonReadyStatus",
}

-- Rendered text, captured by name so the JSON always exposes a stable key.
local KNOWN_TEXT_GLOBALS = {
	"LFGDungeonReadyDialogYourRoleDescription", -- "Your Role:" label
	"LFGDungeonReadyDialogRoleLabel",           -- the role the client drew
	"LFGDungeonReadyDialogLabel",               -- "Dungeon is ready" headline
	"LFGDungeonReadyStatusLabel",               -- "Ready check" headline
	"LFGDungeonReadyDialogEnterDungeonButton",
	"LFGDungeonReadyDialogLeaveQueueButton",
}

local LFG_EVENTS = {
	"LFG_PROPOSAL_SHOW",
	"LFG_PROPOSAL_UPDATE",
	"LFG_PROPOSAL_FAILED",
	"LFG_PROPOSAL_SUCCEEDED",
	"LFG_PROPOSAL_DONE",
	"LFG_UPDATE",
	"LFG_ROLE_UPDATE",
	"LFG_ROLE_CHECK_SHOW",
	"LFG_ROLE_CHECK_UPDATE",
	"LFG_ROLE_CHECK_HIDE",
	"LFG_QUEUE_STATUS_UPDATE",
	"LFG_UPDATE_RANDOM_INFO",
	"LFG_OPEN_FINDER",
	"LFG_OFFER_CONTINUE",
	"LFG_BOOT_PROPOSAL_UPDATE",
}

-- Named positions of GetLFGProposal()'s tuple (retail mainline; index 15 is
-- isSilent per Blizzard_GroupFinder). Raw positions stay authoritative.
local PROPOSAL_FIELDS = {
	"hasProposal", "proposalID", "proposalType", "subtypeID", "name",
	"backgroundTexture", "role", "hasResponded", "totalEncounters",
	"completedEncounters", "numMembers", "isLeader", "isHoliday",
	"proposalCategory", "isSilent",
}

local MEMBER_FIELDS = { "isLeader", "role", "level", "responded", "accepted", "name", "class" }

-- GetLFGInfoServer()'s trailing four values are roles (leader, tank, healer, dps).
local INFO_SERVER_TAIL = { "leader", "tank", "healer", "damager" }

local ROLE_KEYS = { "TANK", "HEALER", "DAMAGER" }
local ROLE_FALLBACKS = {
	TANK = { "tank" },
	HEALER = { "heal" },
	DAMAGER = { "damage", "damager", "dps" },
}

-- Follow-up captures after each event: Blizzard's own handler may run after
-- ours (its frame registers later), and the popup is only drawn in OnShow, so
-- the drawn text is read again a moment later.
local FOLLOW_UP_DELAYS = { 0.25, 1.0 }

local MAX_MEMBERS = 10

-------------------------------------------------------------------------------
-- small helpers
-------------------------------------------------------------------------------

-- Which role (TANK/HEALER/DAMAGER) does a drawn string correspond to?
function LFG.RoleKeyFrom(text)
	if type(text) ~= "string" or text == "" then return nil end
	local lower = string.lower(text)
	for i = 1, #ROLE_KEYS do
		local key = ROLE_KEYS[i]
		local localized = rawget(_G, key)
		if type(localized) == "string" and localized ~= ""
			and string.find(lower, string.lower(localized), 1, true) then
			return key
		end
	end
	for i = 1, #ROLE_KEYS do
		local key = ROLE_KEYS[i]
		local words = ROLE_FALLBACKS[key]
		for j = 1, #words do
			if string.find(lower, words[j], 1, true) then return key end
		end
	end
	return nil
end

local function categories()
	local out = {}
	local names = { "LE_LFG_CATEGORY_LFD", "LE_LFG_CATEGORY_RF", "LE_LFG_CATEGORY_SCENARIO", "LE_LFG_CATEGORY_LFR" }
	for i = 1, #names do
		local v = rawget(_G, names[i])
		if type(v) == "number" then out[#out + 1] = v end
	end
	if #out == 0 then out = { 1, 2, 3, 4 } end
	return out
end

local function probe(name, ...)
	local rec = WTH.Call(name, ...)
	if not rec.ok and rec.error == "not present" then WTH.AddUnavailableApi(name) end
	return rec
end

-------------------------------------------------------------------------------
-- probes
-------------------------------------------------------------------------------

-- GetLFGProposal(): proposal.* - named.role is the value the drawn text comes from.
function LFG.ProbeProposal()
	local call = probe("GetLFGProposal")
	call.named = {}
	local count = call.count or 0
	for i = 1, #PROPOSAL_FIELDS do
		call.named[PROPOSAL_FIELDS[i]] = WTH.At(call.returns, i, count)
	end
	if count > #PROPOSAL_FIELDS then
		call.extra = WTH.Arr(nil, count - #PROPOSAL_FIELDS)
		for i = #PROPOSAL_FIELDS + 1, count do
			call.extra[i - #PROPOSAL_FIELDS] = call.returns[i]
		end
	end
	return call
end

-- GetLFGProposalMember(i): the per-member role string for every proposed member.
function LFG.ProbeMembers()
	local proposalCount = 0
	local okProposal = pcall(function()
		local _, _, _, _, _, _, _, _, _, _, numMembers = GetLFGProposal()
		if type(numMembers) == "number" then proposalCount = numMembers end
	end)
	if not okProposal then proposalCount = 0 end
	local total = math.max(proposalCount, 5)
	if total > MAX_MEMBERS then total = MAX_MEMBERS end

	local members = WTH.Arr(nil, total)
	for i = 1, total do
		local call = probe("GetLFGProposalMember", i)
		local count = call.count or 0
		call.named = {}
		for j = 1, #MEMBER_FIELDS do
			call.named[MEMBER_FIELDS[j]] = WTH.At(call.returns, j, count)
		end
		call.index = i
		members[i] = call
	end
	return members
end

-- Roles this client queued with. GetLFGRoles() = leader, tank, healer, dps;
-- GetLFGInfoServer(category, lfgID) ends in the same four.
function LFG.ProbeQueued()
	local out = {
		roles = probe("GetLFGRoles"),
		rolesNamed = {},
		roleUpdate = probe("GetLFGRoleUpdate"),
		pvpRoles = probe("GetPVPRoles"),
		queueStats = probe("GetLFGQueueStats"),
		queueStatsModern = probe("C_LFGInfo.GetQueueStats", categories()[1]),
		partyLFGID = probe("GetPartyLFGID"),
		readyCheck = probe("GetLFGReadyCheckUpdate"),
	}
	local rolesCount = out.roles.count or 0
	local roleNames = { "leader", "tank", "healer", "damager" }
	for i = 1, #roleNames do
		out.rolesNamed[roleNames[i]] = WTH.At(out.roles.returns, i, rolesCount)
	end

	local cats = categories()
	out.byCategory = WTH.Arr(nil, #cats)
	for i = 1, #cats do
		local category = cats[i]
		local entry = {
			category = category,
			mode = probe("GetLFGMode", category),
			infoServer = probe("GetLFGInfoServer", category, nil),
			infoServerNamed = {},
		}
		local count = entry.infoServer.count or 0
		for j = 1, #INFO_SERVER_TAIL do
			local at = count - #INFO_SERVER_TAIL + j
			entry.infoServerNamed[INFO_SERVER_TAIL[j]] = WTH.At(entry.infoServer.returns, at, count)
		end
		out.byCategory[i] = entry
	end
	return out
end

-- Client-side role vocabulary, so a dump explains its own drawn text.
function LFG.ProbeClientConstants()
	local idToRoles = rawget(_G, "LFG_ID_TO_ROLES")
	local constants = {
		idToRoles = (idToRoles ~= nil) and WTH.Sanitize(idToRoles) or WTH.NULL,
		numLfdMembers = WTH.Nullable(rawget(_G, "NUM_LFD_MEMBERS")),
		yourRoleLabel = WTH.Nullable(rawget(_G, "YOUR_ROLE")),
	}
	for i = 1, #ROLE_KEYS do
		local key = ROLE_KEYS[i]
		constants["roleName" .. key] = WTH.Nullable(rawget(_G, key))
	end
	return constants
end

-- The drawn text: scan _G for LFGDungeonReady*, walk every frame found and
-- collect all FontString/region text, plus the known FontStrings by name.
function LFG.ProbeDrawn()
	local drawn = {
		candidateNames = WTH.Arr(),
		nonFrameNames = WTH.Arr(),
		frames = WTH.Arr(),
		texts = WTH.Arr(),
		knownTexts = {},
		knownTextsShown = {},
		popupShown = WTH.NULL,
		dialogShown = WTH.NULL,
		roleLine = WTH.NULL,
		roleLinePath = WTH.NULL,
		roleWord = WTH.NULL,
	}

	local names = WTH.ScanGlobalNames(READY_PREFIX)
	local seen = {}
	for i = 1, #names do seen[names[i]] = true end
	for i = 1, #GUESSED_READY_FRAMES do
		local name = GUESSED_READY_FRAMES[i]
		if not seen[name] then
			names[#names + 1] = name
			seen[name] = true
		end
	end
	table.sort(names)

	local frameSeen = {}
	for i = 1, #names do
		local name = names[i]
		local obj = rawget(_G, name)
		if WTH.IsWidget(obj) then
			drawn.candidateNames[#drawn.candidateNames + 1] = name
			WTH.DumpFrame(obj, name, 0, frameSeen, drawn.frames, drawn.texts)
		else
			drawn.nonFrameNames[#drawn.nonFrameNames + 1] = name
		end
	end

	for i = 1, #KNOWN_TEXT_GLOBALS do
		local key = KNOWN_TEXT_GLOBALS[i]
		local obj = rawget(_G, key)
		local text = nil
		if WTH.IsWidget(obj) then
			text = WTH.SafeCall(obj, "GetText")
			if type(text) ~= "string" then text = nil end
			drawn.knownTextsShown[key] = WTH.Nullable(WTH.SafeCall(obj, "IsShown"))
		end
		drawn.knownTexts[key] = WTH.Nullable(text)
	end

	local popup = rawget(_G, "LFGDungeonReadyPopup")
	if WTH.IsWidget(popup) then drawn.popupShown = WTH.Nullable(WTH.SafeCall(popup, "IsShown")) end
	local dialog = rawget(_G, "LFGDungeonReadyDialog")
	if WTH.IsWidget(dialog) then drawn.dialogShown = WTH.Nullable(WTH.SafeCall(dialog, "IsShown")) end

	-- Best-effort "the line that was drawn": prefer the role label itself,
	-- otherwise the first dumped text mentioning a role.
	local label = drawn.knownTexts.LFGDungeonReadyDialogRoleLabel
	if type(label) == "string" and label ~= "" then
		drawn.roleLine = label
		drawn.roleLinePath = "LFGDungeonReadyDialogRoleLabel"
		drawn.roleWord = WTH.Nullable(LFG.RoleKeyFrom(label))
	else
		for i = 1, #drawn.texts do
			local entry = drawn.texts[i]
			local word = LFG.RoleKeyFrom(entry.text)
			if word then
				drawn.roleLine = entry.text
				drawn.roleLinePath = entry.path
				drawn.roleWord = word
				break
			end
		end
	end
	return drawn
end

-------------------------------------------------------------------------------
-- analysis (computed comparisons, clearly separated from raw client state)
-------------------------------------------------------------------------------

function LFG.Analyze(proposal, queued, drawn)
	local d = {
		proposalRole = WTH.NULL,
		effectiveRole = WTH.NULL,
		expectedDrawnText = WTH.NULL,
		drawnRoleText = WTH.NULL,
		drawnRoleKey = WTH.NULL,
		drawnMatchesProposal = WTH.NULL,
		queuedLeader = WTH.NULL,
		queuedTank = WTH.NULL,
		queuedHealer = WTH.NULL,
		queuedDamager = WTH.NULL,
		serverRoleIsDamagerWhileQueuedNotDps = WTH.NULL,
		notes = WTH.Arr(),
	}
	local notes = {}
	local role = nil
	if proposal.ok and type(proposal.named) == "table" then role = proposal.named.role end
	if type(role) == "string" or type(role) == "number" then
		d.proposalRole = role
		if type(role) == "string" then
			local effective = role
			if effective ~= "TANK" and effective ~= "HEALER" and effective ~= "DAMAGER" then
				-- the client rewrites "NONE" (and anything it does not know) to DAMAGER
				notes[#notes + 1] = "proposal role " .. WTH.ValueString(role) .. " is outside TANK/HEALER/DAMAGER -> drawn as DAMAGER"
				effective = "DAMAGER"
			end
			d.effectiveRole = effective
			local localized = rawget(_G, effective)
			if type(localized) == "string" then d.expectedDrawnText = localized end
		else
			notes[#notes + 1] = "proposal role is numeric (" .. tostring(role) .. "); see clientConstants.idToRoles"
		end
	elseif proposal.ok then
		notes[#notes + 1] = "GetLFGProposal() returned no string/number role at position 7"
	else
		notes[#notes + 1] = "GetLFGProposal() unavailable or failed"
	end

	local q = queued.rolesNamed or {}
	d.queuedLeader = WTH.Nullable(q.leader)
	d.queuedTank = WTH.Nullable(q.tank)
	d.queuedHealer = WTH.Nullable(q.healer)
	d.queuedDamager = WTH.Nullable(q.damager)

	local drawnLabel = nil
	if type(drawn.knownTexts) == "table" then
		local v = drawn.knownTexts.LFGDungeonReadyDialogRoleLabel
		if type(v) == "string" and v ~= "" then drawnLabel = v end
	end
	if drawnLabel then
		d.drawnRoleText = drawnLabel
		d.drawnRoleKey = WTH.Nullable(LFG.RoleKeyFrom(drawnLabel))
	end
	if type(drawnLabel) == "string" and type(d.effectiveRole) == "string" then
		d.drawnMatchesProposal = (LFG.RoleKeyFrom(drawnLabel) == d.effectiveRole)
	end

	if type(d.effectiveRole) == "string" then
		local queuedTank, queuedHealer, queuedDps = q.tank == true, q.healer == true, q.damager == true
		d.serverRoleIsDamagerWhileQueuedNotDps = (d.effectiveRole == "DAMAGER") and (queuedTank or queuedHealer) and (not queuedDps)
		if d.serverRoleIsDamagerWhileQueuedNotDps then
			notes[#notes + 1] = "BUG SIGNATURE: queued tank/healer but the proposal role is DAMAGER"
		end
	end
	for i = 1, #notes do d.notes[i] = notes[i] end
	return d
end

-------------------------------------------------------------------------------
-- capture
-------------------------------------------------------------------------------

local function captureOne(bucketName, cap, origin, phase, delay, event, triggerSeq, ...)
	if not WTH.state.config.watching then return nil end
	local argc = select("#", ...)
	local args = WTH.Arr(nil, argc)
	for i = 1, argc do
		local v = select(i, ...)
		args[i] = type(v) .. ":" .. WTH.ValueString(v)
	end
	WTH.state.seq = WTH.state.seq + 1
	local proposal = LFG.ProbeProposal()
	local queued = LFG.ProbeQueued()
	local drawn = LFG.ProbeDrawn()
	local rec = {
		seq = WTH.state.seq,
		origin = origin, -- event | timer | hook | probe | lifecycle
		phase = phase,   -- immediate | delayed | manual
		delay = delay,
		triggerSeq = WTH.Nullable(triggerSeq),
		event = WTH.Nullable(event),
		t = WTH.Now(),
		argc = argc,
		args = args,
		proposal = proposal,
		members = LFG.ProbeMembers(),
		queued = queued,
		drawn = drawn,
		clientConstants = LFG.ProbeClientConstants(),
		derived = LFG.Analyze(proposal, queued, drawn),
	}
	WTH.AddRecord(bucketName, rec, cap)
	WTH.MarkDirty(origin == "event" and (event == "LFG_PROPOSAL_SHOW" or event == "LFG_PROPOSAL_FAILED"
		or event == "LFG_PROPOSAL_SUCCEEDED"))
	return rec
end

function LFG.Capture(bucketName, origin, phase, delay, event, triggerSeq, ...)
	local cap = (bucketName == "probes") and WTH.maxProbes or WTH.maxEvents
	local ok, rec = pcall(captureOne, bucketName, cap, origin, phase, delay, event, triggerSeq, ...)
	if not ok then
		WTH.AddError("Capture:" .. tostring(event), rec)
		return nil
	end
	return rec
end

local function scheduleFollowUps(event, triggerSeq)
	if type(C_Timer) ~= "table" or type(C_Timer.After) ~= "function" then return end
	for i = 1, #FOLLOW_UP_DELAYS do
		local delay = FOLLOW_UP_DELAYS[i]
		pcall(C_Timer.After, delay, function()
			LFG.Capture("events", "timer", "delayed", delay, event, triggerSeq)
		end)
	end
end

-------------------------------------------------------------------------------
-- frame hooks (drawn text at the exact moment the popup is shown)
-------------------------------------------------------------------------------

function LFG.EnsureHooks()
	for i = 1, #GUESSED_READY_FRAMES do
		local name = GUESSED_READY_FRAMES[i]
		if not WTH.state.hookedFrames[name] then
			local frame = rawget(_G, name)
			if WTH.IsWidget(frame) then
				local ok = pcall(function()
					frame:HookScript("OnShow", function()
						LFG.Capture("events", "hook", "immediate", 0, name .. ":OnShow")
					end)
				end)
				if ok then
					WTH.state.hookedFrames[name] = true
					WTH.state.hookedFramesList[#WTH.state.hookedFramesList + 1] = name
				end
			end
		end
	end
end

-------------------------------------------------------------------------------
-- chat summaries
-------------------------------------------------------------------------------

function LFG.SummaryText(rec)
	local d = rec.derived or {}
	local lines = {}
	lines[#lines + 1] = string.format("seq=%s origin=%s phase=%s delay=%s event=%s",
		tostring(rec.seq), tostring(rec.origin), tostring(rec.phase), tostring(rec.delay), tostring(rec.event))
	lines[#lines + 1] = "proposal=" .. tostring(rec.proposal.formatted)
	lines[#lines + 1] = "proposalRole=" .. WTH.ValueString(d.proposalRole)
		.. " effectiveRole=" .. WTH.ValueString(d.effectiveRole)
		.. " expectedDrawnText=" .. WTH.ValueString(d.expectedDrawnText)
	lines[#lines + 1] = "queued(leader,tank,healer,damager)="
		.. WTH.ValueString(d.queuedLeader) .. "," .. WTH.ValueString(d.queuedTank) .. ","
		.. WTH.ValueString(d.queuedHealer) .. "," .. WTH.ValueString(d.queuedDamager)
	lines[#lines + 1] = "DRAWN drawn.knownTexts.LFGDungeonReadyDialogRoleLabel=" .. WTH.ValueString(d.drawnRoleText)
		.. " key=" .. WTH.ValueString(d.drawnRoleKey)
		.. " matchesProposal=" .. WTH.ValueString(d.drawnMatchesProposal)
		.. " wrongRole=" .. WTH.ValueString(d.serverRoleIsDamagerWhileQueuedNotDps)
	local memberRoles = {}
	for i = 1, #rec.members do
		local m = rec.members[i]
		memberRoles[#memberRoles + 1] = string.format("%d=%s", i, WTH.ValueString(m.named and m.named.role))
	end
	lines[#lines + 1] = "GetLFGProposalMember role by index: " .. table.concat(memberRoles, " ")
	lines[#lines + 1] = "frames=" .. table.concat(rec.drawn.candidateNames, ",")
	return lines
end

function LFG.StatusText()
	local lines = {}
	local names = WTH.ScanGlobalNames(READY_PREFIX)
	lines[#lines + 1] = "LFGDungeonReady* globals: " .. ((#names > 0) and table.concat(names, ", ") or "(none - Blizzard_GroupFinder not loaded)")
	local hooked = {}
	for name in pairs(WTH.state.hookedFrames) do hooked[#hooked + 1] = name end
	table.sort(hooked)
	lines[#lines + 1] = "hooked OnShow: " .. ((#hooked > 0) and table.concat(hooked, ", ") or "(none)")
	local absent = {}
	for i = 1, #WTH.state.unavailableApis do absent[#absent + 1] = WTH.state.unavailableApis[i] end
	lines[#lines + 1] = "apis not present: " .. ((#absent > 0) and table.concat(absent, ", ") or "(none)")
	local label = rawget(_G, "LFGDungeonReadyDialogRoleLabel")
	if WTH.IsWidget(label) then
		local ok, text = pcall(function() return label:GetText() end)
		lines[#lines + 1] = "LFGDungeonReadyDialogRoleLabel right now: " .. WTH.ValueString(ok and text or nil)
	end
	return lines
end

-------------------------------------------------------------------------------
-- wiring
-------------------------------------------------------------------------------

local function onLFGEvent(event, ...)
	LFG.EnsureHooks()
	local rec = LFG.Capture("events", "event", "immediate", 0, event, nil, ...)
	scheduleFollowUps(event, rec and rec.seq)
end

for i = 1, #LFG_EVENTS do
	WTH.AddHandler(LFG_EVENTS[i], onLFGEvent)
end

WTH.AddHandler("PLAYER_LOGIN", function()
	LFG.EnsureHooks()
	-- Login baseline: proves the harness started recording without any input.
	LFG.Capture("probes", "lifecycle", "immediate", 0, "PLAYER_LOGIN", nil)
	LFG.EnsureHooks()
end)

-- Blizzard_GroupFinder is load-on-demand: when it loads, the ready popup
-- frames appear and can be hooked for the first time.
WTH.AddHandler("ADDON_LOADED", function(_, loadedAddon)
	if loadedAddon ~= "Blizzard_GroupFinder" then return end
	LFG.EnsureHooks()
	LFG.Capture("probes", "lifecycle", "immediate", 0, "ADDON_LOADED:Blizzard_GroupFinder", nil)
end)

WTH.AddHandler("PLAYER_ENTERING_WORLD", function(_, isInitialLogin, isReloadingUi)
	LFG.EnsureHooks()
	LFG.Capture("probes", "lifecycle", "immediate", 0,
		"PLAYER_ENTERING_WORLD(initial=" .. tostring(isInitialLogin) .. ",reload=" .. tostring(isReloadingUi) .. ")", nil)
end)

WTH.RegisterCommand("lfg", "immediate one-shot LFG probe (prints the role chain and persists)", function()
	local rec = LFG.Capture("probes", "probe", "manual", 0, "MANUAL", nil)
	if not rec then
		WTH.Print("not recorded (watch is off? use /wth watch on)")
		return
	end
	for _, line in ipairs(LFG.SummaryText(rec)) do WTH.Print(line) end
	local ok, payload = WTH.Persist("manual-probe")
	if ok then WTH.Print("persisted json bytes: " .. tostring(#payload)) end
end)
