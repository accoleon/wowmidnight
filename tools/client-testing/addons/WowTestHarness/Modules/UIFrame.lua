-------------------------------------------------------------------------------
-- WowTestHarness / Modules/UIFrame.lua
--
-- Read a frame's screen geometry and interactive state, so a headless driver can *aim* at it.
-- Roadmap item 347, from slice346-warbound's four rounds: no `CMSG_SEND_MAIL` ever left the client
-- because the compose frame's Send button could not be driven - the driver could not find the
-- button's real rectangle (the mail frames are anchored point-to-point, so GetLeft/GetTop are nil and
-- only Region:GetBoundsRect() answers) and could not tell whether the button was even enabled, which
-- is what made a disabled button look like a dead click path.
--
-- Two halves, one state:
--   * the live half is the bar's `ui_sel_*` group (Screen.lua ids 25-30): `./client.sh <slice> read`
--     decodes the rect, IsEnabled and mouse-focus state of the frame under the cursor - or of a pinned
--     frame - at 4 Hz, with no /reload and no chat round-trip.  This is the aim -> read -> click loop.
--   * the textual half is the commands below, for finding the frame in the first place.
--
--   /wth ui                  -> info (same as below)
--   /wth ui mouse            follow GetMouseFocus() - the default
--   /wth ui select <name>    pin a widget looked up in _G by name
--   /wth ui clear            drop the pin and follow the cursor again
--   /wth ui info             the selected frame's fact line + the bar cells it feeds
--   /wth ui find <substr>    widget globals whose name contains <substr>, with screen rects
--   /wth ui walk <name> [n]  the frame tree under <name>, n levels deep (default 3)
--
-- Keep the design rules Core.lua states: plain Lua 5.1, no libraries, and every client call
-- pcall-guarded (a Frame has no IsEnabled, a FontString no GetChecked - a read must degrade to
-- "unavailable", never raise).
--
-- A pin does not survive /reload: this module's Lua state is rebuilt from the files, so a driver that
-- reloads has to `/wth ui select` again.  The bar's group follows the *pin* while it exists, so a
-- reload silently returns the group to mouse mode - `read` then reports whatever is under the cursor.
-------------------------------------------------------------------------------

local ADDON_NAME, WTH = ...

local UI = {}
WTH.UIFrame = UI

UI.mode = "mouse"   -- "mouse" | "pinned"
UI.frame = nil      -- the pinned widget (only meaningful while mode == "pinned")
UI.name = nil       -- its _G name, for the printouts

-- One client call that may not exist, may be protected, and may return a *secret* value (12.1:
-- comparing one raises and taints the caller - Screen.lua's `num` note measured that on 2026-09-30),
-- so the whole read is inside the pcall and a boolean is converted to a real boolean here rather than
-- compared elsewhere.
local function boolAt(f, method)
	if f == nil then return nil end
	local ok, v = pcall(function() return f[method](f) end)
	if not ok or type(v) ~= "boolean" then return nil end
	return v
end
UI.BoolAt = boolAt

local function widgetAt(name)
	local ok, obj = pcall(function() return rawget(_G, name) end)
	if not ok then return nil end
	if not WTH.IsWidget(obj) then return nil end
	return obj
end
UI.WidgetAt = widgetAt

local function describe(f)
	if f == nil then return nil end
	local ok, name = pcall(function() return f:GetName() end)
	if ok and type(name) == "string" and name ~= "" then return name end
	local ok2, kind = pcall(function() return f:GetObjectType() end)
	if ok2 and type(kind) == "string" then return "<" .. kind .. ">" end
	return "<widget>"
end
UI.Describe = describe

-- The frame the group describes: the pin while it is set, else whatever holds the mouse focus.
function UI.Target()
	if UI.mode == "pinned" and WTH.IsWidget(UI.frame) then return UI.frame end
	local ok, f = pcall(GetMouseFocus)
	if not ok or not WTH.IsWidget(f) then return nil end
	return f
end

-- The frame's rect in the pixels `client.sh move|click x y` takes: x, y (top-left), w, h - or nil
-- when it has no geometry *or* the UI->screen factor is unreadable (WTH.PixelRect refuses the latter
-- on purpose: a coordinate 6.7% out is worse than an absent one).
function UI.Rect(f)
	return WTH.PixelRect(f)
end

-- Snapshot the group once per bar paint.  Every field is a number so the bar's affine encoder takes
-- it unchanged; a field this frame (or client) cannot supply is simply absent, which the encoder
-- writes as field id 0 - the geometry of the bar never depends on the answer.
function UI.Sample()
	local f = UI.Target()
	local out = {}
	UI.target = f
	if f == nil then
		UI.sample = out
		return out
	end
	local x, y, w, h = UI.Rect(f)
	if x then
		out.ui_sel_x, out.ui_sel_y, out.ui_sel_w, out.ui_sel_h = x, y, w, h
	end
	local enabled = boolAt(f, "IsEnabled")
	if enabled ~= nil then out.ui_sel_enabled = enabled and 1 or 0 end
	local ok, focus = pcall(GetMouseFocus)
	if ok and focus ~= nil then out.ui_sel_hover = (focus == f) and 1 or 0 end
	UI.sample = out
	return out
end

-- The state of the bar's group, for `/wth ui info`: everything the group cannot carry (shown,
-- visible, protected, the object type) plus the six values themselves and whether the rect converted.
function UI.Info()
	local f = UI.Target()
	if f == nil then
		WTH.Print("ui: no target - the cursor is not over a widget and no frame is pinned (/wth ui select <name>)")
		return
	end
	local line = WTH.FrameFact(f)
	WTH.Print("ui: target " .. (UI.mode == "pinned" and ("pinned " .. tostring(UI.name)) or "mouse focus"))
	WTH.Print("ui: " .. (line or "no geometry - the frame is unanchored, hidden, or the UI->screen factor is unreadable"))
	if line and string.find(line, "factor=?", 1, true) then
		WTH.Print("ui: the factor is unreadable, so the bar's ui_sel_* cells will be absent rather than 6.7% out")
	end
	WTH.Print(string.format("ui: shown=%s visible=%s protected=%s",
		tostring(boolAt(f, "IsShown")), tostring(boolAt(f, "IsVisible")), tostring(boolAt(f, "IsProtected"))))
	local s = UI.Sample()
	local names = { "ui_sel_x", "ui_sel_y", "ui_sel_w", "ui_sel_h", "ui_sel_enabled", "ui_sel_hover" }
	local parts = {}
	for i = 1, #names do parts[i] = names[i] .. "=" .. tostring(s[names[i]]) end
	WTH.Print("ui: bar cells " .. table.concat(parts, " "))
	WTH.Print("ui: read them live with ./client.sh <slice> read (--wait-for ui_sel_hover=1 / ui_sel_enabled=1)")
end

-- `/wth ui find <substr>`: the widget globals whose name contains the substring, with their facts.
-- Bounded because a whole-_G scan of this client finds thousands of names and the chat frame holds
-- very few lines.
local function findWidgets(needle, limit)
	local names = WTH.ScanGlobalNames(needle or "")
	local shown, skipped = 0, 0
	for i = 1, #names do
		local obj = widgetAt(names[i])
		if obj == nil then
			skipped = skipped + 1
		elseif shown < limit then
			local fact = WTH.FrameFact(obj)
			if fact then
				shown = shown + 1
				WTH.Print("ui: " .. fact)
			end
		end
	end
	WTH.Print(string.format("ui: find %q -> %d widget(s) with geometry (of %d _G name(s) containing it, %d not widgets)",
		tostring(needle), shown, #names, skipped))
end

-- `/wth ui walk <name> [depth]`: a breadth-first walk of one frame's children, one fact line each.
-- Depth 3 is the default because the controls a driver needs (a dialog's buttons) sit one or two
-- levels under its frame, while a full walk of UIParent is thousands of lines.
local function walk(root, maxDepth, limit)
	local queue, out, seen = { { root, 0 } }, 0, 0
	while #queue > 0 and out < limit do
		local node = table.remove(queue, 1)
		local f, depth = node[1], node[2]
		seen = seen + 1
		local fact = WTH.FrameFact(f)
		if fact then
			out = out + 1
			WTH.Print("ui: " .. string.rep("  ", depth) .. fact)
		end
		if depth < maxDepth then
			local ok, kids = pcall(function() return { f:GetChildren() } end)
			if ok and type(kids) == "table" then
				for i = 1, #kids do
					if WTH.IsWidget(kids[i]) then queue[#queue + 1] = { kids[i], depth + 1 } end
				end
			end
		end
	end
	WTH.Print(string.format("ui: walk -> %d line(s), %d node(s) visited", out, seen))
end

WTH.RegisterCommand("ui", "mouse|select <name>|clear|info|find <substr>|walk <name> [n] - read a frame's screen rect and state (item 347)", function(rest)
	local what, arg = string.match(rest or "", "^%s*(%S*)%s*(.-)%s*$")
	local a = string.lower(what or "")
	if a == "" or a == "info" then
		UI.Info()
	elseif a == "mouse" then
		UI.mode, UI.frame, UI.name = "mouse", nil, nil
		WTH.Print("ui: following GetMouseFocus()")
	elseif a == "clear" then
		UI.mode, UI.frame, UI.name = "mouse", nil, nil
		WTH.Print("ui: pin cleared - following GetMouseFocus()")
	elseif a == "select" then
		local name = string.match(arg or "", "^%s*(%S+)%s*$")
		if not name then WTH.Print("usage: /wth ui select <globalName>") return end
		local f = widgetAt(name)
		if f == nil then
			WTH.Print("ui: no widget named '" .. name .. "' in _G - find it with /wth ui find <substr>")
			return
		end
		UI.mode, UI.frame, UI.name = "pinned", f, name
		WTH.Print("ui: pinned " .. (WTH.FrameFact(f) or tostring(name)))
		WTH.Print("ui: the bar's ui_sel_* cells now describe it - ./client.sh <slice> read")
	elseif a == "find" then
		local needle = string.match(arg or "", "^%s*(.-)%s*$")
		if needle == "" then WTH.Print("usage: /wth ui find <substr>") return end
		findWidgets(needle, 24)
	elseif a == "walk" then
		local name, depth = string.match(arg or "", "^%s*(%S+)%s*(%d*)%s*$")
		if not name then WTH.Print("usage: /wth ui walk <globalName> [depth]") return end
		local root = widgetAt(name)
		if root == nil then
			WTH.Print("ui: no widget named '" .. name .. "' in _G")
			return
		end
		walk(root, tonumber(depth) or 3, 60)
	else
		WTH.Print("usage: /wth ui mouse|select <name>|clear|info|find <substr>|walk <name> [depth]")
	end
end)
