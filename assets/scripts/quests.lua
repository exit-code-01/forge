-- assets/scripts/quests.lua - quests, the people whose trouble they are, the journal and the tracker.
-- Built beside the Missions layer and on top of it: the old missions show in the journal and keep
-- their own rules and save. Levels register quests and people; every word of theirs comes from them.
--
--   QUESTS.define{ id, land, person, title, why, start = fn, ordered, after = { ids },
--       steps = { { id, text, place = {x, z} | fn -> x, z, known = fn, done = fn, hidden = fn,
--                   count = { have = fn, of = n }, optional, on = fn } },
--       gives = { scrap = n, ... } | fn, onDone = fn }
--   QUESTS.PEOPLE.define{ id, name, met = fn, lines = fn, home = fn }
--   QUESTS.begin(id)  QUESTS.did(id, step)  QUESTS.state(id)  QUESTS.track(id)  QUESTS.tracked()
--   QUESTS.goal()     QUESTS.open_lands[land] = true   -- compass and distances there
--
-- Words: id and step ids are letters, digits and _ (they go into the save).

QUESTS = { list = {}, byId = {}, open_lands = {}, PEOPLE = { list = {}, byId = {} } }
local Q = QUESTS
local P = Q.PEOPLE

local function fresh() return { quests = {}, met = {}, tracked = nil, quiet = false, hold = 0 } end
QUEST_MEM = QUEST_MEM or fresh() -- (a hot reload keeps it)
local function M() return QUEST_MEM end

local function mem(id)
    local m = M().quests[id]
    if not m then
        m = { st = 0, done = {} }
        M().quests[id] = m
    end
    return m
end

function Q.define(def)
    def.byStep = {}
    for _, s in ipairs(def.steps) do def.byStep[s.id] = s end
    if not Q.byId[def.id] then
        Q.list[#Q.list + 1] = def
    else
        for i, d in ipairs(Q.list) do if d.id == def.id then Q.list[i] = def end end
    end
    Q.byId[def.id] = def
    return def
end

function P.define(def)
    if not P.byId[def.id] then
        P.list[#P.list + 1] = def
    else
        for i, d in ipairs(P.list) do if d.id == def.id then P.list[i] = def end end
    end
    P.byId[def.id] = def
    return def
end
function P.met(id) return M().met[id] == true end
function P.home(id) local p = P.byId[id] return p ~= nil and p.home ~= nil and p.home() == true end

-- ---- the old missions, as the journal sees them ----------------------------------------------------
local MISSION_LAND = { ascend = "vault", signal = "valley", crossing = "dam" }
local MISSION_WHO = { signal = "wren" }

local function missionOf(id) return Missions and id and id:sub(1, 2) == "m_" and Missions.byId[id:sub(3)] or nil end

-- Where the player is. Levels beyond the first three wrap this.
function Q.here()
    return PACK and PACK.land() or nil
end

function Q.state(id)
    local d = missionOf(id)
    if d then
        local st = Missions.status(d.id)
        return st == 2 and "done" or st == 1 and "open" or "unknown"
    end
    local st = M().quests[id] and M().quests[id].st or 0
    return st == 2 and "done" or st == 1 and "open" or "unknown"
end
function Q.isDone(id, step) return mem(id).done[step] == true end

-- ---- tracking: one thing at a time ------------------------------------------------------------------
function Q.tracked()
    local t = M().tracked
    if t and mem(t).st == 1 then return t end
    if not M().quiet and Missions and Missions.tracked and Missions.status(Missions.tracked) == 1 then
        return "m_" .. Missions.tracked
    end
    return nil
end

local function repush()
    Q.key = nil
    if Missions then Missions.hudKey = nil end
end

-- id: a quest, "m_<mission>", or nil to follow nothing.
function Q.track(id)
    local d = missionOf(id)
    if d then
        if Missions.status(d.id) ~= 1 then return false end
        M().tracked, M().quiet, Missions.tracked = nil, false, d.id
    elseif id then
        if Q.state(id) ~= "open" then return false end
        M().tracked, M().quiet = id, false
    else
        M().tracked, M().quiet = nil, true
        M().quietAt = Missions and Missions.tracked
    end
    repush()
    return true
end

-- A new quest is followed by itself only if nothing of this land is.
local function claims()
    local t = Q.tracked()
    if not t then return true end
    local d = missionOf(t)
    return d ~= nil and MISSION_LAND[d.id] ~= Q.here()
end

-- ---- steps -------------------------------------------------------------------------------------------
local function textOf(v)
    if type(v) == "function" then return v() end
    return v or ""
end

local function countOf(s)
    if not s.count then return nil end
    local have = math.floor(s.count.have() or 0)
    return math.max(0, math.min(have, s.count.of)), s.count.of
end

local function met(s)
    if s.done then return s.done() == true end
    local have, of = countOf(s)
    return have ~= nil and have >= of
end

local function finished(def)
    local m = mem(def.id)
    for _, s in ipairs(def.steps) do
        if not s.optional and not m.done[s.id] then return false end
    end
    return true
end

local function give(gives)
    if type(gives) == "function" then
        gives()
    elseif gives and PACK then
        local m = PACK.mem()
        for k, n in pairs(gives) do
            if m.have[k] then -- what one cannot carry goes into the line, not away
                local take = math.max(0, math.min(n, PACK.MOST[k] - m.have[k]))
                m.have[k], m.store[k] = m.have[k] + take, m.store[k] + n - take
            end
        end
    end
end

local function complete(def, quiet)
    local m = mem(def.id)
    if m.st ~= 1 or not finished(def) then return end
    m.st = 2
    forge.log("quest " .. def.id .. ": done")
    if M().tracked == def.id then M().hold = 6.0 end -- the finished panel lingers
    give(def.gives)
    if def.onDone then def.onDone(quiet) end
    if not quiet then
        forge.hud.toast("Done:  " .. textOf(def.title), 3.5)
        forge.audio.play("assets/sounds/chime.wav", 0.45, 1.0)
    end
end

local function mark(def, s, quiet)
    local m = mem(def.id)
    if m.done[s.id] then return false end
    m.done[s.id] = true
    forge.log("quest " .. def.id .. ": step " .. s.id .. " done")
    if s.on then s.on(quiet) end
    complete(def, quiet)
    return true
end

local function mayFollow(def, s) -- ordered: everything required before it is done
    if not def.ordered or s.optional then return true end
    for _, prev in ipairs(def.steps) do
        if prev == s then return true end
        if not prev.optional and not mem(def.id).done[prev.id] then return false end
    end
    return true
end

-- Explicit completion (given, used, talked to). Counts even before the quest is known.
function Q.did(id, step, quiet)
    local def = Q.byId[id]
    local s = def and def.byStep[step]
    if not s or mem(id).st == 2 or not mayFollow(def, s) then return false end
    return mark(def, s, quiet)
end

local function poll(def, quiet)
    local m = mem(def.id)
    for _, s in ipairs(def.steps) do
        if not m.done[s.id] and (s.done or s.count) then
            if met(s) and mayFollow(def, s) then mark(def, s, quiet) end
        end
        if m.st ~= 1 then return end
    end
    complete(def, quiet) -- (everything was done before one heard of it)
end

local function ready(def)
    for _, id in ipairs(def.after or {}) do
        if Q.state(id) ~= "done" then return false end
    end
    return true
end

function Q.begin(id, quiet)
    local def = Q.byId[id]
    if not def or mem(id).st ~= 0 or not ready(def) then return false end
    local follow = claims()
    mem(id).st = 1
    if def.person then M().met[def.person] = true end
    forge.log("quest " .. id .. ": known")
    if follow then
        M().tracked, M().quiet, M().hold = id, false, 0
        repush()
    end
    if not quiet then
        forge.hud.toast("Journal:  " .. textOf(def.title), 3.5)
        forge.audio.play("assets/sounds/beep_ok.wav", 0.35, 0.8)
    end
    poll(def, quiet)
    return true
end

-- The step lines, as the journal and the panel show them.
local function stepLines(def)
    local m, lines, open = mem(def.id), {}, 0
    for _, s in ipairs(def.steps) do
        local done = m.done[s.id]
        if def.ordered and not done and not s.optional then open = open + 1 end
        if (not done and s.hidden and s.hidden()) or (def.ordered and not done and not s.optional and open > 1) then
            if lines[#lines] ~= "- - -" then lines[#lines + 1] = "- - -" end
        else
            local t = textOf(s.text)
            local have, of = countOf(s)
            if have and not done then t = t .. "  (" .. have .. " / " .. of .. ")" end
            lines[#lines + 1] = (done and "[x] " or "[ ] ") .. t
        end
    end
    return lines
end

local function progress(def)
    local m, n, of, only = mem(def.id), 0, 0, nil
    for _, s in ipairs(def.steps) do
        if not s.optional then
            of, only = of + 1, s
            if m.done[s.id] then n = n + 1 end
        end
    end
    if of == 1 and only.count and n == 0 then
        local have, total = countOf(only)
        return have .. " / " .. total
    end
    return n .. " / " .. of
end

-- ---- places ------------------------------------------------------------------------------------------
local function placeOf(s)
    local p = s.place
    if not p or (s.known and not s.known()) then return nil end
    if type(p) == "function" then return p() end
    if type(p) == "table" then return p[1] or p.x, p[2] or p.z end
    return p.x, p.z -- a vec3
end

-- The known places of the followed quest's open steps.
function Q.places()
    local id = Q.tracked()
    local def, r = id and Q.byId[id], {}
    if not def then return r end
    local m = mem(id)
    for _, s in ipairs(def.steps) do
        if not m.done[s.id] and not (s.hidden and s.hidden()) and mayFollow(def, s) then
            local x, z = placeOf(s)
            if x and z then r[#r + 1] = { x = x, z = z, text = textOf(s.text) } end
        end
    end
    return r
end

function Q.goal(from)
    local places = Q.places()
    if #places == 0 then return nil end
    local pp = from or forge.player.position()
    local best, bestD
    for _, q in ipairs(places) do
        local d = (q.x - pp.x) ^ 2 + (q.z - pp.z) ^ 2
        if not bestD or d < bestD then best, bestD = q, d end
    end
    return best
end

-- ---- journal -----------------------------------------------------------------------------------------
local function title(s) -- "SIGNAL" -> "Signal"
    return s:sub(1, 1):upper() .. s:sub(2):lower()
end

-- Every known thing: { id, person, label, why, steps, value, done }
local function entries()
    local r = {}
    for _, def in ipairs(Q.list) do
        local st = mem(def.id).st
        if st > 0 then
            r[#r + 1] = { id = def.id, key = "q_" .. def.id, person = def.person, label = textOf(def.title), why = textOf(def.why),
                          steps = stepLines(def), value = st == 2 and "tick" or progress(def), done = st == 2 }
        end
    end
    for _, def in ipairs(Missions and Missions.list or {}) do
        local st = Missions.status(def.id)
        if st > 0 then
            local steps, n, of, open = {}, 0, 0, 0
            for _, o in ipairs(def.objectives) do
                local done = Missions.isDone(def.id, o.id)
                if not o.optional then
                    of = of + 1
                    if done then n = n + 1 end
                end
                if def.ordered and not done and not o.optional then open = open + 1 end
                if (o.hidden and o.hidden() and not done) or (def.ordered and not done and not o.optional and open > 1) then
                    if steps[#steps] ~= "- - -" then steps[#steps + 1] = "- - -" end
                else
                    steps[#steps + 1] = (done and "[x] " or "[ ] ") .. textOf(o.text)
                end
            end
            local sub = def.sub or ""
            r[#r + 1] = { id = "m_" .. def.id, key = "w_" .. def.id, person = MISSION_WHO[def.id], label = title(def.title),
                          why = sub ~= "" and (sub:sub(1, 1):upper() .. sub:sub(2) .. ".") or "", steps = steps,
                          value = st == 2 and "tick" or (n .. " / " .. of), done = st == 2 }
        end
    end
    return r
end

local function nameOf(id)
    local p = P.byId[id]
    return p and p.name or title(id)
end

function Q.journal()
    local rows, details = {}, {}
    local all, tracked = entries(), Q.tracked()
    local function add(e, group)
        local on = e.id == tracked
        rows[#rows + 1] = { id = e.key, label = e.label, group = group, value = e.value, dim = e.done, mark = on and "blue" or nil }
        details[e.key] = { title = e.label:upper(), text = e.why, steps = e.steps, costs = {},
                           action = not e.done and (on and "Stop following" or "Follow") or nil }
    end
    -- people first: those with something open, then where the others are, then the way itself
    local who, seen = {}, {}
    for _, p in ipairs(P.list) do who[#who + 1], seen[p.id] = p.id, true end
    for _, e in ipairs(all) do
        if e.person and not seen[e.person] then who[#who + 1], seen[e.person] = e.person, true end
    end
    local idle = {}
    for _, id in ipairs(who) do
        local open = false
        for _, e in ipairs(all) do
            if e.person == id and not e.done then add(e, nameOf(id)) open = true end
        end
        if not open and P.met(id) then idle[#idle + 1] = id end
    end
    for _, id in ipairs(idle) do
        local p = P.byId[id]
        local line = p and textOf(p.lines) or ""
        if line ~= "" then
            rows[#rows + 1] = { id = "p_" .. id, label = line, group = nameOf(id), value = "" }
            details["p_" .. id] = { title = nameOf(id):upper(), text = line, costs = {} }
        end
    end
    for _, e in ipairs(all) do
        if not e.person and not e.done then add(e, "The way") end
    end
    for _, e in ipairs(all) do
        if e.done then add(e, "Behind us") end
    end
    return rows, details
end

-- The book's action on a journal row.
function Q.follow(key)
    local kind, id = key:match("^([qw])_(.+)$")
    if not kind then return end
    if kind == "w" then id = "m_" .. id end -- (the way: an old mission)
    Q.track(Q.tracked() ~= id and id or nil)
end

-- Is there anything of one's own to read? (opens the book before anything is carried)
function Q.any()
    for _, def in ipairs(Q.list) do
        if mem(def.id).st > 0 then return true end
    end
    return Q.here() == "valley" and Missions ~= nil and Missions.byId.signal ~= nil and Missions.status("signal") > 0
end

-- ---- tracker: the panel and the compass --------------------------------------------------------------
-- True while the panel is this file's (Missions then keeps off it).
function Q.panel()
    local t = M().tracked
    return (t ~= nil and M().quests[t] ~= nil) or M().quiet
end

local function push(pp)
    local t = M().tracked
    local def = t and Q.byId[t]
    local head, lines = "", {}
    if def then
        head, lines = textOf(def.title):upper(), stepLines(def)
        if mem(t).st == 2 then
            head = head .. "  (done)"
        elseif Q.open_lands[Q.here() or ""] then
            local g = Q.told() and Q.goal(pp)
            if g then lines[#lines + 1] = math.floor(math.sqrt((g.x - pp.x) ^ 2 + (g.z - pp.z) ^ 2) + 0.5) .. " m" end
        end
    elseif not M().quiet then
        return
    end
    local key = head .. "|" .. table.concat(lines, "|")
    if key ~= Q.key then
        Q.key = key
        forge.hud.set_mission(head, lines)
    end
end

-- In open country the way is not written on the sky: only when one has asked for it, and for a while.
Q.shy = {}      -- lands where it is so
Q.asked = 0.0   -- seconds left
function Q.told() return not Q.shy[Q.here() or ""] or Q.asked > 0 end

-- What the map marks, but of the places to go only the nearest: that one keeps to the compass's edge.
function Q.compassMarks(pp)
    local marks = {}
    for _, k in ipairs(BOOK and BOOK.marksAt and BOOK.marksAt(pp) or {}) do
        if k.kind ~= "goal" then marks[#marks + 1] = k end
    end
    local g = Q.told() and Q.goal(pp)
    if g then marks[#marks + 1] = { kind = "goal", x = g.x, z = g.z, label = g.text } end
    return marks
end

-- The host's compass, where it has one.
local function compass(pp)
    if not forge.hud.set_compass then return end
    local want = Q.open_lands[Q.here() or ""] == true
    if want ~= Q.compassOn then
        Q.compassOn = want
        forge.hud.set_compass(want)
    end
    if not want then return end
    forge.hud.compass_marks(Q.compassMarks(pp))
end

local slow = 0
function Q.update(dt, pp)
    Q.asked = math.max(0.0, Q.asked - dt)
    local quiet = Q.settle -- (just loaded: what was already true is not news)
    Q.settle = false
    for _, p in ipairs(P.list) do
        if p.met and not M().met[p.id] and p.met() then M().met[p.id] = true end
    end
    for _, def in ipairs(Q.list) do
        local m = mem(def.id)
        if m.st == 0 then
            if ready(def) and (def.start and def.start() or (not def.start and def.after)) then Q.begin(def.id, quiet) end
        elseif m.st == 1 then
            poll(def, quiet)
        end
    end
    local t = M().tracked
    if t and M().quests[t] and M().quests[t].st == 2 then
        M().hold = (M().hold or 0) - dt
        if M().hold <= 0 then
            M().tracked = nil
            repush()
        end
    end
    if M().quiet and Missions and Missions.tracked ~= M().quietAt then
        M().quiet = false -- a new mission began: show it
        repush()
    end
    slow = slow - dt
    if slow <= 0 or Q.key == nil then
        slow = 0.5
        push(pp)
    end
    compass(pp)
end

-- ---- save, load, reset -------------------------------------------------------------------------------
-- One line: "T:<tracked>;H:<quiet>;M:<people met>;<quest>:<state>:<steps done>;..."
function Q.save()
    local met, ids, r = {}, {}, {}
    for id in pairs(M().met) do met[#met + 1] = id end
    table.sort(met)
    r[#r + 1] = "T:" .. (M().tracked or "")
    r[#r + 1] = "H:" .. (M().quiet and "1" or "0")
    r[#r + 1] = "M:" .. table.concat(met, ",")
    for id in pairs(M().quests) do ids[#ids + 1] = id end
    table.sort(ids)
    for _, id in ipairs(ids) do
        local m, steps = M().quests[id], {}
        for s in pairs(m.done) do steps[#steps + 1] = s end
        table.sort(steps)
        if m.st > 0 or #steps > 0 then r[#r + 1] = id .. ":" .. m.st .. ":" .. table.concat(steps, ",") end
    end
    return table.concat(r, ";")
end

function Q.load(text) -- nil: a save from before there were quests
    QUEST_MEM = fresh()
    for part in (text or ""):gmatch("[^;]+") do
        local head, rest = part:match("^([%w_]+):(.*)$")
        if head == "T" then
            M().tracked = rest ~= "" and rest or nil
        elseif head == "H" then
            M().quiet = rest == "1"
        elseif head == "M" then
            for id in rest:gmatch("[%w_]+") do M().met[id] = true end
        elseif head then
            local st, steps = rest:match("^(%d):(.*)$")
            if st then
                local m = mem(head)
                m.st = tonumber(st)
                for s in steps:gmatch("[%w_]+") do m.done[s] = true end
            end
        end
    end
    M().quietAt = Missions and Missions.tracked
    Q.settle = true
    repush()
end

function Q.reset()
    QUEST_MEM = fresh()
    Q.settle = false
    repush()
end

-- ---- the two one already knows -----------------------------------------------------------------------
-- (A level may define them again with more to say.)
P.define({ id = "wren", name = "Wren",
    met = function() return Missions ~= nil and Missions.byId.signal ~= nil and Missions.status("signal") > 0 end,
    lines = function() return "In the valley, by the relay." end })
P.define({ id = "bram", name = "Bram",
    met = function() return ENDING ~= nil and ENDING.mem().line > 0 end,
    lines = function() return "At the cable station on the dam." end })
