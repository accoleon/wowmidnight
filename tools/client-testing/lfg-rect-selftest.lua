-- lfg-rect-selftest.lua - the harness's UI -> screen conversion, replayed against the measurement that
-- found its bug (slice `leashverify`, 2026-09-29).
--   run: lua5.1 tools/client-testing/lfg-rect-selftest.lua
--
-- Why this is a test and not a note: the conversion turns a frame's rect into the coordinate an agent
-- hands to `client.sh click`. It was wrong by screenHeight / UIParent:GetHeight() - 6.7% on that client
-- - and the failure mode is silent: the click lands on the neighbouring row of a dense list, which is
-- how a dungeon list gets the wrong row ticked.
--
-- The oracle is the measurement itself. `/wth queue` named the Find Group button at (409,528) where
-- `IsMouseOver()` was true at (383,495) and false at (409,528). The stub frame below has exactly that
-- rect in UI units (341..477 by 517..539), so the pre-fix module must print (409,528) and the fixed one
-- must print the verified (383,495) - 409 * 0.9375 = 383.4, i.e. 720/768.
--
-- A path argument runs the same oracle against another revision, which is how the failing direction is
-- proved: `git show <rev>:…/LFG.lua > /tmp/old.lua; lua5.1 lfg-rect-selftest.lua /tmp/old.lua`

local MODULE = (arg and arg[1]) or "tools/client-testing/addons/WowTestHarness/Modules/LFG.lua"
local printed, commands = {}, {}

local function find(pat)
	for _, line in ipairs(printed) do
		if line:find(pat, 1, true) then return line end
	end
end

-- opts.screenHeight  : what GetScreenHeight() returns (the render height; the primary source)
-- opts.physical      : what GetPhysicalScreenSize() returns (the fallback); nil = API absent
local function loadWith(opts)
	printed, commands = {}, {}
	local WTH = {
		Print = function(m) printed[#printed + 1] = tostring(m) end,
		RegisterCommand = function(name, _desc, fn) commands[name] = fn end,
		AddHandler = function() end, -- the module registers event handlers at load
		Call = function() return { ok = false, error = "not present" } end,
		AddUnavailableApi = function() end,
	}
	_G.UIParent = { GetHeight = function() return 768 end }
	_G.GetCursorPosition = function() return 409, 528 end -- the same UI units the rect is in
	if opts.screenHeight then
		_G.GetScreenHeight = function() return opts.screenHeight end
	else
		_G.GetScreenHeight = nil
	end
	if opts.physical then
		_G.GetPhysicalScreenSize = function() return opts.physical[1], opts.physical[2] end
	else
		_G.GetPhysicalScreenSize = nil
	end
	_G.ScenarioQueueFrame = {} -- one root must exist, or the command returns before the button block
	-- the button slice `queuepath` verified: UI rect 341..477 x 517..539, i.e. centre (409,528) -
	-- the number the old conversion mis-reported, and (383,495) is where the pointer really had to be
	_G.ScenarioQueueFrameFindGroupButton = {
		GetName = function() return "ScenarioQueueFrameFindGroupButton" end,
		GetObjectType = function() return "Button" end,
		GetText = function() return "Find Group" end,
		IsEnabled = function() return true end,
		IsShown = function() return true end,
		GetLeft = function() return 341 end,
		GetTop = function() return 251 end, -- 768-251 = 517 top-down
		GetWidth = function() return 136 end,
		GetHeight = function() return 22 end,
		IsProtected = function() return false end,
		GetScript = function() return nil end,
	}
	local chunk = assert(loadfile(MODULE))
	chunk("WowTestHarness", WTH) -- the module takes (addonName, WTH) as varargs
	assert(type(commands.queue) == "function", "the module did not register /wth queue")
	commands.queue("12")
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

-- case 1: the measured client - the physical display 720 on a 768-unit UIParent -> factor 0.9375
loadWith({ physical = { 1280, 720 } })
check(find("ScenarioQueueFrameFindGroupButton") ~= nil, "the button is reported")
check(
	find("centre=383,495") ~= nil,
	"the centre is the verified (383,495), not the mis-reported (409,528)",
	find("ScenarioQueueFrameFindGroupButton")
)
check(
	find("factor=0.9375") ~= nil,
	"the row names the factor",
	find("ScenarioQueueFrameFindGroupButton")
)
check(
	find("screen=319,484-447,505") ~= nil,
	"both axes are converted",
	find("ScenarioQueueFrameFindGroupButton")
)
check(
	find("factor=0.9375 (UIParent:GetHeight()=768 / screen height 720 via GetPhysicalScreenSize())") ~= nil,
	"the header prints the factor with BOTH inputs and its source",
	find("UI->screen factor")
)
check(
	find("GetCursorPosition()=409.0,528.0 UI -> 383.4,225.0 screen") ~= nil,
	"the cursor oracle prints the client's own pointer in both spaces (the conversion's acceptance)",
	find("cursor oracle")
)
check(
	printed[#printed]:find("cursor oracle", 1, true) ~= nil,
	"the oracle line is LAST, so a screenshot cannot miss it",
	printed[#printed]
)

-- case 2: no display height - GetScreenHeight() is the fallback and must be named as such
loadWith({ screenHeight = 720 })
check(
	find("factor=0.9375 (UIParent:GetHeight()=768 / screen height 720 via GetScreenHeight())") ~= nil,
	"the fallback source is named, and gives the same factor here",
	find("UI->screen factor")
)
check(find("centre=383,495") ~= nil, "and the same converted centre", find("ScenarioQueueFrameFindGroupButton"))

-- case 4 (THE ONE THAT MATTERS): both APIs report, and they disagree - the real client. The physical
-- display says 720, `GetScreenHeight()` says 768 (UIParent's own UI-units height on Wine/X11). Reading
-- `GetScreenHeight()` first makes the factor 1.0 and silently reproduces the original 6.7% error, so this
-- case is the regression guard the other three cannot provide (they make the two APIs interchangeable).
loadWith({ physical = { 1280, 720 }, screenHeight = 768 })
check(
	find("factor=0.9375 (UIParent:GetHeight()=768 / screen height 720 via GetPhysicalScreenSize())") ~= nil,
	"when both report and disagree, the PHYSICAL display decides (768 from GetScreenHeight must not win)",
	find("UI->screen factor")
)
check(
	find("centre=383,495") ~= nil,
	"and the centre is still the verified (383,495), not the 6.7%-out (409,528)",
	find("ScenarioQueueFrameFindGroupButton")
)

-- case 3: nothing readable -> UI coordinates and `factor=?`, never a clickable-looking number 6.7% out
loadWith({})
check(find("factor=?") ~= nil, "an unreadable screen height says so", find("UI->screen factor"))
check(
	find("centre=409,528") ~= nil,
	"and then prints UI coordinates - exactly the pair the measurement recorded as wrong",
	find("ScenarioQueueFrameFindGroupButton")
)

print(fails == 0 and "selftest: ok" or ("selftest: " .. fails .. " failure(s)"))
os.exit(fails == 0 and 0 or 1)
