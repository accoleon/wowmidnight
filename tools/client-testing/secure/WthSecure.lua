-- WowTestHarness secure block (item 560): appended to a loose copy of a Blizzard interface file so it
-- runs untainted under `launch --mods Interface`. Self-contained: every API is captured as a local at
-- file load and no addon-writable global is read.
-- MEASURED: this code is untainted (issecure() true, TargetUnit works), but ANY dynamic code (loadstring,
-- RunScript, securecallfunction of a loaded chunk) taints execution, so there is no secure eval and this
-- block never calls loadstring. Only fixed verbs are secure.
-- Flags.lua is listed in two Blizzard TOCs, so this block runs twice; the second run returns here
-- instead of registering a second frame (one reply per request). WTH_SECURE is the one global read:
-- Blizzard_SharedXMLBase loads before any addon, so no addon can set it first.
if WTH_SECURE then return end
local TargetUnit, ClearTarget, UnitExists, UnitName, UnitIsUnit = TargetUnit, ClearTarget, UnitExists, UnitName, UnitIsUnit
local SendAddonMessage = C_ChatInfo.SendAddonMessage
local RegisterPrefix = C_ChatInfo.RegisterAddonMessagePrefix
local C_Timer_After, CreateFrame, issecure, issecretvalue = C_Timer.After, CreateFrame, issecure, issecretvalue
local type, pairs, tostring = type, pairs, tostring
local strmatch, strsub, strgsub, strformat, tconcat, tsort = string.match, string.sub, string.gsub, string.format, table.concat, table.sort
local floor, ceil, max, huge = math.floor, math.ceil, math.max, math.huge
local Enum_Result = Enum and Enum.SendAddonMessageResult

local REQ, REP = "WTHS", "WTHR"
local CHUNK, PACE, RETRY, MAX_RETRIES = 240, 0.05, 0.5, 40

local function secret(v) return issecretvalue and issecretvalue(v) or false end

local ESC = { ['"'] = '\\"', ['\\'] = '\\\\', ['\n'] = '\\n', ['\r'] = '\\r', ['\t'] = '\\t' }
local function jstr(s)
	return '"' .. strgsub(s, '[%z\1-\31\\"]', function(c) return ESC[c] or strformat("\\u%04x", c:byte()) end) .. '"'
end

local function enc(v, depth)
	if secret(v) then return '"<secret>"' end
	local t = type(v)
	if v == nil then return "null" end
	if t == "boolean" then return v and "true" or "false" end
	if t == "number" then
		if v ~= v or v == huge or v == -huge then return "null" end
		if floor(v) == v and v > -1e15 and v < 1e15 then return strformat("%d", v) end
		return strformat("%.14g", v)
	end
	if t == "string" then return jstr(v) end
	if t == "table" then
		if depth > 8 then return '"[depth-limit]"' end
		local keys, strkey, n = {}, false, 0
		for k in pairs(v) do
			n = n + 1
			if type(k) == "string" then strkey = true; keys[#keys + 1] = k end
		end
		local parts = {}
		if not strkey and n > 0 then
			for i = 1, n do parts[i] = enc(v[i], depth + 1) end
			return "[" .. tconcat(parts, ",") .. "]"
		end
		tsort(keys)
		for i = 1, #keys do parts[i] = jstr(keys[i]) .. ":" .. enc(v[keys[i]], depth + 1) end
		return "{" .. tconcat(parts, ",") .. "}"
	end
	return '"<' .. t .. '>"'
end

local function me()
	local n = UnitName("player")
	if secret(n) then return nil end
	return n
end

local function sendChunks(id, ok, json)
	local body = (ok and "1" or "0") .. json
	local total = max(1, ceil(#body / CHUNK))
	local seq, tries = 1, 0
	local function step()
		if seq > total then return end
			local r = SendAddonMessage(REP, id .. "\t" .. seq .. "/" .. total .. "\t" .. strsub(body, (seq - 1) * CHUNK + 1, seq * CHUNK), "WHISPER", me())
		if Enum_Result and r == Enum_Result.AddonMessageThrottle then
			tries = tries + 1
			if tries > MAX_RETRIES then return end
			C_Timer_After(RETRY, step)
			return
		end
		tries = 0
		seq = seq + 1
		if seq <= total then C_Timer_After(PACE, step) end
	end
	step()
end

local function state(extra)
	local ex = UnitExists("target")
	extra.exists = ex and true or false
	extra.name = ex and UnitName("target") or nil
	extra.isSelf = ex and UnitIsUnit("target", "player") and true or false
	extra.secure = issecure()
	return extra
end

local function handle(id, verb, payload)
	if verb == "target" then
		TargetUnit(payload)
		C_Timer_After(0.2, function() sendChunks(id, true, enc(state({ action = "target", arg = payload }), 0)) end)
	elseif verb == "cleartarget" then
		ClearTarget()
		C_Timer_After(0.2, function() sendChunks(id, true, enc(state({ action = "cleartarget" }), 0)) end)
	else
		sendChunks(id, false, enc({ err = "unknown verb", secure = issecure() }, 0))
	end
end

RegisterPrefix(REQ)
RegisterPrefix(REP)

local frame = CreateFrame("Frame")
frame:RegisterEvent("CHAT_MSG_ADDON")
frame:RegisterEvent("PLAYER_LOGIN")
frame:SetScript("OnEvent", function(_, event, prefix, text, _, sender)
	if event == "PLAYER_LOGIN" then RegisterPrefix(REQ); RegisterPrefix(REP); return end
	if prefix ~= REQ or secret(sender) or secret(text) then return end
	local mine = me()
	if not mine or type(sender) ~= "string" or (sender ~= mine and strmatch(sender, "^([^%-]+)") ~= mine) then return end
	local id, verb, payload = strmatch(text, "^(%d+)\t([^\t]*)\t?(.*)$")
	if id then handle(id, verb, payload) end
end)

WTH_SECURE = { loaded = true, secureAtLoad = issecure() }
