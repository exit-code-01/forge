-- voice.lua - who speaks, when, and what is said to someone who is stuck (ADR-039).
--
-- VOICE.say(id, opts)  speak a line of assets/voice/lines.lua (recorded by
--                      tools/voice/record.py from tools/voice/lines.txt).
--   opts.p      1 small talk, 2 hint, 3 story (default 2): a line cuts off a lesser one;
--               one that finds an equal or greater speaking waits, small talk is dropped
--   opts.once   not again in this run      opts.after  seconds to wait first
-- VOICE.update(dt), VOICE.reset() (new run), VOICE.clear() (nothing left to say)
-- VOICE.guide{...} the hint director, see below.
--
-- A line is heard AND shown (the player can turn the subtitle off). Without a sound
-- device, or without the file, the subtitle alone runs for as long as the line would.
local INC = "assets/voice/"
forge.include("assets/voice/lines.lua")
local LINES = VOICE_LINES or {}
local BY_TEXT = {} -- a line may also be asked for by its words
for id, l in pairs(LINES) do BY_TEXT[l.s .. "|" .. l.t] = id end

VOICE = {}
local V = VOICE
local now = nil      -- { id, p, left }
local waiting = {}   -- { id, p, after, ttl }
local said = {}      -- ids said in this run (opts.once)
local quiet = 0.0    -- seconds since anyone spoke

HUD_SAY = HUD_SAY or forge.hud.say -- the host's own (this file may be loaded again)
local raw = HUD_SAY
local function start(w)
    local l = LINES[w.id]
    local voiced = forge.audio.speak(INC .. w.id .. ".mp3", w.gain or 1.0)
    raw(l.free and l.s .. "*" or l.s, l.t, l.d + 0.25, voiced) -- (*: KEEPER set free, drawn in red)
    now = { id = w.id, p = w.p, left = l.d + 0.15 }
    said[w.id] = true
    quiet = 0.0
    forge.log("voice: " .. w.id)
end

function V.say(id, opts)
    opts = opts or {}
    if not LINES[id] or (opts.once and said[id]) then return false end
    for _, w in ipairs(waiting) do if w.id == id then return false end end
    local w = { id = id, p = opts.p or 2, after = opts.after or 0.0, ttl = opts.ttl or 12.0, gain = opts.gain }
    if opts.once then said[id] = true end
    if w.after <= 0 and (not now or w.p > now.p) and (w.p >= 3 or not CINEMA.active) then start(w) return true end
    if w.p == 1 and w.after <= 0 then return false end
    waiting[#waiting + 1] = w
    return true
end
function V.speaking() return now ~= nil and now.id or nil end
function V.quietFor() return quiet end
function V.length(id) return LINES[id] and LINES[id].d or 0.0 end
function V.text(id) return LINES[id] and LINES[id].t or "..." end
function V.lengthOf(speaker, text) return V.length(BY_TEXT[speaker .. "|" .. text]) end
function V.said(id) return said[id] == true end
function V.clear(fade)
    waiting = {}
    if now then
        forge.audio.hush(fade or 0.2)
        raw("", "", 0.1, true)
        now = nil
    end
end
function V.reset() V.clear() said = {} if V.guideReset then V.guideReset() end end

-- Someone without a recording (Wren) talks: KEEPER keeps silent for that long.
forge.hud.say = function(speaker, text, seconds)
    if now and now.p >= 3 then return end -- the story goes on
    V.clear(0.1)
    local id = BY_TEXT[speaker .. "|" .. text]
    if id then start({ id = id, p = 2 }) return end
    raw(speaker, text, seconds, false)
    now = { id = "text", p = 2, left = seconds or 3.5 }
    quiet = 0.0
end

function V.update(dt)
    quiet = now and 0.0 or quiet + dt
    if now then
        now.left = now.left - dt
        if now.left <= 0 then now = nil end
    end
    for i = #waiting, 1, -1 do
        local w = waiting[i]
        w.after = w.after - dt
        if w.after <= 0 then
            if not CINEMA.active then w.ttl = w.ttl - dt end
            if w.ttl <= 0 then table.remove(waiting, i) end -- the moment has passed
        end
    end
    local best = nil
    for i, w in ipairs(waiting) do
        if w.after <= 0 and (not now or w.p > now.p) and (w.p >= 3 or not CINEMA.active) and (not best or w.p > waiting[best].p) then best = i end
    end
    if best then start(table.remove(waiting, best)) end
end

-- ---- The hint director ------------------------------------------------------------------
-- Each frame the level says where the player is and how far things stand:
--   V.guide{ dt, at = "r7", solved = bool, mark = number, place = vec3, idle = {"s.n1", ...} }
-- mark: any number that changes when something is achieved (a plate pressed, a bell rung,
-- glass broken). Nothing achieved for long enough = stuck, and the hints of that place come
-- one by one: a nudge, a direction, then plainly how. Someone who tries (moves about,
-- achieves half) gets more time than someone who stands still.
local FIRST, NEXT = 38.0, 30.0 -- seconds without progress to the first hint, then between hints
local g = { at = nil, t = 0.0, step = 0, mark = 0, solved = false, still = 0.0, last = nil }
V.hintShown = nil -- the plain hint was given here: the level may show its text, too

function V.guideReset() g = { at = nil, t = 0.0, step = 0, mark = 0, solved = false, still = 0.0, last = nil } V.hintShown = nil end

function V.guide(s)
    if s.at ~= g.at then
        local first = g.at == nil
        g = { at = s.at, t = 0.0, step = 0, mark = s.mark, solved = s.solved, still = 0.0, last = s.place }
        V.hintShown = nil
        if not s.solved then V.say(s.at .. ".in", { p = 2, once = true, after = first and 1.2 or 0.7 }) end
        return
    end
    -- (open for a second: a crate that only rolls over a plate opens nothing for good)
    g.openFor = s.solved and (g.openFor or 0.0) + s.dt or 0.0
    if s.solved and not g.solved and g.openFor > 1.0 then
        g.solved = true
        for i = #waiting, 1, -1 do if waiting[i].id:find(s.at .. ".h", 1, true) == 1 then table.remove(waiting, i) end end
        if now and now.id:find(s.at .. ".h", 1, true) == 1 then V.clear(0.15) end
        V.hintShown = nil
        V.say(s.at .. ".out", { p = 2, once = true, after = 0.5, ttl = 6.0 })
        return
    end
    if s.solved then return end
    g.solved = false
    if s.mark > g.mark then g.mark, g.t = s.mark, math.min(g.t, 6.0) end -- further than ever here: patience again
    if s.place and g.last then
        local d = math.abs(s.place.x - g.last.x) + math.abs(s.place.z - g.last.z)
        g.still = d < 0.25 and g.still + s.dt or 0.0
        if d >= 0.25 then g.last = s.place end
    end
    if not now then g.t = g.t + s.dt * (g.still > 8.0 and 1.6 or 1.0) end
    if g.step < 3 and g.t > (g.step == 0 and FIRST or NEXT) then
        g.step, g.t = g.step + 1, 0.0
        V.say(s.at .. ".h" .. g.step, { p = 2 })
        if g.step == 3 then V.hintShown = s.at end
    end
end
function V.guideState() return g end

-- You fell, or asked to start the room again: a word now and then, not every time.
local fallen, fallT = 0, -100.0
function V.fall(clock, scene) -- scene: said while the mind is under way
    if clock - fallT < (scene and 12.0 or 25.0) then return end
    fallT, fallen = clock, fallen % 3 + 1
    if SURFACE and SURFACE.mem and SURFACE.mem().transmitted then return end -- KEEPER no longer carries us
    V.say("fall." .. fallen, { p = scene and 3 or 1 })
end

-- Out in the open there is no room to be stuck in: after `every` seconds without
-- progress the next line of the list, each once.
local n = { t = 0.0, i = 0, mark = -1 }
function V.nag(s)
    if s.mark ~= n.mark then n.mark, n.t = s.mark, 0.0 end
    if not now then n.t = n.t + s.dt end
    if n.t > s.every and s.list[n.i + 1] then
        n.t, n.i = 0.0, n.i + 1
        V.say(s.list[n.i], { p = 2, once = true })
    end
end
local resetGuide = V.guideReset
function V.guideReset() resetGuide() n = { t = 0.0, i = 0, mark = -1 } fallen, fallT = 0, -100.0 end
function V.markSaid(id) said[id] = true end
