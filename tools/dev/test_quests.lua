-- tools/dev/test_quests.lua - quests, people, the journal, the tracker (quests.lua, book.lua).
-- cp tools/dev/test_quests.lua build/_run/<dir>/build/_cmd.lua ; about 25 s; 34 lines "T> PASS", then "T> DONE".
local Q = {}
local function log(s) forge.log("T> " .. s) end
local function act(fn) Q[#Q + 1] = { k = "a", fn = fn } end
local function wait(t) Q[#Q + 1] = { k = "w", t = t } end
local function chk(name, fn) act(function() local ok, r, more = pcall(fn) log((ok and r) and ("PASS " .. name) or ("FAIL " .. name .. "  " .. tostring(r) .. " " .. tostring(more))) end) end
local function key(k) act(function() forge.hud.book_key(k) end) wait(0.2) end
local S = QUESTS
local F = {} -- what the test's quests ask about
local function me() return forge.player.position() end
local function row(rows, id) for i, r in ipairs(rows) do if r.id == id then return r, i end end end
local function steps(id) local _, d = S.journal() return table.concat(d["q_" .. id].steps, "|") end

local function define()
    S.PEOPLE.define({ id = "tess", name = "Tess", met = function() return F.met_tess end, lines = function() return "Mends a net by the door." end })
    S.PEOPLE.define({ id = "odo", name = "Odo", met = function() return F.met_odo end, lines = function() return "Counts the lamps." end })
    S.define({ id = "t_net", land = "vault", person = "tess", title = "The Net", why = "Tess wants to fish again.",
        start = function() return F.net end,
        steps = {
            { id = "rope", text = "Rope", place = function() return me().x + 30, me().z end },
            { id = "float", text = "A float", place = { 5000, 5000 }, known = function() return F.knows end, done = function() return F.float end },
            { id = "weights", text = "Stones", count = { have = function() return F.stones or 0 end, of = 3 }, place = { 4000, 0 } },
            { id = "secret", text = "The hidden one", optional = true, hidden = function() return not F.seen end },
        },
        gives = { scrap = 4 }, onDone = function() F.ended = (F.ended or 0) + 1 end })
    S.define({ id = "t_path", title = "The Path", why = "Over the ridge.", ordered = true,
        steps = { { id = "one", text = "First" }, { id = "two", text = "Second", on = function() F.on = (F.on or 0) + 1 end }, { id = "three", text = "Third" } } })
    S.define({ id = "t_after", person = "tess", title = "After", why = "Then.", after = { "t_net" }, steps = { { id = "a", text = "A" } } })
    S.define({ id = "t_more", title = "More", why = "More.", steps = { { id = "a", text = "A" } } })
end

wait(1.5)
act(function() define() S.reset() Missions.reset() PACK.reset() end) wait(0.3)
chk("defined is unknown", function() return S.state("t_net") == "unknown" and S.state("nothing") == "unknown" end)
chk("start false: stays unknown", function() return S.state("t_net") == "unknown" end)
chk("the old mission of this land is followed", function() return S.tracked() == "m_ascend", S.tracked() end)
act(function() F.net = true end) wait(0.3)
chk("start true: known", function() return S.state("t_net") == "open" end)
chk("it does not take over from this land's mission", function() return S.tracked() == "m_ascend", S.tracked() end)
chk("track: followed", function() return S.track("t_net") and S.tracked() == "t_net" and S.panel() end)
chk("hidden step shows as dashes", function() return steps("t_net"):find("- - -", 1, true) and not steps("t_net"):find("hidden one"), steps("t_net") end)
chk("goal is the nearest known place", function() local g = S.goal() return g and g.text == "Rope", g and g.text end)
chk("an unknown place is not offered", function() local p = S.places() return #p == 2, #p end)
act(function() F.knows = true end)
chk("once known it is", function() return #S.places() == 3, #S.places() end)
act(function() F.stones = 1 end) wait(0.2)
chk("count shows how many", function() return steps("t_net"):find("Stones  (1 / 3)", 1, true) ~= nil, steps("t_net") end)
act(function() F.float = true end) wait(0.3)
chk("done() is polled", function() return S.isDone("t_net", "float") and not S.isDone("t_net", "rope") end)
chk("steps in any order: did", function() return S.did("t_net", "rope") and S.isDone("t_net", "rope") and S.state("t_net") == "open" end)
chk("after: not before the other is done", function() return not S.begin("t_after") and S.state("t_after") == "unknown" end)
act(function() F.stones = 3 end) wait(0.3)
chk("count full: quest done", function() return S.state("t_net") == "done" and F.ended == 1, S.state("t_net") end)
chk("it gives", function() return PACK.mem().have.scrap == 4, PACK.mem().have.scrap end)
chk("after: known once the other is done", function() return S.state("t_after") == "open", S.state("t_after") end)
chk("ordered refuses a later step", function() S.begin("t_path") return not S.did("t_path", "two") and not F.on end)
chk("ordered shows only the next", function() return steps("t_path") == "[ ] First|- - -", steps("t_path") end)
chk("ordered takes them in turn, on() once", function()
    return S.did("t_path", "one") and S.did("t_path", "two") and not S.did("t_path", "two") and F.on == 1, F.on
end)
act(function() S.track("t_path") S.track(nil) end) wait(0.3)
chk("follow nothing: panel empty, nothing followed", function() return S.tracked() == nil and S.panel() end)
chk("a new quest is followed when nothing is", function() return S.begin("t_more") and S.tracked() == "t_more", S.tracked() end)
chk("another one does not take over", function()
    S.define({ id = "t_last", title = "Last", steps = { { id = "a", text = "A" } } })
    return S.begin("t_last") and S.tracked() == "t_more", S.tracked()
end)
local saved
act(function() F.met_odo = true end) wait(0.3)
chk("save, reset, load: the same", function()
    saved = S.save()
    S.reset()
    if S.state("t_net") ~= "unknown" then return false, "reset" end
    S.load(saved)
    return S.save() == saved and S.state("t_net") == "done" and S.isDone("t_path", "two") and S.tracked() == "t_more" and S.PEOPLE.met("odo"), saved
end)
chk("a save without quests loads", function()
    S.load(nil)
    local ok = S.state("t_net") == "unknown" and S.tracked() == "m_ascend"
    S.load(saved)
    return ok, S.tracked()
end)
wait(0.3)
chk("journal: people first, then the way, then what is behind", function()
    local rows = S.journal()
    local order = {}
    for _, r in ipairs(rows) do if order[#order] ~= r.group then order[#order + 1] = r.group end end
    local t = table.concat(order, ",")
    return t == "Tess,Odo,The way,Behind us", t
end)
chk("a person with nothing open: where they are", function() local rows, d = S.journal() return row(rows, "p_odo") and d.p_odo.text == "Counts the lamps." end)
chk("done rows are dim and ticked", function() local r = row(S.journal(), "q_t_net") return r.dim and r.value == "tick" and r.group == "Behind us" end)
chk("the old missions are listed", function() local r = row(S.journal(), "w_ascend") return r and r.group == "The way" and r.label == "Ascend", r and r.label end)
chk("BOOK.view gives the page", function()
    local v = BOOK.view("journal")
    return v.page == "journal" and v.title == "JOURNAL" and row(v.rows, "q_t_more") and v.details.q_t_more.action == "Stop following", v.page
end)
chk("BOOK.act follows and stops", function()
    BOOK.act("use", "q_t_last")
    local a = S.tracked()
    BOOK.act("use", "q_t_last")
    local b = S.tracked()
    BOOK.act("use", "w_ascend")
    return a == "t_last" and b == nil and S.tracked() == "m_ascend", tostring(a) .. " " .. tostring(b) .. " " .. tostring(S.tracked())
end)
act(function() PACK.mem().map = true end)
key("j") chk("J opens the journal", function() return forge.hud.book_state() == "journal", forge.hud.book_state() end)
key("enter") key("j") chk("J closes it", function() return forge.hud.book_state() == "closed", forge.hud.book_state() end)
chk("the followed places are on the map and compass", function()
    S.track("t_more")
    S.define({ id = "t_more", title = "More", why = "More.", steps = { { id = "a", text = "Here", place = { 3, -3 } } } })
    BOOK.act("sheet", "vault")
    local found = false
    for _, m in ipairs(BOOK.view("map").map.marks) do found = found or (m.kind == "goal" and m.label == "Here") end
    S.open_lands.vault = true
    local goals = 0
    for _, m in ipairs(S.compassMarks(me())) do goals = goals + (m.kind == "goal" and 1 or 0) end
    found = found and goals == 1
    return found and forge.hud.set_compass ~= nil and forge.hud.compass_marks ~= nil, found
end)
wait(1.0)
act(function() S.open_lands.vault = nil S.reset() log("DONE") end)

local qi = 1
DBG = DBG or {}
DBG.tick = function(dt)
    local guard = 0
    while qi <= #Q and guard < 100 do
        guard = guard + 1
        local st = Q[qi]
        if st.k == "w" then
            st.left = (st.left or st.t) - dt
            if st.left > 0 then return end
            qi = qi + 1
            return
        end
        local ok, err = pcall(st.fn)
        if not ok then log("FAIL TEST ERROR " .. tostring(err)) end
        qi = qi + 1
    end
end
log("quests sequencer queued: " .. #Q .. " steps")
