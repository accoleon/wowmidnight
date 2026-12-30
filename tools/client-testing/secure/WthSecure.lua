-- WowTestHarness secure block (item 560): appended to a loose copy of a Blizzard interface file so it
-- runs untainted under `launch --mods Interface`. Self-contained: every API is captured as a local at
-- file load and no addon-writable global is read.
-- MEASURED: this code is untainted (issecure() true, TargetUnit works), but ANY dynamic code (loadstring,
-- RunScript, securecallfunction of a loaded chunk) taints execution, so there is no secure eval and this
-- block never calls loadstring. Only fixed verbs are secure.
-- Flags.lua is listed in two Blizzard TOCs, so this block runs twice; the second run returns here
-- instead of registering a second frame (one reply per request). WTH_SECURE is the one global read:
-- Blizzard_SharedXMLBase loads before any addon, so no addon can set it first.
-- Character list pick: `client.sh launch --character NAME` writes NAME into WTH_PICK_NAME in the installed
-- copy. In the glue screens this block selects that character in the list (the list's own selectGuid
-- route, lastCharacterIndex and a deferred CharacterSelect_SelectCharacter) and returns; nothing below
-- runs at the glue screens.
-- World entry: `client.sh launch --enter` sets WTH_ENTER in the installed copy. The block then enters the
-- world as soon as the character list allows it, with the picked character when WTH_PICK_NAME names one.
-- A client that lost its worldserver lands on the realm list, which shows the realm as it was when the list was
-- fetched. While the realm is offline the block disconnects and logs in again with WTH_ACCOUNT, which fetches a
-- new list, so a restarted worldserver gets its client back without a new game process.
local WTH_PICK_NAME = ""
local WTH_ENTER = false
local WTH_ACCOUNT, WTH_PASSWORD = "", ""
if C_Glue and C_Glue.IsOnGlueScreen and C_Glue.IsOnGlueScreen() then
	if WTH_ENTER then
		local entered = false
		CreateFrame("Frame"):SetScript("OnUpdate", function()
			if entered or not (CharacterSelect and CharacterSelect:IsVisible()) then return end
			if not IsCharacterListReceived() or not CharacterSelect_AllowedToEnterWorld() then return end
			if WTH_PICK_NAME ~= "" then
				local info = GetBasicCharacterInfo(GetCharacterGUID(GetCharacterSelection()))
				if not info or info.characterName ~= WTH_PICK_NAME then return end
			end
			entered = true
			CharacterSelect_EnterWorld()
		end)
		local waited = 0
		CreateFrame("Frame"):SetScript("OnUpdate", function(_, elapsed)
			local atRealms = RealmListUI and RealmListUI:IsVisible()
			local atLogin = AccountLogin and AccountLogin:IsVisible() and WTH_ACCOUNT ~= ""
				and C_Login.GetState().auroraState == LE_AURORA_STATE_NONE
			if not atRealms and not atLogin then waited = 0 return end
			waited = waited + elapsed
			if waited < (atRealms and 1 or 3) then return end
			waited = 0
			if atRealms then
				RealmList_OnCancel()
			else
				C_Login.ClearLastError()
				AccountLogin.UI.PasswordEditBox:SetText(WTH_PASSWORD)
				C_Login.Login(WTH_ACCOUNT, AccountLogin.UI.PasswordEditBox)
			end
		end)
	end
	if WTH_PICK_NAME ~= "" then
		local pick = CreateFrame("Frame")
		pick:RegisterEvent("CHARACTER_LIST_UPDATE")
		pick:SetScript("OnEvent", function()
			for i = 1, GetNumCharacters(true) do
				local guid = GetCharacterGUID(i)
				local info = guid and GetBasicCharacterInfo(guid)
				if info and info.characterName == WTH_PICK_NAME then
					SetCVar("lastCharacterIndex", i - 1)
					if CharacterSelect then CharacterSelect.selectGuid = guid end
					C_Timer.After(0, function()
						if CharacterSelect_SelectCharacter and CharacterSelectListUtil then
							CharacterSelect_SelectCharacter(CharacterSelectListUtil.GetIndexFromCharID(i), true)
						end
					end)
					return
				end
			end
		end)
	end
	return
end
if WTH_SECURE then return end
local TargetUnit, ClearTarget, UnitExists, UnitName, UnitIsUnit = TargetUnit, ClearTarget, UnitExists, UnitName, UnitIsUnit
local SendAddonMessage = C_ChatInfo.SendAddonMessage
local RegisterPrefix = C_ChatInfo.RegisterAddonMessagePrefix
local C_Timer_After, CreateFrame, issecure, issecretvalue = C_Timer.After, CreateFrame, issecure, issecretvalue
local type, pairs, tostring = type, pairs, tostring
local strmatch, strsub, strgsub, strformat, tconcat, tsort = string.match, string.sub, string.gsub, string.format, table.concat, table.sort
local floor, ceil, max, huge = math.floor, math.ceil, math.max, math.huge
local Enum_Result = Enum and Enum.SendAddonMessageResult
-- item 639: power trace + spec swap + action placement (fixed verbs; UnitPower is secret to addon code)
local UnitPower, UnitPowerMax, GetTime, tonumber = UnitPower, UnitPowerMax, GetTime, tonumber
-- item 939: the target's health (UnitHealth is secret to addon code)
local UnitHealth, UnitHealthMax, UnitExists, UnitName, UnitIsUnit = UnitHealth, UnitHealthMax, UnitExists, UnitName, UnitIsUnit
local SetSpec = (C_SpecializationInfo and C_SpecializationInfo.SetSpecialization) or SetSpecialization
local GetSpec = (C_SpecializationInfo and C_SpecializationInfo.GetSpecialization) or GetSpecialization
local PickupSpell = (C_Spell and C_Spell.PickupSpell) or PickupSpell
local PlaceAction, ClearCursor = PlaceAction, ClearCursor
-- the recording UI: the damage meter's sessions and the seeded CVars
local ResetMeter = C_DamageMeter and C_DamageMeter.ResetAllCombatSessions
local MeterSessions = C_DamageMeter and C_DamageMeter.GetAvailableCombatSessions
local GetCVar = C_CVar.GetCVar

local REQ, REP = "WTHS", "WTHR"
local CHUNK, PACE, RETRY, MAX_RETRIES = 240, 0.05, 0.5, 40

local function secret(v) return issecretvalue and issecretvalue(v) or false end

local ESC = { ['"'] = '\\"', ['\\'] = '\\\\', ['\n'] = '\\n', ['\r'] = '\\r', ['\t'] = '\\t' }
local function jstr(s)
	return '"' .. strgsub(s, '[%z\1-\31\\"]', function(c) return ESC[c] or strformat("\\u%04x", c:byte()) end) .. '"'
end

local function enc(v, depth)
	if secret(v) and not issecure() then return '"<secret>"' end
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

-- a secret number cannot leave in an addon message; secure code may compare it, so rebuild it bit by bit
local function plain(v)
	if not secret(v) then return v end
	local acc = 0
	for b = 22, 0, -1 do
		local step = 2 ^ b
		if v >= acc + step then acc = acc + step end
	end
	return acc
end
local PT = { armed = false, t0 = 0, min = 0, max = 0, samples = {}, n = 0 }
local function ptSample(tag)
	local m, h = plain(UnitPower("player", 0)), plain(UnitPower("player", 9))
	if m < PT.min then PT.min = m end
	if m > PT.max then PT.max = m end
	PT.n = PT.n + 1
	if #PT.samples < 40 then PT.samples[#PT.samples + 1] = { t = floor((GetTime() - PT.t0) * 1000), mana = m, hp = h, ev = tag } end
end
local ptFrame = CreateFrame("Frame")
ptFrame:SetScript("OnEvent", function(_, event, unit, ptype)
	if not PT.armed or unit ~= "player" then return end
	if event == "UNIT_SPELLCAST_SUCCEEDED" then ptSample("cast") return end
	if ptype == "MANA" or ptype == "HOLY_POWER" then ptSample(ptype == "MANA" and "m" or "h") end
end)

local function handle(id, verb, payload)
	if verb == "powerarm" then
		local m = plain(UnitPower("player", 0))
		PT.armed, PT.t0, PT.min, PT.max, PT.samples, PT.n = true, GetTime(), m, m, {}, 0
		ptSample("arm")
		ptFrame:RegisterUnitEvent("UNIT_POWER_FREQUENT", "player")
		ptFrame:RegisterUnitEvent("UNIT_POWER_UPDATE", "player")
		ptFrame:RegisterUnitEvent("UNIT_SPELLCAST_SUCCEEDED", "player")
		sendChunks(id, true, enc({ action = "powerarm", mana = m, maxMana = plain(UnitPowerMax("player", 0)), hp = plain(UnitPower("player", 9)), secure = issecure() }, 0))
		return
	elseif verb == "powertrace" then
		ptSample("read")
		sendChunks(id, true, enc({ action = "powertrace", min = PT.min, max = PT.max, maxMana = plain(UnitPowerMax("player", 0)), n = PT.n, samples = PT.samples, secure = issecure() }, 0))
		return
	elseif verb == "targethealth" then
		local ex = UnitExists("target") and true or false
		local hp = ex and plain(UnitHealth("target")) or nil
		local maxHp = ex and plain(UnitHealthMax("target")) or nil
		sendChunks(id, true, enc({ action = "targethealth", exists = ex, name = ex and UnitName("target") or nil,
			hp = hp, maxHp = maxHp, full = (ex and hp == maxHp) and 1 or 0,
			targetOfTarget = UnitExists("targettarget") and UnitName("targettarget") or nil,
			targetOfTargetOnIt = UnitIsUnit("targettargettarget", "target") and 1 or 0, secure = issecure() }, 0))
		return
	elseif verb == "spec" then
		local idx = tonumber(payload)
		if idx then SetSpec(idx) end
		C_Timer_After(0.2, function() sendChunks(id, true, enc({ action = "spec", arg = payload, current = GetSpec(), secure = issecure() }, 0)) end)
		return
	elseif verb == "meterreset" or verb == "uistate" then
		if verb == "meterreset" and ResetMeter then ResetMeter() end
		C_Timer_After(0.3, function()
			local sessions = MeterSessions and MeterSessions()
			sendChunks(id, true, enc({ action = verb, player = me(), sessions = sessions and #sessions or nil,
				latestSplashScreen = GetCVar("latestSplashScreen"), cameraSavedDistance = GetCVar("cameraSavedDistance"),
				cameraSavedPitch = GetCVar("cameraSavedPitch"), secure = issecure() }, 0))
		end)
		return
	elseif verb == "placeaction" then
		local sp, slot = strmatch(payload or "", "^(%d+)%s+(%d+)$")
		if sp then PickupSpell(tonumber(sp)); PlaceAction(tonumber(slot)); ClearCursor() end
		sendChunks(id, true, enc({ action = "placeaction", arg = payload, secure = issecure() }, 0))
		return
	end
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
