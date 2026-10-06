-- ui-frame-selftest.lua - the harness's frame reader (Modules/UIFrame.lua), replayed against the two
-- defects slice 347-mail measured on 2026-10-06.
--
--   run: lua5.1 tools/client-testing/ui-frame-selftest.lua
--
-- Both are *state* bugs, which is why they need a test and not a note: nothing raises, the numbers
-- stay plausible, and a driver acts on them.
--
--   1. `ui_sel_hover` never existed on 12.1, because `GetMouseFocus()` returns nil there (every /wth
--      mail sample recorded `focus=nil`, and `/wth ui clear` + `read` emitted no `ui_sel_*` field at
--      all).  The module now asks the plural `GetMouseFoci()` first and still falls back, so the test
--      pins three shapes: the plural answers (incl. the cursor being over a *child* of the pinned
--      frame - the case a button's own label makes), only the singular answers, and neither does.  The
--      last must stay an ABSENT field, never a fabricated 0 ("the cursor is elsewhere").
--   2. `/wth ui select <unknown>` kept the previous pin, so a mistyped name read the *previous*
--      frame's rect - a plausible number describing the wrong frame, which cost a whole wrong reading
--      (`SendMailSendButton` does not exist in this build and reported the name box).  The pin must be
--      cleared instead, and that must be visible in `UI.mode`/`UI.frame`.
--
-- The stub loads the REAL Core.lua (as lfg-rect-selftest.lua does) and borrows IsWidget/PixelRect from
-- it, so the rect these cases read is the conversion that ships: a copy here would stop testing
-- anything the day the two drifted.
--
-- A path argument runs the same cases against another revision, which is how the failing direction is
-- proved: `git show HEAD~1:…/Modules/UIFrame.lua > /tmp/old.lua; lua5.1 ui-frame-selftest.lua /tmp/old.lua`

local UIFRAME = (arg and arg[1]) or "tools/client-testing/addons/WowTestHarness/Modules/UIFrame.lua"
local CORE = "tools/client-testing/addons/WowTestHarness/Core.lua"

local printed, commands, apis, UI

local function find(pat)
	for _, line in ipairs(printed) do
		if line:find(pat, 1, true) then return line end
	end
end

local function widget(kind, name, parent)
	local w = {
		GetObjectType = function() return kind end,
		GetName = function() return name end,
		IsEnabled = function() return true end,
		GetParent = function() return parent end,
	}
	if kind ~= "FontString" then
		-- the rect lfg-rect-selftest.lua verified: UI 341..477 x 517..539 -> screen 319,484 128x21
		w.GetLeft = function() return 341 end
		w.GetTop = function() return 251 end
		w.GetWidth = function() return 136 end
		w.GetHeight = function() return 22 end
	end
	return w
end

-- opts.plural : install GetMouseFoci (returns opts.foci, or an empty table when it is not given)
-- opts.focus  : install GetMouseFocus returning that widget
-- neither installed = a client with no focus API at all
-- the values are sentinels resolved to this load's widgets: "button", "label", "other"
local function loadWith(opts)
	printed, commands, apis = {}, {}, {}
	local WTH = {
		Print = function(m) printed[#printed + 1] = tostring(m) end,
		RegisterCommand = function(name, _desc, fn) commands[name] = fn end,
		AddHandler = function() end, -- the module registers event handlers at load
		Call = function() return { ok = false, error = "not present" } end,
		AddUnavailableApi = function(n) apis[#apis + 1] = n end,
		ResolveGlobal = function(n)
			local v = rawget(_G, n)
			if type(v) == "function" then return v end
			return nil
		end,
	}
	do
		local C = {
			Print = WTH.Print,
			RegisterCommand = WTH.RegisterCommand,
			AddHandler = WTH.AddHandler,
			Call = WTH.Call,
			AddUnavailableApi = WTH.AddUnavailableApi,
		}
		_G.SlashCmdList = {}
		local core = assert(loadfile(CORE), "cannot load " .. CORE)
		core("WowTestHarness", C) -- Core mutates the table it is handed (how the selftests borrow)
		WTH.IsWidget, WTH.PixelRect, WTH.FrameFact = C.IsWidget, C.PixelRect, C.FrameFact
	end
	_G.UIParent = { GetHeight = function() return 768 end }
	_G.GetScreenHeight = nil
	_G.GetPhysicalScreenSize = function() return 1280, 720 end
	local button = widget("Button", "SendMailMailButton", _G.UIParent)
	local label = widget("FontString", nil, button)
	local other = widget("Button", "SendMailNameEditBox", _G.UIParent)
	_G.SendMailMailButton, _G.SendMailNameEditBox = button, other
	local function resolve(w)
		if w == "button" then return button end
		if w == "label" then return label end
		if w == "other" then return other end
		return w
	end
	_G.GetMouseFoci, _G.GetMouseFocus = nil, nil
	if opts.plural then
		local foci = {}
		for i, w in ipairs(opts.foci or {}) do foci[i] = resolve(w) end
		_G.GetMouseFoci = function() return foci end
	end
	if opts.focus then
		local f = resolve(opts.focus)
		_G.GetMouseFocus = function() return f end
	end
	local chunk = assert(loadfile(UIFRAME), "cannot load " .. UIFRAME)
	chunk("WowTestHarness", WTH)
	assert(type(commands.ui) == "function", "the module did not register /wth ui")
	UI = WTH.UIFrame
	assert(UI ~= nil, "the module did not publish WTH.UIFrame")
	return button, label, other
end

local fails = 0
local function check(ok, what, detail)
	if ok then
		print("ok   " .. what)
	else
		fails = fails + 1
		print("FAIL " .. what .. (detail and ("\n     " .. detail) or ""))
	end
end

-- case 1: the modern plural call answers with the pinned button's own LABEL - the ancestor walk is what
-- makes `ui_sel_hover` mean "the cursor is over this button" (a click at the centre lands on the label)
do
	local button = loadWith({ plural = true, foci = { "label" } })
	commands.ui("select SendMailMailButton")
	check(UI.mode == "pinned" and UI.frame == button, "select <name> pins the widget")
	local s = UI.Sample()
	check(s.ui_sel_hover == 1, "a cursor over the pinned frame's CHILD counts as hover", tostring(s.ui_sel_hover))
	-- the conversion, not a rounding: the verified screen centre of this rect is 383,495 (the same
	-- oracle lfg-rect-selftest.lua pins through the fact line), and the bar's encoder is what turns
	-- these into the integers `read` prints - a policy this module does not own.
	local cx = s.ui_sel_x and (s.ui_sel_x + s.ui_sel_w / 2) or nil
	local cy = s.ui_sel_y and (s.ui_sel_y + s.ui_sel_h / 2) or nil
	check(cx and math.abs(cx - 383.4) < 0.5 and cy and math.abs(cy - 495.0) < 0.5,
		"the pinned rect converts to the verified centre (383,495)",
		tostring(cx) .. "," .. tostring(cy))
	check(s.ui_sel_enabled == 1, "ui_sel_enabled still comes from IsEnabled")
end

-- case 2: the plural call answers with a widget that is neither the pinned frame nor under it - an
-- oracle that always said "hovered" would be worse than none
do
	local _, _, other = loadWith({ plural = true, foci = { "other" } })
	check(UI.mode == "mouse" and UI.Target() == other, "mouse mode follows the topmost focus")
	commands.ui("select SendMailMailButton")
	check(UI.Sample().ui_sel_hover == 0, "a cursor over another widget is 0, not absent")
end

-- case 3: only the singular call exists (an older client) - the fallback must still hover, and the dump
-- must name the missing plural one
do
	loadWith({ focus = "button" })
	commands.ui("select SendMailMailButton")
	check(UI.Sample().ui_sel_hover == 1, "without GetMouseFoci the singular GetMouseFocus is the oracle",
		tostring(UI.Sample().ui_sel_hover))
	check(apis[1] == "GetMouseFoci" and #apis == 1, "the missing plural call is recorded for the dump",
		table.concat(apis, ","))
end

-- case 4: no focus API at all - ui_sel_hover must be ABSENT, never a 0 a driver reads as "elsewhere".
-- The pin's rect still reads: the group degrades per field, which is the bar's whole design.
do
	loadWith({})
	commands.ui("select SendMailMailButton")
	local s = UI.Sample()
	check(s.ui_sel_hover == nil, "no focus API -> ui_sel_hover is absent", tostring(s.ui_sel_hover))
	check(s.ui_sel_x ~= nil, "the rect still reads without a focus API")
	check(#apis == 2 and apis[1] == "GetMouseFoci" and apis[2] == "GetMouseFocus",
		"both missing calls are recorded for the dump", table.concat(apis, ","))
	check(UI.Target() == UI.frame, "with no focus API, mouse mode has no target but the pin still does")
end

-- case 4b: the plural call exists but answers nothing (no widget under the cursor) - same absent field,
-- and only the singular call is reported missing
do
	loadWith({ plural = true })
	commands.ui("select SendMailMailButton")
	check(UI.Sample().ui_sel_hover == nil, "an empty focus answer is 'unknown', not 'elsewhere'")
	check(apis[1] == "GetMouseFocus" and #apis == 1, "only the absent singular call is recorded",
		table.concat(apis, ","))
end

-- case 5 (THE DEFECT): a mistyped name must not leave the previous pin standing - a driver that then
-- reads the bar gets a plausible rect for the wrong frame
do
	loadWith({ plural = true, foci = { "other" } })
	commands.ui("select SendMailMailButton")
	check(UI.mode == "pinned" and UI.name == "SendMailMailButton", "precondition: the button is pinned")
	commands.ui("select SendMailSendButton") -- does not exist in this build (measured 347-mail)
	check(UI.mode == "mouse" and UI.frame == nil and UI.name == nil,
		"an unknown name CLEARS the pin instead of keeping it",
		"mode=" .. tostring(UI.mode) .. " name=" .. tostring(UI.name))
	check(find("pin CLEARED") ~= nil, "and says so", find("no widget named") or printed[#printed])
	check(UI.Target() ~= UI.frame and UI.Target() ~= nil,
		"so the group follows the cursor again, not the stale pin", tostring(UI.name))
end

-- case 6: /wth ui clear is still the explicit way back to the cursor, and Info() with no target stays a
-- sentence rather than an error
do
	loadWith({ plural = true, foci = { "other" } })
	commands.ui("select SendMailMailButton")
	commands.ui("clear")
	check(UI.mode == "mouse" and UI.frame == nil, "clear drops the pin")
	loadWith({})
	commands.ui("info")
	check(find("no target") ~= nil, "info with no target prints a sentence", find("no target") or printed[#printed])
end

print(fails == 0 and "selftest: ok" or ("selftest: " .. fails .. " failure(s)"))
os.exit(fails == 0 and 0 or 1)
