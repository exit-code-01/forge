-- tools/dev/test_pack.lua - finds, making, losing, the ledger, the lock, the legs (pack, book, capsule .lua).
-- cp tools/dev/test_pack.lua build/_run/<dir>/build/_cmd.lua ; about 70 s; 38 lines "T> PASS", then "T> DONE".
local Q, P, B, C, SPL = {}, PACK, BOOK, CAPSULE, SPILLWAY
local function log(s) forge.log("T> " .. s) end
local function act(fn) Q[#Q + 1] = { k = "a", fn = fn } end
local function wait(t) Q[#Q + 1] = { k = "w", t = t } end
local function chk(name, fn) act(function() local ok, r, more = pcall(fn) log((ok and r) and ("PASS " .. name) or ("FAIL " .. name .. "  " .. tostring(r) .. " " .. tostring(more))) end) end
local function untilC(name, fn, limit) Q[#Q + 1] = { k = "u", name = name, fn = fn, t = limit } end
local function me() return forge.player.position() end
local function M() return P.mem() end
local function tp(x, y, z, yaw) act(function() forge.player.teleport(vec3(x, y, z)) if yaw then forge.player.set_yaw(yaw, 0) end end) end
local function sum(t) return t.scrap + t.wire + t.glass end
local function fair() local o, any = P.owed() return not any, o.scrap .. " " .. o.wire .. " " .. o.glass end

wait(1.0)
act(function() DBG.resume(SPL.CP.plaza) end) wait(0.6)
-- ---- the world holds enough, whatever is lost
chk("the dam alone holds what every plan costs", fair)
chk("without a find the book stays shut", function() return not B.may() end)
tp(816.6, 1.95, 14.6) wait(0.5)
chk("one walks over a find and has it", function() return M().have.scrap == 2 and M().taken.d_camp and P.lies(P.byId.d_camp) == nil, M().have.scrap end)
tp(789.6, 1.95, 17.2) wait(0.5)
chk("by the boat lies the plan for the collar", function() return M().plans.collar == true and M().have.scrap == 4, M().have.scrap end)
chk("every plan but the crest's own can be found (Wren has the plate's)", function() for id, p in pairs(P.PLANS) do local ok = p.great or p.land ~= nil or id == "plate" for _, s in ipairs(P.spots) do ok = ok or s.plan == id end if not ok then return false, id end end return true end)
chk("then there is a book", function() return B.may() end)
chk("carrying is no loss", fair)
act(function() P.give("scrap", 99) end)
chk("one cannot carry more than so much", function() return M().have.scrap == P.MOST.scrap end)
act(function() for _, s in ipairs(P.spots) do M().taken[s.id] = true end M().have = { scrap = 4, wire = 0, glass = 0 } P.died("lava", vec3(800, 1, 0)) end)
chk("fire takes everything", function() return sum(M().have) == 0 and M().left == nil end)
chk("then the world owes", function() local o = P.owed() return o.scrap == 13 and o.wire == 6 and o.glass == 1, o.scrap .. " " .. o.wire .. " " .. o.glass end)
act(function() for _ = 1, 60 do P.repay() end end)
chk("and pays it back, never more than needed", function() local n, r = P.need(), P.reach() return r.scrap == n.scrap and r.wire == n.wire and r.glass == n.glass, r.scrap .. " " .. r.wire .. " " .. r.glass end)
chk("nowhere near the player", function() for id in pairs(M().back) do if (P.byId[id].at - me()):length() < 22 then return false, id end end return true end)
act(function() for _ = 1, 2000 do -- three hundred lives, played by dice
    local k = P.KINDS[math.random(3)]
    if math.random() < 0.6 then for id, r in pairs(M().back) do P.give(r.kind, r.n) M().back[id] = nil break end
    elseif math.random() < 0.3 then P.died(math.random() < 0.5 and "lava" or "void", vec3(800, 1, 0))
    elseif math.random() < 0.1 then M().store[k] = M().store[k] + M().have[k] M().have[k] = 0 end
    P.repay()
end for _ = 1, 60 do P.repay() end end)
chk("after two thousand turns of luck it still holds enough", fair)

-- ---- what one leaves behind
tp(800.0, 1.95, 8.0) wait(0.4)
act(function() P.reset() M().have = { scrap = 5, wire = 2, glass = 1 } M().plans.collar = true P.died("short", vec3(790, 1.0, 5.0)) end) wait(0.2)
chk("arcs leave things with the body", function() return sum(M().have) == 0 and M().left and M().left.things.scrap == 5 end)
chk("what waits there still counts", fair)
act(function() local s = P.save() P.load(s) end)
chk("a save knows where they lie", function() return M().left and math.abs(M().left.at.x - 790) < 0.1 and M().left.things.wire == 2 and M().plans.collar, P.save() end)
tp(790.0, 1.95, 6.2, 0) wait(0.6)
act(function() P.takeBack() end)
chk("one can have them back", function() return M().have.scrap == 5 and M().have.glass == 1 and not M().left end)
act(function() P.died("short", vec3(790, 1.0, 5.0)) M().have.wire = 3 P.died("short", vec3(780, 1.0, 5.0)) end)
chk("only the last body waits", function() return M().left.things.wire == 3 and M().left.things.scrap == 0 end)
act(function() M().have = { scrap = 3, wire = 1, glass = 0 } P.make("collar") end)
chk("gear is made of materials", function() return M().gear.collar and sum(M().have) == 0 end)
act(function() DBG.resume(SPL.CP.w) end) wait(1.2)
tp(774.0, 3.0, -16.0)
untilC("the collar takes one drowning", function() return not M().gear.collar and not CINEMA.active and me().y > 1.5 end, 4)

-- ---- the crest: plan, lock, print, burst
act(function() P.reset() C.reset() DBG.resume(SPL.CP.crest) SPILLWAY_MEM.crownOpen = true end) wait(0.8)
chk("the crest says it has given way", function() return SPILLWAY_MEM.hint == C.hint() and C.hint() ~= nil, SPILLWAY_MEM.hint end)
tp(816.6, 9.95, -31.2, 0) wait(0.6)
act(function() C.openCase() end) wait(2.2)
chk("the case holds the plan and the coil", function() return M().plans.strider and M().hearts.coil end)
chk("no capsule prints before the lock is broken", function() for _, i in ipairs(Interact.list) do if i.id == "capsule_dam_crest" then return not i.enabled() end end end)
act(function() DBG.drone.station = vec3(C.LOCK.x, 9.8, C.LOCK.z + 0.6) end) wait(1.5)
chk("SPARK alone cannot do it", function() return CAPSULE_MEM.k == 0 end)
act(function() forge.scene.setPosition("Spl Hoist Cell", C.SEAT + vec3(0, 0.05, 0)) forge.player.teleport(vec3(770.0, 9.95, -29.8)) forge.scene.setPosition(DBG.drone.name, vec3(769, 12, -30)) end)
untilC("with the cell it goes, until he is thrown out", function() return CAPSULE_MEM.thrown and DBG.drone.station == nil end, 8)
tp(771.5, 9.95, -29.5, -46) wait(3.8)
chk("then he sits at the lock and wants to go in once more", function() local l = DBG.drone.lure return l ~= nil and l.word == "once more" and C.hint():find("does not look finished") ~= nil, C.hint() end)
act(function() forge.player.set_yaw(-46, -10) end) wait(0.2)
chk("a look and F are enough", function() local plan = dronePlan(me()) droneGo(plan, me(), forge.scene.getPosition(DBG.drone.name)) return plan.ok and DBG.drone.station ~= nil and plan.word == "once more", plan.word end)
untilC("sent in again he breaks it", function() return C.free("dam_crest") and C.free("dam_w") end, 9)
act(function() M().have = { scrap = 5, wire = 6, glass = 1 } end)
chk("it is said what the legs still want", function() return C.hint() == "The legs still want 1 SCRAP   -   G: SPARK looks for it", C.hint() end)
act(function() SPARK.want(0.01, me(), forge.scene.getPosition(DBG.drone.name)) SPARK.ask() end)
chk("and asked, SPARK goes toward some", function() return SPARK.now() == "leads to something" or SPARK.now() == "has found something", SPARK.now() end)
act(function() M().have = { scrap = 6, wire = 4, glass = 1 } B.opened("dam_crest") end)
chk("the book offers to print the legs", function() local v = B.view("body") return v.details.strider and v.details.strider.action ~= nil, v.details.strider and v.details.strider.blocked end)
act(function() R = B.act("use", "strider") end)
untilC("one steps in", function() return CINEMA.active end, 1)
untilC("and out again", function() return not CINEMA.active end, 9)
chk("on new legs, paid for", function() return P.wears("strider") and sum(M().have) == 0 and M().made.strider end)
chk("dying does not take them", function() P.died("lava", me()) return P.wears("strider") and M().plans.strider and M().hearts.coil end)
-- the gap: a running jump alone falls short, with the burst it does not
local function leap(burst)
    tp(815.0, 9.95, -31.0, 90) wait(0.4)
    act(function() RUN, FAR, LEAPT = true, 0, false BURST = burst end)
    wait(3.2)
    act(function() RUN = false forge.player.drive(vec3(0, 0, 0), false, false) end)
end
act(function() M().legs = nil end)
leap(false)
untilC("without the legs the gap is too wide", function() return FAR < C.GAP.b and not CINEMA.active end, 9)
act(function() M().legs = "strider" DBG.resume(SPL.CP.crest) M().legs = "strider" end) wait(0.6)
leap(true)
chk("with them one gets across", function() return me().x > C.GAP.b and me().y > 9.3, string.format("%.1f %.1f", me().x, me().y) end)
chk("an old save beyond the crest has its legs", function() P.reset() MISSION_MEM.crossing.st = 2 C.resume() return P.wears("strider") and C.free("dam_crest") end)

-- ---- over the rails: nothing one cannot see holds one back, and what is below counts
act(function() DBG.resume(SPL.CP.crest) end) wait(0.6)
chk("no wall one cannot see over the valley rail", function() for _, x in ipairs({ 770, 790, 805, 835 }) do local _, d = forge.physics.raycast(vec3(x, 10.7, -31.4), vec3(0, 0, 1), 6.0) if d then return false, x .. " " .. d end end return true end)
chk("sheet piles stand along the shaft", function() local _, d = forge.physics.raycast(vec3(826, 10.6, -32), vec3(0, 0, 1), 6.0) return d ~= nil and d < 3.5, d end)
tp(822.0, 9.9, -24.0) wait(1.4)
chk("one gets down onto the hall's roof alive", function() return not CINEMA.active and me().y > 7.9 and me().y < 9.0, me().y end)
act(function() M().legs = nil HULL.whole() REBORN.last = nil end)
tp(800.0, 10.2, -21.5) wait(1.6)
chk("from the crest to the ground one is badly hurt, but stands", function() return HULL.share() < 0.6 and HULL.share() > 0.05 and not CINEMA.active and REBORN.last == nil, HULL.share() end)
act(function() COMBAT_MEM.hull = 40 end)
tp(800.0, 10.2, -21.5)
untilC("a second time one does not", function() return REBORN.last and REBORN.last.how == "hit" and CINEMA.active end, 4)
untilC("and stands before a tube again, whole", function() return not CINEMA.active and HULL.share() == 1.0 end, 12)
tp(826.0, 8.6, -32.0)
untilC("the shaft takes whoever falls in", function() return REBORN.last and REBORN.last.how == "water" end, 4)
untilC("and lets one go again", function() return not CINEMA.active end, 12)
tp(790.0, 10.6, -37.8)
untilC("so does the lake, right behind the parapet", function() return CINEMA.active and REBORN.last.how == "water" end, 4)
untilC("and it too", function() return not CINEMA.active end, 12)

-- ---- the map
act(function() B.reset() B.see(B.SHEETS[3], 800, 0, 20) M().map = true end)
chk("he draws what he has seen", function() local v = B.view("map") local n = select(2, v.map.fog:gsub("1", "")) return n > 20 and n < 60 and #v.map.fog == B.SHEETS[3].cols * B.SHEETS[3].rows, n end)
chk("the fog survives a save", function() local a = B.view("map").map.fog B.load(B.save()) return B.view("map").map.fog == a end)
chk("a place can be marked, and unmarked", function() B.act("pin", "800.0,5.0") local n = #BOOK_PINS.dam B.act("pin", "801.0,5.0") return n == 1 and #BOOK_PINS.dam == 0 end)
chk("a save of before all this loads", function() P.load(nil) B.load(nil) return sum(M().have) == 0 and next(M().plans) == nil end)
chk("what lies beyond the gap does not count before one can cross it", function()
    P.reset()
    local past = 0
    for _, s in ipairs(P.spots) do if s.past == "strider" then past = past + s.n end end
    local a = P.reach() M().made.strider = true local b = P.reach() M().made.strider = nil
    return past == 0 or b.scrap + b.wire + b.glass - a.scrap - a.wire - a.glass == past, past end)
act(function() log("DONE") end)

local qi = 1
DBG.tick = function(dt)
    if RUN then
        local p = me()
        FAR = math.max(FAR, p.y > 8.4 and p.x or 0)
        local jump = p.x > C.GAP.a - 0.9
        if jump then LEAPT = true end
        if LEAPT and BURST and p.x > C.GAP.a + 2.6 then C.dash(vec3(1, 0, 0)) BURST = false end
        if p.x < 836 and p.y > 7 and not CINEMA.active then forge.player.drive(vec3(1, 0, 0), jump, true) end
    end
    while qi <= #Q do
        local s = Q[qi]
        if s.k == "a" then
            qi = qi + 1
            local ok, err = pcall(s.fn)
            if not ok then log("TEST ERROR " .. tostring(err)) end
        else
            s.left = (s.left or s.t) - dt
            if s.k == "u" and s.fn() then log("PASS " .. s.name) qi = qi + 1
            elseif s.left <= 0 then
                if s.k == "u" then log("FAIL " .. s.name .. " (timeout)") end
                qi = qi + 1
            else return end
        end
    end
end
