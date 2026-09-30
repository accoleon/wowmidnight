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


-------------------------------------------------------------------------------
-- /wth queue [<dungeonId>] - locate the Dungeon Finder controls
--
-- Why (roadmap items 258/259, measured in slice `queuepath` 2026-09-30): the finder was never broken -
-- the *click* was.  A real click at `ScenarioQueueFrameFindGroupButton`'s measured centre queues on the
-- first try (`CMSG_DF_JOIN ... roles: 5, Dungeons: 1` -> `joined (player) ... Dungeons (1): 1`), while a
-- derived rule off by 16 px (7 px above the button's top edge) produced *no packet at all* - and the
-- client keeps the previous session's dungeon tick through `/reload`, so a queue can inherit a stale
-- selection (item 256's first join went out with two dungeons).
--
-- This command therefore *reports*, it does not click: the harness cannot press Blizzard's protected
-- buttons, but it can say exactly where they are.  Every rect is converted to **screen** pixels - the
-- space `./client.sh <slice> click x y` and a capture both use, which slice `queuepath` measured to be
-- 1:1 (`GetCursorPosition()` at X(900,600) returned UI(960,128) with UIParent 1365.3x768) - with
--   screen_x = ui_left / scale            (scale = UIParent:GetEffectiveScale())
--   screen_y_top = (UIParent:GetHeight() - ui_top) / scale
-- and a bottom crop of the window (1280x705 on a 1280x720 screen in x11) cannot move a coordinate.
-- NOTE: every string operation below is the `string.*` function form on purpose - this client gives
-- string *values* no methods at all (measured: `("AB"):find` raises "attempt to call a nil value").
--
-- The agent then clicks the reported centre: untick any checked row, tick the one dungeon, press Find
-- Group.  Nothing here is protected, so it is safe to run at any time.
local QUEUE_ROOTS = { "ScenarioQueueFrame", "LFGQueueFrame", "GroupFinderFrame", "PVEFrame" }

-- The screen-space rect of a frame: x1, y1 (top), x2, y2 (bottom) plus the conversion factor used,
-- or nil when it has no geometry. UI units -> the X screen pixels `client.sh click` takes. MEASURED 2026-09-29 (slice `leashverify`):
-- this client lays UIParent out at 768 UI units while the X screen is 720 px tall, so the old
-- `ui / uiScale()` (uiScale() = 1, so it divided by 1) reported every centre **6.7% too far right and
-- down** - it named the Find Group button at (409,528) where `IsMouseOver()` was true at (383,495),
-- exactly x0.9375 = 720/768, and a slice lost its join to that. The factor is the physical screen
-- height over UIParent's, READ rather than assumed, and it is printed beside every coordinate so a
-- driver can tell a real factor of 1 from an unreadable one. Verified on this Xvfb setup, where the
-- game window fills the screen; a windowed client would need the factor re-measured.
-- A taint-safe positive number from an API getter: a 12.1 client value can be *secret*, and even
-- comparing one throws once execution is tainted, so the test lives inside the pcall as well.
local function positiveNumber(fn)
	local ok, v = pcall(fn)
	if not ok then return nil end
	local ok2, good = pcall(function() return type(v) == "number" and v > 0 end)
	if ok2 and good then return v end
	return nil
end

-- The screen the client actually renders, which is what `client.sh click`/xdotool address.
-- **MEASURED TWICE, and the first order was wrong.** `GetScreenHeight()` is NOT the render here: on this
-- project's headless Wine/X11 client it returns 768 - UIParent's own size in UI units (`GetScreenWidth()`
-- = 1365.333 = physical/0.9375, i.e. the UI space), so reading it first made the factor 1.0 and silently
-- reproduced the original 6.7% error; `GetPhysicalScreenSize()` = 1280x720 IS the render. The cursor
-- oracle below is what caught it (`X(900,600)` -> the oracle claimed (960.0,640.0)). So the invariant is
-- **physical / UIParent** - the same ratio `Screen.lua:pixelStep()` derives from `GetScreenWidth()` vs the
-- physical width - and `GetScreenHeight()` is only the FALLBACK, for a client where the display API is
-- unusable (under sway/Wayland it can name the host monitor; bar243b measured height -1 there, which
-- `positiveNumber` rejects, so the fallback takes over).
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

local function screenRect(f)
	local ok, l, t, w, h = pcall(function() return f:GetLeft(), f:GetTop(), f:GetWidth(), f:GetHeight() end)
	if not ok or not l or not t or not w or not h then return nil end
	local factor, _screenH, uiH = screenScale()
	local yTop = uiH - t
	if not factor then
		-- No screen size to convert with: report UI coordinates and say so, never a
		-- clickable-looking number that is 6.7% out.
		return l, yTop, l + w, yTop + h, nil
	end
	return l * factor, yTop * factor, (l + w) * factor, (yTop + h) * factor, factor
end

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

-- Walk a frame tree breadth-first and print what a click could land on.  Bounded on purpose: a
-- depth-first walk of the whole UI is slow and noisy, and every control this workflow needs (the
-- dungeon rows, the role buttons, Find Group) is within a few levels of the queue frame.
local function dumpTree(root, maxNodes, maxDepth)
	local out, queue, seen = 0, { { root, 0 } }, 0
	while #queue > 0 and out < maxNodes do
		local node = table.remove(queue, 1)
		local f, depth = node[1], node[2]
		seen = seen + 1
		local line = frameFact(f)
		if line then
			WTH.Print(string.format("  %s%s", string.rep("  ", depth), line))
			out = out + 1
		end
		if depth < maxDepth then
			local n = select(2, pcall(function() return f:GetNumChildren() end)) or 0
			for i = 1, math.min(tonumber(n) or 0, 40) do
				local ok, child = pcall(function() return select(i, f:GetChildren()) end)
				if ok and child then queue[#queue + 1] = { child, depth + 1 } end
			end
		end
	end
	return out, seen
end

-- Probe for a **callable** entry point before recommending a pixel click: if any of these exists as a
-- function from addon code, the queue step needs no click at all - which removes the failure class that
-- cost two slices (a click whose target moves with the frame layout, the crop and the UI scale). Reported,
-- never called: naming a handler and letting the caller decide is the honest form, and the answer is worth
-- inheriting rather than re-deriving.
local ENTRY_POINT_NAMES = {
	"JoinLFG", "LFGQueueFrame_JoinLFG", "LFGQueueFrameJoinButton_OnClick",
	"LFGListPVEStub_JoinButton_OnClick", "ScenarioQueueFrameFindGroupButton_OnClick",
}

local function probeEntryPoints(button)
	local parts = {}
	for _, n in ipairs(ENTRY_POINT_NAMES) do
		parts[#parts + 1] = string.format("%s=%s", n, type(_G[n]))
	end
	if button then
		local prot = select(2, pcall(function() return button:IsProtected() end))
		local taint = "?"
		if type(button.IsTainted) == "function" then
			taint = tostring(select(2, pcall(function() return button:IsTainted() end)))
		end
		local script = select(2, pcall(function() return button:GetScript("OnClick") ~= nil end))
		parts[#parts + 1] = string.format("button protected=%s tainted=%s OnClick-script=%s",
			tostring(prot), tostring(taint), tostring(script))
	end
	return table.concat(parts, " ")
end

WTH.RegisterCommand("queue", "locate the Dungeon Finder controls (names + screen-space rects to click)", function(arg)
	local wanted = tonumber(string.match(tostring(arg or ""), "%d+"))
	WTH.Print("queue: looking for the Dungeon Finder controls" .. (wanted and (" (target dungeon id " .. wanted .. ")") or ""))
	-- The conversion is printed with BOTH inputs, so a run shows the factor instead of it resting on
	-- arithmetic: on the measured client this line reads factor=0.9375 (UIParent 768 / screen 720).
	local factor, sh, uiH, src = screenScale()
	if factor then
		WTH.Print(string.format("queue: UI->screen factor=%.4f (UIParent:GetHeight()=%s / screen height %s via %s)",
			factor, tostring(uiH), tostring(sh), src))
	else
		WTH.Print(string.format("queue: UI->screen factor=? (UIParent:GetHeight()=%s, no screen height readable) - every coordinate below is UI units, not screen pixels", tostring(uiH)))
	end
	local foundRoot = false
	for _, name in ipairs(QUEUE_ROOTS) do
		local root = _G[name]
		if type(root) == "table" then
			foundRoot = true
			WTH.Print(string.format("-- %s (shown=%s)", name, tostring(select(2, pcall(function() return root:IsShown() end)))))
			local out, seen = dumpTree(root, 60, 6)
			WTH.Print(string.format("   %d clickable-ish node(s) printed of %d visited", out, seen))
		end
	end
	if not foundRoot then
		WTH.Print("queue: none of " .. table.concat(QUEUE_ROOTS, ", ") .. " exist yet - open the Dungeon Finder first")
		return
	end
	-- The one control whose name slice `queuepath` verified: report it explicitly even if the walk
	-- above missed it (it lives outside some of the roots on this client).
	local button = _G["ScenarioQueueFrameFindGroupButton"]
	if button then
		WTH.Print("queue: ScenarioQueueFrameFindGroupButton -> " .. (frameFact(button) or "no geometry"))
	else
		WTH.Print("queue: ScenarioQueueFrameFindGroupButton not found (is the Specific Dungeons list open?)")
	end
	WTH.Print("queue: entry-point probe: " .. probeEntryPoints(button))
	WTH.Print("queue: if the probe shows no callable JoinLFG/OnClick, click a reported centre with './client.sh <slice> click <x> <y>' (screen space, 1:1 with a capture; the bottom crop is bottom-only). factor= is this client's UI->screen conversion - factor=? means it could not be read and every coordinate above is UI units, not screen pixels")
	-- Repeat the conversion LAST (a live run lost the first copy when it scrolled out of the chat frame
	-- before the screenshot), and cross-check it against the client's OWN oracle: GetCursorPosition()
	-- is in the same UI units the rects are, so after `xdotool mousemove <X> <Y>` the line below must
	-- read ui = (X, Y) / factor. One screenshot then both shows the factor and proves it - which is the
	-- acceptance for the conversion, on any client, without a click.
	local okc, cline = pcall(function()
		local px, py = GetCursorPosition()
		-- The UI's y is BOTTOM-up and the screen's is top-down - the same inversion `screenRect` applies
		-- to a frame's top - so the screen y is (uiH - py) * factor, NOT py * factor. Proved by the
		-- recorded pair X(437,229) -> UI(466,524): 437/0.9375 = 466 and 768 - 229/0.9375 = 524.
		return string.format("queue: cursor oracle: GetCursorPosition()=%.1f,%.1f UI -> %.1f,%.1f screen; move the pointer to a known point and re-run - the two must agree (the y is flipped: UI y is bottom-up)",
			px, py, px * factor, (uiH - py) * factor)
	end)
	if factor then
		WTH.Print(string.format("queue: UI->screen factor=%.4f (UIParent:GetHeight()=%s / screen height %s via %s)",
			factor, tostring(uiH), tostring(sh), src))
		WTH.Print(okc and cline or "queue: cursor oracle: unavailable (the client's pointer position is not readable from addon code)")
	else
		WTH.Print(string.format("queue: UI->screen factor=? (UIParent:GetHeight()=%s, no screen height readable) - every coordinate above is UI units, not screen pixels", tostring(uiH)))
	end
end)
