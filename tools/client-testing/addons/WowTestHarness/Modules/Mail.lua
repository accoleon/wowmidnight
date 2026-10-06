-------------------------------------------------------------------------------
-- WowTestHarness / Modules/Mail.lua
--
-- Find the mailbox a headless driver has to right-click.  Roadmap item 347, from slice346-warbound's
-- four rounds: `MailHandler.cpp:72` is `if (!CanOpenMailBox(sendMail.Info.Mailbox)) return;`, and the
-- packet's `Mailbox` guid only comes from a *real* interaction with a mailbox gameobject - so
-- `ShowUIPanel(MailFrame)` makes the frame visible and the send is then silently dropped, which reads
-- as "the harness cannot mail" rather than "the mailbox was never opened".
--
-- The client has no "where is a mailbox" API, so this watches the *tooltip* the object raises under
-- the cursor - the trace slice346-warbound used - and records, per sample, the cursor in both spaces,
-- the tooltip text and whether the mail frame is up.  A driver then:
--
--   /wth mail scan on            start the poller (off by default: it writes to the journal)
--   <sweep>  ./client.sh <slice> move x y   ... over the area the mailbox should be in
--   /wth mail where              report the samples; mailbox=yes marks a tooltip that names a mailbox
--   ./client.sh <slice> click <x> <y> right  on the reported pixel
--   /wth mail open               one-shot: is the mail frame visible *now*?  (mail=1 is the proof)
--   /wth mail scan off
--
-- A sample is kept only when the *tip* changes, so a sweep leaves one line per object rather than one
-- per motion event, and the samples are capped at 64.  They go into the journal (`mailSamples`) as
-- well as the chat frame because the driver reads them with `./client.sh <slice> addon dump` - chat
-- output is only legible from a cropped screenshot.
--
--   /wth mail scan on|off   the poller (0.2 s while on; a new tip -> one sample)
--   /wth mail where         print the samples and force a persist
--   /wth mail mark          record one sample now (the cursor is where you put it)
--   /wth mail open          record one sample now and print whether the mail frame is visible
--   /wth mail clear         drop the samples
-------------------------------------------------------------------------------

local ADDON_NAME, WTH = ...

local Mail = {}
WTH.Mail = Mail

-- 64 samples is a 8x8 sweep; the ring drops the oldest, and every drop is invisible to the driver
-- only if the sweep was denser than it needed to be - so `/wth mail where` prints the count it has.
local CAP = 64
local INTERVAL = 0.2

-- What a mailbox tooltip reads as.  The client is enUS here ("Mailbox"), but a pattern is cheaper to
-- extend than a heuristic: any of these (case-insensitive) marks the sample as a mailbox.
local PATTERNS = { "mailbox", "mail box", "mail" }

Mail.enabled = false
Mail.samples = 0

local function tooltipLines()
	local out = {}
	for i = 1, 4 do
		local fs = rawget(_G, "GameTooltipTextLeft" .. i)
		if type(fs) ~= "table" or type(fs.GetText) ~= "function" then break end
		local ok, text = pcall(function() return fs:GetText() end)
		if not ok or type(text) ~= "string" or text == "" then break end
		out[#out + 1] = text
	end
	return out
end

local function looksLikeMailbox(text)
	local lower = string.lower(text or "")
	for i = 1, #PATTERNS do
		if string.find(lower, PATTERNS[i], 1, true) then return true end
	end
	return false
end

local function mailFrameVisible()
	local ok, f = pcall(function() return MailFrame end)
	if not ok or not WTH.IsWidget(f) then return nil end
	local ok2, v = pcall(function() return f:IsVisible() end)
	if not ok2 or type(v) ~= "boolean" then return nil end
	return v
end

-- One sample: where the cursor is in both spaces, the tooltip under it, and the mail frame's state.
-- `pixel` is null when the UI->screen factor is unreadable (the same refusal the frame probe makes:
-- a coordinate 6.7% out must never look clickable).
local function sample(why)
	local lines = tooltipLines()
	local text = table.concat(lines, " | ")
	local okC, cx, cy = pcall(GetCursorPosition)
	if not okC or type(cx) ~= "number" or type(cy) ~= "number" then return nil end
	local px, py = WTH.UItoPixel(cx, cy)
	local visible = mailFrameVisible()
	local okF, focus = pcall(GetMouseFocus)
	local focusName = nil
	if okF and WTH.IsWidget(focus) then
		local okN, n = pcall(function() return focus:GetName() end)
		if okN and type(n) == "string" and n ~= "" then focusName = n end
	end
	local rec = {
		why = why,
		at = WTH.Now(),
		cursor = { x = cx, y = cy },
		pixel = px and { x = px, y = py } or WTH.NULL,
		tip = text,
		mailbox = looksLikeMailbox(text),
		mailFrame = visible,
		focus = focusName,
	}
	local bucket = WTH.state.mailSamples
	bucket[#bucket + 1] = rec
	if #bucket > CAP then table.remove(bucket, 1) end
	return rec
end

-- The poller keeps the last tip it recorded, so a sweep leaves one sample per object.
Mail.lastTip = nil
local function poll()
	if not Mail.enabled then return end
	local lines = tooltipLines()
	local text = table.concat(lines, " | ")
	if text == Mail.lastTip then return end
	Mail.lastTip = text
	local rec = sample("scan")
	if rec then Mail.samples = Mail.samples + 1 end
	WTH.MarkDirty()
end

-- Created defensively: Core.lua's own rule is that nothing at load may raise (`pcall(CreateFrame)`
-- there, and the offline selftests load these modules under a stub), so a client without the frame
-- API gets a /wth mail that says so instead of a load error.
local pump
do
	local ok, f = pcall(CreateFrame, "Frame")
	if ok and type(f) == "table" then
		pump = f
		pump:SetScript("OnUpdate", function(_, elapsed)
			pump.elapsed = (pump.elapsed or 0) + (elapsed or 0)
			if pump.elapsed < INTERVAL then return end
			pump.elapsed = 0
			pcall(poll)
		end)
	end
end

local function setScan(on)
	Mail.enabled = on and true or false
	if not pump then
		WTH.Print("mail: this client has no frame API - cannot scan")
		Mail.enabled = false
		return false
	end
	if Mail.enabled then
		pump.elapsed = 0
		pump:Show()
		WTH.Print("mail: scanning (one sample per tooltip change) - sweep with ./client.sh <slice> move x y")
	else
		pump:Hide()
		WTH.Print("mail: scan off")
	end
	return Mail.enabled
end

local function line(rec)
	local pixel = "none"
	if type(rec.pixel) == "table" and rec.pixel.x then
		pixel = string.format("%d,%d", math.floor(rec.pixel.x), math.floor(rec.pixel.y))
	end
	return string.format("cursor=%.1f,%.1f pixel=%s tip=%q mailbox=%s mailframe=%s focus=%s",
		rec.cursor.x, rec.cursor.y, pixel, rec.tip, tostring(rec.mailbox), tostring(rec.mailFrame),
		tostring(rec.focus))
end

local function report(force)
	local bucket = WTH.state.mailSamples
	WTH.Print(string.format("mail: %d sample(s) of %d kept (%s mode)", #bucket, CAP,
		Mail.enabled and "scan on" or "scan off"))
	for i = 1, #bucket do
		WTH.Print("mail: #" .. i .. " " .. line(bucket[i]))
	end
	if force then
		local ok, payload = WTH.Persist("mail")
		if ok then WTH.Print(string.format("mail: persisted %d bytes (read it with ./client.sh <slice> addon dump)", #payload)) end
	end
end

WTH.RegisterCommand("mail", "scan on|off · where · mark · open · clear - locate a mailbox and prove it opened (item 347)", function(rest)
	local what, arg = string.match(rest or "", "^%s*(%S*)%s*(.-)%s*$")
	local a = string.lower(what or "")
	if a == "" or a == "where" then
		report(true)
	elseif a == "scan" then
		local on = string.lower(arg or "")
		if on == "on" then
			setScan(true)
		elseif on == "off" then
			setScan(false)
		else
			WTH.Print("usage: /wth mail scan on|off")
		end
	elseif a == "mark" or a == "open" then
		local rec = sample(a)
		if not rec then
			WTH.Print("mail: no sample - the client has no cursor position yet")
			return
		end
		WTH.MarkDirty()
		WTH.Print("mail: " .. line(rec))
		if a == "open" then
			if rec.mailFrame == true then
				WTH.Print("mail: the mail frame IS visible - a send from here carries a real mailbox guid")
			else
				WTH.Print("mail: the mail frame is NOT visible - right-click the mailbox object first (mailbox=yes samples above)")
			end
			report(true)
		end
	elseif a == "clear" then
		WTH.state.mailSamples = {}
		Mail.lastTip = nil
		WTH.Persist("mail")
		WTH.Print("mail: samples cleared")
	else
		WTH.Print("usage: /wth mail scan on|off · where · mark · open · clear")
	end
end)
