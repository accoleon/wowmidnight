-------------------------------------------------------------------------------
-- WowTestHarness / Modules/RPC.lua  (roadmap item 560)
--
-- The addon half of the server's `.wth get|eval <player> ...` GM-console bridge. The worldserver
-- whispers an addon message (prefix WTHQ, text "<id>\t<verb>\t<payload>") to this character; this
-- module answers with chunked WTHR addon messages ("<id>\t<seq>/<total>\t<chunk>") that the server
-- reassembles into one `WTH reply req=<id> player=<name> ok=<0|1> json=<json>` Server.log line.
-- In chat messaging lockdown (a running keystone) the client neither delivers the request (no CHAT_MSG_ADDON)
-- nor sends a reply (SendAddonMessage returns AddOnMessageLockdown, a whisper is dropped): the pixel bar's
-- mplus_* and chat_lockdown fields (Modules/Screen.lua) carry the run state instead.
-- A reply chunk that fails (neither success nor throttle) stops the reply and is recorded once as a probe.
-- The reassembled body is "1"|"0" (ok) followed by the compact JSON.
-- READ operations only.
-------------------------------------------------------------------------------
local ADDON_NAME, WTH = ...

local REQ, REP = "WTHQ", "WTHR"
local CHUNK = 240
local PACE = 0.05
local RETRY = 0.5
local MAX_RETRIES = 40

local stats = { requests = 0, chunksSent = 0, throttled = 0, retries = 0, replies = 0, rejected = 0 }
_G.WowTestHarnessRPC = stats

local function secret(v)
	return issecretvalue and issecretvalue(v) or false
end

-- a secret value is encoded as "<secret>", never compared or added
local function safe(v)
	if secret(v) then return "<secret>" end
	return v
end

local function ownName()
	local n = UnitName and UnitName("player")
	if secret(n) then return nil end
	return n
end

local function sameChar(sender)
	local me = ownName()
	if not me or type(sender) ~= "string" or secret(sender) then return false end
	return sender == me or sender:match("^([^%-]+)") == me
end

local function sendRaw(text)
	local r = C_ChatInfo.SendAddonMessage(REP, text, "WHISPER", ownName())
	return r
end

local function lockdown()
	local ok, v = pcall(function() return C_ChatInfo.InChatMessagingLockdown and C_ChatInfo.InChatMessagingLockdown() end)
	if not ok or secret(v) then return nil end
	return v and true or false
end

local function record(r)
	r.kind = "rpc"
	r.t = WTH.Now and WTH.Now() or nil
	if WTH.AddRecord then WTH.AddRecord("probes", r, 200) end
end

local function isThrottle(r)
	local E = Enum and Enum.SendAddonMessageResult
	if E and r == E.AddonMessageThrottle then return true end
	return false
end

local function isOk(r)
	local E = Enum and Enum.SendAddonMessageResult
	if r == true or r == 0 then return true end
	if E and r == E.Success then return true end
	return false
end

local function sendChunks(id, ok, json)
	local body = (ok and "1" or "0") .. json
	local total = math.max(1, math.ceil(#body / CHUNK))
	local seq, tries = 1, 0
	local function step()
		if seq > total then return end
		local piece = string.sub(body, (seq - 1) * CHUNK + 1, seq * CHUNK)
		local r = sendRaw(id .. "\t" .. seq .. "/" .. total .. "\t" .. piece)
		if isThrottle(r) then
			stats.throttled = stats.throttled + 1
			tries = tries + 1
			if tries > MAX_RETRIES then return end
			stats.retries = stats.retries + 1
			C_Timer.After(RETRY, step)
			return
		end
		-- any other result (AddOnMessageLockdown during a keystone, a bad target, ...) means the chunk was
		-- not sent: the reply stops here and the probe keeps the result code
		if not isOk(r) then
			stats.failed = (stats.failed or 0) + 1
			record({ dir = "send-failed", id = id, seq = seq, result = secret(r) and "<secret>" or r, lockdown = lockdown() })
			return
		end
		tries = 0
		stats.chunksSent = stats.chunksSent + 1
		seq = seq + 1
		if seq <= total then C_Timer.After(PACE, step) end
	end
	step()
end

-------------------------------------------------------------------------------
-- queries
-------------------------------------------------------------------------------
local Q = {}
-- other modules add verbs here; the built-in verbs are unchanged
WTH.RPC = { Q = Q, Register = function(verb, fn) Q[verb] = fn end }

function Q.ping()
	local version, build = GetBuildInfo()
	return { pong = true, time = GetTime and safe(GetTime()) or nil, build = safe(build), version = safe(version) }
end

function Q.target()
	if not UnitExists("target") then return { exists = false } end
	return {
		exists = true,
		name = safe(UnitName("target")),
		guid = safe(UnitGUID("target")),
		level = safe(UnitLevel("target")),
		health = safe(UnitHealth("target")),
		healthMax = safe(UnitHealthMax("target")),
		reaction = safe(UnitReaction("player", "target")),
		classification = safe(UnitClassification("target")),
		isPlayer = safe(UnitIsPlayer("target")),
	}
end

function Q.questlog()
	local out = {}
	local n = C_QuestLog.GetNumQuestLogEntries and C_QuestLog.GetNumQuestLogEntries() or 0
	for i = 1, n do
		local info = C_QuestLog.GetInfo(i)
		if info and not info.isHeader and info.questID then
			local q = {
				questID = info.questID,
				title = safe(info.title),
				isComplete = (C_QuestLog.IsComplete and safe(C_QuestLog.IsComplete(info.questID))) or false,
				objectives = {},
			}
			local objs = C_QuestLog.GetQuestObjectives and C_QuestLog.GetQuestObjectives(info.questID) or {}
			for _, o in ipairs(objs) do
				q.objectives[#q.objectives + 1] = {
					text = safe(o.text), finished = safe(o.finished),
					numFulfilled = safe(o.numFulfilled), numRequired = safe(o.numRequired),
				}
			end
			out[#out + 1] = q
		end
	end
	return out
end

function Q.lfg()
	local L = WTH.LFG
	if not L then return { available = false } end
	local r = { available = true }
	for _, k in ipairs({ "Proposal", "Queued", "Members" }) do
		local fn = L["Probe" .. k]
		if fn then
			local ok, v = pcall(fn)
			r[string.lower(k)] = ok and v or { error = tostring(v) }
		end
	end
	return r
end

local function sanitize(v, depth)
	if secret(v) then return "<secret>" end
	if type(v) == "table" and depth < 6 then
		local t = {}
		for k, x in pairs(v) do t[k] = sanitize(x, depth + 1) end
		return t
	end
	if type(v) == "function" or type(v) == "userdata" or type(v) == "thread" then return "<" .. type(v) .. ">" end
	return v
end

local function evalLua(src)
	local fn, err = loadstring(src, "wth-eval")
	if not fn then return false, { err = tostring(err) } end
	local packed = { pcall(fn) }
	if not packed[1] then return false, { err = tostring(packed[2]) } end
	local results = {}
	for i = 2, #packed do results[#results + 1] = sanitize(packed[i], 0) end
	if #packed == 1 then results = {} end
	return true, { results = results }
end

function Q.mplus()
	local r = { lockdown = lockdown() }
	pcall(function() r.activeMap = C_ChallengeMode.GetActiveChallengeMapID() end)
	pcall(function() r.keystoneLevel = C_ChallengeMode.GetActiveKeystoneInfo() end)
	pcall(function() local c, lost = C_ChallengeMode.GetDeathCount(); r.deathCount = c; r.deathTimeLost = lost end)
	pcall(function() local _, elapsed, timerType = GetWorldElapsedTime(1); r.elapsed = elapsed; r.timerType = timerType end)
	pcall(function() local _, _, difficultyID, _, _, _, _, instanceID = GetInstanceInfo(); r.difficultyID = difficultyID; r.instanceMapID = instanceID end)
	for k, v in pairs(r) do r[k] = safe(v) end
	return r
end

local function handle(id, verb, payload)
	stats.requests = stats.requests + 1
	local ok, res
	if verb == "eval" then
		ok, res = evalLua(payload)
	elseif Q[verb] then
		local s, v = pcall(Q[verb], payload)
		ok, res = s, s and v or { err = tostring(v) }
		-- a verb may answer {ok = false, err = ...}: ok=0 on the wire (item 686)
		if s and type(v) == "table" and v.ok == false then ok, res = false, { err = v.err } end
	else
		ok, res = false, { err = "unknown query " .. tostring(verb) }
	end
	local json = WTH.JSON.Encode(res)
	stats.replies = stats.replies + 1
	sendChunks(id, ok, json)
end

local function onAddon(_, prefix, text, channel, sender)
	if prefix ~= REQ then return end
	if not sameChar(sender) then stats.rejected = stats.rejected + 1 return end
	local id, verb, payload = string.match(text, "^(%d+)\t([^\t]*)\t?(.*)$")
	if not id then stats.rejected = stats.rejected + 1 return end
	if string.sub(verb, 1, 1) == "%" then
		verb = string.sub(verb, 2)
		payload = payload:gsub("%%(%x%x)", function(h) return string.char(tonumber(h, 16)) end)
	end
	handle(id, verb, payload)
end

local function register()
	if C_ChatInfo and C_ChatInfo.RegisterAddonMessagePrefix then
		C_ChatInfo.RegisterAddonMessagePrefix(REQ)
		C_ChatInfo.RegisterAddonMessagePrefix(REP)
	end
end
register()
WTH.AddHandler("CHAT_MSG_ADDON", onAddon)
WTH.AddHandler("PLAYER_LOGIN", register)
