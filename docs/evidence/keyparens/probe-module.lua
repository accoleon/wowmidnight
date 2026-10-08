-------------------------------------------------------------------------------
-- WowTestHarness / Modules/Probe.lua  (SLICE-LOCAL, throwaway)
--
-- Draws the game's OWN idea of the pointer and its UI geometry as on-screen
-- text, because the character-select screen has no chat frame to print into.
-- It re-parents itself whenever it is not visible, so it also renders on the
-- glue screens (UIParent is hidden there).
-------------------------------------------------------------------------------

local ADDON_NAME, WTH = ...

local f = CreateFrame("Frame", "WTHProbeFrame", UIParent)
f:SetPoint("TOPRIGHT", -4, -4)
f:SetSize(780, 150)
f:SetFrameStrata("TOOLTIP")

local bg = f:CreateTexture(nil, "BACKGROUND")
bg:SetAllPoints(f)
bg:SetColorTexture(0, 0, 0, 0.9)

local t = f:CreateFontString(nil, "OVERLAY")
t:SetPoint("TOPLEFT", f, "TOPLEFT", 4, -4)
t:SetJustifyH("LEFT")
t:SetTextColor(1, 1, 0)
t:SetFont(GameFontNormalLarge:GetFont(), 14, "")
t:SetText("probe loading")

local function safe(fn, ...)
	local ok, a, b, c, d = pcall(fn, ...)
	if not ok then return nil end
	return a, b, c, d
end

local parentName = "UIParent"

local function visible(w)
	if type(w) ~= "table" or type(w.GetObjectType) ~= "function" then return false end
	return safe(function() return w:IsVisible() end) and true or false
end

local function chooseParent()
	local cands = { "WorldFrame", "CharacterSelect", "GlueParent", "CharacterSelectParent",
	                "CharacterCreateFrame", "UIParent" }
	for i = 1, #cands do
		local p = _G[cands[i]]
		if visible(p) and p ~= f then return p, cands[i] end
	end
	local best, bestname, bestarea = nil, "none", 0
	for k, v in pairs(_G) do
		if type(k) == "string" and v ~= f and visible(v) then
			local w, h = safe(function() return v:GetWidth(), v:GetHeight() end)
			local area = (tonumber(w) or 0) * (tonumber(h) or 0)
			if area > bestarea then best, bestname, bestarea = v, k, area end
		end
	end
	if best then return best, bestname end
	return nil, "none"
end

local function tryReparent()
	if f:IsVisible() then return end
	local p, name = chooseParent()
	if p then
		f:SetParent(p)
		f:ClearAllPoints()
		f:SetPoint("TOPRIGHT", p, "TOPRIGHT", -4, -4)
		f:Show()
		parentName = name
	end
end

local function rectOf(name)
	local fr = _G[name]
	if type(fr) ~= "table" or type(fr.GetLeft) ~= "function" then return name .. "=?" end
	local l, b, w, h = safe(function() return fr:GetLeft(), fr:GetBottom(), fr:GetWidth(), fr:GetHeight() end)
	if not l then return name .. "=err" end
	local shown = safe(function() return fr:IsShown() end)
	return string.format("%s[%.0f,%.0f %.0fx%.0f shown=%s]", name, l or -1, b or -1, w or -1, h or -1,
		tostring(shown))
end

local acc, repacc = 0, 0
f:SetScript("OnUpdate", function(_, dt)
	dt = dt or 0
	acc = acc + dt
	repacc = repacc + dt
	if repacc > 1.5 then
		repacc = 0
		pcall(tryReparent)
	end
	if acc < 0.25 then return end
	acc = 0

	local cx, cy = safe(GetCursorPosition)
	local scale = safe(function() return UIParent:GetEffectiveScale() end)
	local sw = safe(GetScreenWidth)
	local sh = safe(GetScreenHeight)
	local pw, ph = safe(GetPhysicalScreenSize)
	local focus = safe(GetMouseFocus)
	local fname = "nil"
	if type(focus) == "table" and type(focus.GetName) == "function" then
		fname = tostring(safe(function() return focus:GetName() end))
	end

	local names = {}
	if type(_G) == "table" then
		for k in pairs(_G) do
			if type(k) == "string" and (string.find(k, "EnterWorld") or string.find(k, "CharacterSelect")) then
				names[#names + 1] = k
			end
		end
	end
	table.sort(names)
	local parts = {}
	for i = 1, math.min(#names, 16) do parts[i] = rectOf(names[i]) end

	t:SetText(string.format(
		"cursor=%.1f,%.1f eff=%.3f scr=%sx%s phys=%sx%s\nfocus=%s parent=%s n=%d\n%s",
		cx or -1, cy or -1, scale or -1, tostring(sw), tostring(sh), tostring(pw), tostring(ph),
		fname, parentName, #names, table.concat(parts, "  ")))
end)

WTH.Print("slice probe module loaded (v2, reparenting)")
