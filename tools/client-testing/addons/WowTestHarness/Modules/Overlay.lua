-------------------------------------------------------------------------------
-- WowTestHarness / Modules/Overlay.lua
--
-- An on-screen, large-font readout of exactly the LFG state the role question
-- turns on, so a *screenshot alone* is unambiguous: the ready popup's drawn
-- "Your Role" line is only ever "Tank"/"Healer"/"Damage" and the client rewrites
-- a missing proposal role ("NONE") to "Damage", so the drawn text cannot tell
-- "NONE" from "DAMAGER".  The raw tuple can, and it is what this frame shows.
--
--   /wth overlay        toggle the readout on/off (it also refreshes itself on
--                       every LFG event while it is shown)
-------------------------------------------------------------------------------

local ADDON_NAME, WTH = ...

local Overlay = {}
WTH.Overlay = Overlay

local VISIBLE = true

local frame = CreateFrame("Frame", "WthRoleOverlay", UIParent)
frame:SetPoint("TOPLEFT", 4, -26)
frame:SetSize(1180, 300)
frame:SetFrameStrata("TOOLTIP")
frame:Hide()

local backdrop = frame:CreateTexture(nil, "BACKGROUND")
backdrop:SetAllPoints()
backdrop:SetColorTexture(0, 0, 0, 0.75)

local text = frame:CreateFontString(nil, "OVERLAY")
text:SetPoint("TOPLEFT", 8, -8)
text:SetPoint("BOTTOMRIGHT", -8, 8)
text:SetJustifyH("LEFT")
text:SetJustifyV("TOP")
text:SetFont(GameFontNormalLarge:GetFont(), 17, "")
text:SetText("")
frame.text = text

-- `pcall` keeps every return the called API gives (a bare `local ok, a, b, ...`
-- silently drops everything past the named variables, which is what made an
-- earlier revision of this module report `numMembers = 0`).
local function Call(fn, ...)
	local ok, t = pcall(function(...) return { fn(...) } end, ...)
	if ok and type(t) == "table" then return t end
	return {}
end

function Overlay.Text()
	local p = Call(GetLFGProposal)
	local numMembers = tonumber(p[11]) or 0

	local lines = {}
	lines[#lines + 1] = "PROPOSAL id=" .. tostring(p[2]) .. " type=" .. tostring(p[3]) ..
		" subtype=" .. tostring(p[4]) .. " role=" .. tostring(p[7]) .. " num=" .. tostring(p[11])

	local members = {}
	for i = 1, math.min(numMembers, 5) do
		local m = Call(GetLFGProposalMember, i)
		members[#members + 1] = i .. ":" .. tostring(m[2]) .. "(lvl" .. tostring(m[3]) ..
			"," .. (m[5] and "acc" or "-") .. ")"
	end
	lines[#lines + 1] = "MEMBERS " .. table.concat(members, "  ")

	local label = rawget(_G, "LFGDungeonReadyDialogRoleLabel")
	lines[#lines + 1] = "DRAWN " .. tostring(label and label:GetText())

	local r = Call(GetLFGRoles)
	lines[#lines + 1] = "GetLFGRoles " .. tostring(r[1]) .. "," .. tostring(r[2]) .. "," .. tostring(r[3]) .. "," .. tostring(r[4])

	local info = Call(GetLFGInfoServer, 1, 1)
	local iparts = {}
	for i = 1, #info do iparts[#iparts + 1] = i .. "=" .. tostring(info[i]) end
	lines[#lines + 1] = "GetLFGInfoServer(1,1) " .. table.concat(iparts, " ")

	local mode = Call(GetLFGMode, 1)
	lines[#lines + 1] = "GetLFGMode(1) " .. tostring(mode[1]) .. "/" .. tostring(mode[2]) ..
		"  GetPartyLFGID " .. tostring((Call(GetPartyLFGID))[1])

	return table.concat(lines, "\n")
end

function Overlay.Refresh()
	if not VISIBLE then return end
	frame:Show()
	text:SetText(Overlay.Text())
end

local events = {
	"LFG_PROPOSAL_SHOW",
	"LFG_PROPOSAL_UPDATE",
	"LFG_PROPOSAL_FAILED",
	"LFG_UPDATE",
	"LFG_ROLE_UPDATE",
	"LFG_QUEUE_STATUS_UPDATE",
	"LFG_ROLE_CHECK_UPDATE",
	"GROUP_ROSTER_UPDATE",
	"PLAYER_ENTERING_WORLD",
	"ADDON_LOADED",
}

local eventFrame = CreateFrame("Frame")
for i = 1, #events do
	pcall(eventFrame.RegisterEvent, eventFrame, events[i])
end
eventFrame:SetScript("OnEvent", function() Overlay.Refresh() end)

WTH.RegisterCommand("overlay", "toggle the on-screen role readout (item 88)", function(arg)
	local a = string.lower(arg or "")
	if a == "off" then VISIBLE = false
	elseif a == "on" then VISIBLE = true
	else VISIBLE = not VISIBLE end
	if VISIBLE then Overlay.Refresh() else frame:Hide() end
	WTH.Print("overlay " .. (VISIBLE and "on" or "off"))
end)
