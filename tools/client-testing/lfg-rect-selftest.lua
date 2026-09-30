-- lfg-rect-selftest.lua - the harness's UI -> screen conversion, checked against the measurement that
-- found its bug (slice `leashverify`, 2026-09-29).
--   run: lua5.1 tools/client-testing/lfg-rect-selftest.lua
--
-- Why this is a test and not a note: the conversion turns a frame's rect into the coordinate an agent
-- hands to `client.sh click`. It was wrong by screenH / UIParentH - 6.7% on that client - and the
-- failure mode is silent: the click lands on the neighbouring row of a dense list, which is how a
-- dungeon list gets the wrong row ticked. The oracle below is the measurement that found it:
-- `/wth queue` named the Find Group button at (409,528), where `IsMouseOver()` was true at (383,495)
-- and false at (409,528).

-- A path argument lets the same oracle be run against another revision of the module, which is how the
-- failing direction is proved: `git show <rev>:…/LFG.lua > /tmp/old.lua; lua5.1 lfg-rect-selftest.lua /tmp/old.lua`
local MODULE = (arg and arg[1]) or "tools/client-testing/addons/WowTestHarness/Modules/LFG.lua"
local printed, commands = {}, {}

local function find(pat)
	for _, line in ipairs(printed) do
		if line:find(pat, 1, true) then return line end
	end
end

local function loadWith(screenSize)
	printed, commands = {}, {}
	local WTH = {
		Print = function(m) printed[#printed + 1] = tostring(m) end,
		RegisterCommand = function(name, _desc, fn) commands[name] = fn end,
		AddHandler = function() end, -- the module registers event handlers at load
		Call = function() return { ok = false, error = "not present" } end,
		AddUnavailableApi = function() end,
	}
	_G.UIParent = { GetHeight = function() return 768 end, GetEffectiveScale = function() return 1 end }
	if screenSize then
		_G.GetPhysicalScreenSize = function() return screenSize[1], screenSize[2] end
	else
		_G.GetPhysicalScreenSize = nil
	end
	_G.ScenarioQueueFrame = {} -- one root must exist, or the command returns before the button block
	-- the button slice `queuepath` verified, with the UI rect the old conversion reported as (409,528)
	_G.ScenarioQueueFrameFindGroupButton = {
		GetName = function() return "ScenarioQueueFrameFindGroupButton" end,
		GetObjectType = function() return "Button" end,
		GetText = function() return "Find Group" end,
		IsEnabled = function() return true end,
		IsShown = function() return true end,
		GetLeft = function() return 341 end, -- 341..476 -> centre x 409 in UI units
		GetTop = function() return 251 end, -- 768-251 = 517 top-down, 517..539 -> centre y 528
		GetWidth = function() return 135 end,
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

-- the measured client: UIParent 768 UI units, screen 720 px -> factor 0.9375
loadWith({ 1280, 720 })
check(find("ScenarioQueueFrameFindGroupButton") ~= nil, "the button is reported")
check(
	find("centre=382,495") ~= nil,
	"the centre is the verified (382,495), not the old (409,528)",
	find("ScenarioQueueFrameFindGroupButton")
)
check(find("factor=0.9375") ~= nil, "the factor is named (720/768)", find("ScenarioQueueFrameFindGroupButton"))
check(find("screen=319,484-446,505") ~= nil, "both axes are converted", find("ScenarioQueueFrameFindGroupButton"))

-- no screen size readable -> UI coordinates and an explicit `factor=?`, never a clickable-looking
-- number that is 6.7% out
loadWith(nil)
check(
	find("centre=408,528") ~= nil,
	"an unreadable screen size prints UI coordinates",
	find("ScenarioQueueFrameFindGroupButton")
)
check(find("factor=?") ~= nil, "and says the factor is unknown", find("ScenarioQueueFrameFindGroupButton"))

print(fails == 0 and "selftest: ok" or ("selftest: " .. fails .. " failure(s)"))
os.exit(fails == 0 and 0 or 1)
