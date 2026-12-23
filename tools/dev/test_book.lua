-- tools/dev/test_book.lua - the book's bridge (opening, pages, actions, errors) with a fake BOOK.
-- cp tools/dev/test_book.lua build/_run/<dir>/build/_cmd.lua ; about 15 s; 22 lines "T> PASS", then "T> DONE".
-- (The broken view logs one "script BOOK.view" error on purpose.)
local Q = {}
local function log(s) forge.log("T> " .. s) end
local function act(fn) Q[#Q + 1] = { k = "a", fn = fn } end
local function wait(t) Q[#Q + 1] = { k = "w", t = t } end
local function chk(name, fn) act(function() local ok, r = pcall(fn) log((ok and r) and ("PASS " .. name) or ("FAIL " .. name .. "  " .. tostring(r))) end) end
local function key(k) act(function() forge.hud.book_key(k) end) wait(0.2) end
local function state() return forge.hud.book_state() end
local function is(s) return function() return state() == s, state() end end

local F = { may = true, broken = false, close = false, pages = { "map", "body", "things", "store" }, asked = {}, acts = {} }
local REAL = BOOK -- (the game goes on calling the rest of it)
BOOK = setmetatable({
    may = function() return F.may end,
    view = function(page)
        if F.broken then error("broken on purpose") end
        F.asked[#F.asked + 1] = page
        local v = { title = page, pages = F.pages, wallet = { { "SCRAP", 1, 20 } }, empty = "Nothing yet.",
            rows = { { id = "a", label = "First", group = page == "store" and "CARRIED" or "ARM" },
                { id = "b", label = "Second", group = page == "store" and "IN THE STORE" or "ARM" },
                { id = "c", label = "Third", group = page == "store" and "IN THE STORE" or "LEGS" } },
            details = { a = { title = "A", text = "a", action = "Use" }, b = { title = "B", text = "b", action = "Use" },
                c = { title = "C", text = "c", action = "Use", blocked = "not yet" } } }
        if page == "map" then v.map = { sheets = { { id = "one", name = "ONE" }, { id = "two", name = "TWO" } }, sheet = "one", fog = "", marks = {} } end
        return v
    end,
    act = function(a, id)
        F.acts[#F.acts + 1] = a .. " " .. id
        if F.close then return "close" end
    end,
}, { __index = REAL })
local function last() return F.acts[#F.acts] end

wait(1.5)
chk("closed at the start", is("closed"))
key("m") chk("M opens the map", is("map"))
key("right") chk("RIGHT asks for the other sheet", function() return last() == "sheet two", last() end)
key("m") chk("M closes on the map", is("closed"))
key("i") chk("I opens the things", function() return state() == "things" and F.asked[#F.asked] == "things", state() end)
key("e") chk("E turns to the next page", is("store"))
key("q") chk("Q turns back", is("things"))
key("tab") chk("TAB turns on", is("store"))
key("enter") chk("ENTER moves one: use, the row's id", function() return last() == "use a", last() end)
key("right") key("shift_enter") chk("SHIFT+ENTER moves all, from the other column", function() return last() == "use_all b", last() end)
key("q") key("down") key("enter") chk("DOWN then ENTER acts on the second row", function() return last() == "use b", last() end)
local before
act(function() before = #F.acts end)
key("down") key("enter") chk("a blocked action does nothing", function() return #F.acts == before, last() end)
local at
act(function() at = forge.player.position() forge.player.drive(vec3(1, 0, 0), false, false) end) wait(0.5)
chk("the world stands still under it", function() local p = forge.player.position() return (p.x - at.x) ^ 2 + (p.z - at.z) ^ 2 < 1e-6, p.x - at.x end)
act(function() forge.player.drive(vec3(0, 0, 0), false, false) F.close = true end)
key("up") key("enter") chk("an action that returns close closes it", is("closed"))
act(function() F.close = false end)
key("i") key("esc") chk("ESC closes it", is("closed"))
act(function() F.broken = true end) key("m") chk("a view that errors leaves it shut", is("closed"))
act(function() F.broken = false end) key("i") act(function() F.broken = true end) key("e") chk("an error while it is open closes it", is("closed"))
act(function() F.broken = false F.may = false end) key("m") act(function() forge.hud.open_book("store") end) wait(0.2)
chk("may() == false keeps it shut", is("closed"))
local keep
act(function() F.may = true keep = BOOK BOOK = nil end) key("m") chk("no BOOK, no book", is("closed"))
act(function() BOOK = keep forge.hud.open_book("store") end) wait(0.2)
chk("forge.hud.open_book opens the page asked for", is("store"))
key("esc") act(function() F.pages = { "map", "body", "things" } forge.hud.open_book("store") end) wait(0.2)
chk("a page that is not there gives the first", is("map"))
key("esc") act(function() forge.hud.set_bars(1.0) end) wait(0.2) key("m")
chk("it does not open in a scene", is("closed"))
act(function() forge.hud.set_bars(0.0) log("DONE") end)

local qi = 1
DBG.tick = function(dt)
    while qi <= #Q do
        local s = Q[qi]
        if s.k == "a" then
            qi = qi + 1
            local ok, err = pcall(s.fn)
            if not ok then log("TEST ERROR " .. tostring(err)) end
        else
            s.left = (s.left or s.t) - dt
            if s.left > 0 then return end
            qi = qi + 1
            return
        end
    end
end
