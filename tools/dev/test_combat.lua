-- tools/dev/test_combat.lua - the body, the view and fighting (ADR-046), by script, in the test yard.
-- cp tools/dev/test_combat.lua build/_start.lua && bash tools/dev/rundev.sh 90
local Q = {}
local function log(s) forge.log("T> " .. s) end
local function act(fn) Q[#Q + 1] = { k = "a", fn = fn } end
local function wait(sec) Q[#Q + 1] = { k = "w", t = sec } end
local function untilC(label, fn, timeout) Q[#Q + 1] = { k = "u", fn = fn, timeout = timeout, label = label } end
local function chk(label, fn)
    act(function()
        local ok, extra = fn()
        log((ok and "PASS " or "FAIL ") .. label .. (extra ~= nil and (" [" .. tostring(extra) .. "]") or ""))
    end)
end
local O = YARD.at
local function at(x, z) return vec3(O.x + x, 0, O.z + z) end
local function key(k, v) COMBAT.fake[k] = v end
local function tap(k) act(function() key(k, true) end) wait(0.05) act(function() key(k, false) end) end
local function feet() return COMBAT.feet() end
local walkWay, walkRun = nil, false
local mem = {}

act(function()
    for _, k in ipairs({ "lmb", "rmb", "mmb", "c", "r", "t", "w", "a", "s", "d" }) do key(k, false) end
    YARD.open()
end)
wait(1.0)
chk("the yard is a land of its own", function() return LAND.id() == "yard" and COMBAT.on, LAND.id() end)
chk("third person is on, the body is there", function() return forge.view.get() == "third" and forge.scene.exists("Unit Body") end)
chk("the clips table reached the body", function() return BODY_CLIPS ~= nil and BODY_CLIPS.Run.speed == 4.5 end)

-- walking: the body follows, feet keep to the ground
act(function() mem.p = feet() walkWay = vec3(0, 0, -1) end)
wait(1.0)
chk("walking moves us and turns the body", function()
    local d = feet() - mem.p
    return d.z < -3 and math.abs(forge.body.state().yaw) < 12, string.format("%.1f m, yaw %.0f", d:length(), forge.body.state().yaw)
end)
act(function() mem.lo, mem.hi = 9, -9 mem.watch = function()
    for _, n in ipairs({ "foot.L", "foot.R" }) do local y = forge.body.bone(n).y mem.lo = math.min(mem.lo, y) mem.hi = math.max(mem.hi, y) end end end)
wait(0.8)
chk("feet lift and land, never through the floor", function() mem.watch = nil return mem.lo > 0.02 and mem.lo < 0.16 and mem.hi > 0.15 and mem.hi < 0.75, string.format("%.3f..%.3f", mem.lo, mem.hi) end)
act(function() walkWay = nil end)
wait(0.7)
chk("standing still ends in Idle", function() return forge.body.state().clip == "" and forge.player.velocity():length() < 0.1 end)

-- the slope: feet at different heights
act(function() forge.player.teleport(vec3(O.x + 19.12, 2.1, O.z + 12)) forge.player.set_yaw(0, 0) end)
wait(0.8)
chk("on the steps each foot finds its own ground", function()
    local a, b = forge.body.bone("foot.L"), forge.body.bone("foot.R")
    return math.abs(a.y - b.y) > 0.03 and math.min(a.y, b.y) > feet().y - 0.35, string.format("%.3f %.3f feet %.3f", a.y, b.y, feet().y)
end)

-- blows
if forge.scene.has_model("foe_lopper") then
    act(function() forge.player.teleport(vec3(O.x, 1.0, O.z + 2)) forge.player.set_yaw(0, 0) mem.f = FOES.spawn("lopper", "t1", at(0, -0.4), { roam = 0 }) FOES.get("t1").wait = 99 end)
    wait(0.5)
    chk("a lopper stands on its own feet", function() local f = FOES.get("t1") return f and math.abs(f.at.y) < 0.1, f and f.at.y end)
    act(function() mem.h = FOES.get("t1").hull end)
    tap("lmb")
    untilC("the first strike lands", function() local f = FOES.get("t1") return f and f.hull < mem.h end, 1.0)
    chk("for as much as it should", function() return math.abs(mem.h - FOES.get("t1").hull - 14) < 0.1, mem.h - FOES.get("t1").hull end)
    act(function() key("lmb", true) end) wait(0.05) act(function() key("lmb", false) end)
    wait(0.35) act(function() key("lmb", true) end) wait(0.05) act(function() key("lmb", false) end)
    untilC("three blows end a lopper", function() return not FOES.alive("t1") end, 2.5)
    chk("it comes apart", function() local f = FOES.get("t1") return f and #f.pieces >= 3, f and #f.pieces end)
    act(function() FOES.clear() end)
    wait(0.3)

    -- being bitten, guarding, catching, stepping aside
    act(function() COMBAT.reset() mem.r = COMBAT.take(15, at(0, -3)) end)
    chk("a bite costs hull", function() return mem.r == "hit" and COMBAT.mem().hull == 85, COMBAT.mem().hull end)
    wait(0.8)
    act(function() key("rmb", true) end) wait(0.4)
    act(function() mem.r = COMBAT.take(20, feet() + COMBAT.lookFlat() * 3) end)
    chk("the guard takes three quarters", function() return mem.r == "guard" and math.abs(COMBAT.mem().hull - 80) < 0.1, COMBAT.mem().hull end)
    act(function() key("rmb", false) end) wait(0.6)
    act(function() key("rmb", true) end) wait(0.06)
    act(function() mem.r = COMBAT.take(20, feet() + COMBAT.lookFlat() * 3) end)
    chk("guarding at the right moment catches it", function() return mem.r == "catch" and math.abs(COMBAT.mem().hull - 80) < 0.1, mem.r end)
    act(function() key("rmb", false) end) wait(0.6)
    act(function() mem.p = feet() key("c", true) end) wait(0.10)
    chk("stepping aside one is not hit", function() return COMBAT.take(20, at(0, -3)) == "miss", COMBAT.state() end)
    act(function() key("c", false) end) wait(0.6)
    chk("and it covers ground", function() local d = (feet() - mem.p):length() return d > 1.2 and d < 3.2, string.format("%.2f m", d) end)

    -- a stake: caught, thrown back
    act(function() forge.player.teleport(vec3(O.x, 1.0, O.z + 6)) forge.player.set_yaw(0, 0) key("rmb", true) end)
    wait(0.30) act(function() key("rmb", false) end) wait(0.5)
    act(function() FOES.shoot(nil, vec3(O.x, 1.0, O.z + 1.5), vec3(0, 0.3, 13)) end) wait(0.18)
    act(function() key("rmb", true) end)
    untilC("a flying stake is caught", function() return forge.player.holding() == "Caught Stake" end, 0.8)
    act(function() key("rmb", false) forge.player.drop() end)

    -- they hunt, and only two at a time
    act(function() FOES.clear() COMBAT.reset() forge.player.teleport(vec3(O.x, 1.0, O.z + 4))
        for i, p in ipairs({ { -5, -8 }, { 0, -9 }, { 5, -8 }, { 8, -4 } }) do FOES.spawn("lopper", "h" .. i, at(p[1], p[2]), { roam = 0 }) end mem.most, mem.bites = 0, 0
        for i = 1, 4 do FOES.wake(FOES.get("h" .. i), true) end
        local take = COMBAT.take
        mem.take = take
        COMBAT.take = function(...) mem.bites = mem.bites + 1 COMBAT.mem().hull = 100 return "hit" end
        mem.watch = function() local n = 0 for id in pairs(FOES.turns) do if FOES.alive(id) then n = n + 1 end end mem.most = math.max(mem.most, n) end end)
    untilC("they come and bite", function() return mem.bites >= 2 end, 14)
    chk("never more than two at once", function() return mem.most >= 1 and mem.most <= 2, mem.most end)
    act(function() mem.watch = nil COMBAT.take = mem.take end)
    -- one of them is hit by what is thrown
    act(function() FOES.clear() end) wait(0.2)
    act(function() FOES.spawn("lopper", "t2", at(0, -4), { roam = 0 }) FOES.get("t2").wait = 99 forge.scene.spawn("Yard Shot", vec3(O.x, 0.7, O.z), vec3(0.5, 0.5, 0.5), vec3(0.25, 0.25, 0.25), "crate", true, "crate", {}) mem.h = 40 end)
    wait(0.2) act(function() forge.physics.set_velocity(forge.scene.bodyId("Yard Shot"), vec3(0, 1, -16)) end)
    untilC("a thrown crate hurts it", function() local f = FOES.get("t2") return not f or f.hull < mem.h - 10 end, 1.2)
    act(function() FOES.clear() end)
end

-- the sower and the feller
if forge.scene.has_model("foe_feller") then
    local function front(id, kind, z, yaw) FOES.clear() COMBAT.reset() forge.player.teleport(vec3(O.x, 1.0, O.z + 2)) forge.player.set_yaw(0, 0) FOES.spawn(kind, id, at(0, z), { roam = 0, yaw = yaw or 0 }) FOES.get(id).wait = 99 end
    act(function() front("s1", "sower", -7) FOES.wake(FOES.get("s1"), true) FOES.get("s1").wait = 0.1 end)
    untilC("a sower's stakes find one who stands still", function() return COMBAT.mem().hull < 100 end, 5)
    act(function() front("f1", "feller", 0.1) end) wait(0.6)
    act(function() mem.r = FOES.damage("f1", 14, { dir = vec3(0, 0, -1), kind = "strike" }) end)
    chk("a feller's plate takes most of a blow", function() return mem.r == "plate" and math.abs(FOES.get("f1").hull - (180 - 3.5)) < 0.1, FOES.get("f1").hull end)
    act(function() front("f1", "feller", -0.4) key("lmb", true) end) wait(1.1) act(function() key("lmb", false) end)
    untilC("the pulse opens it", function() local f = FOES.get("f1") return f and (f.open or 0) > 0 and f.hull < 165 end, 1.0)
    act(function() mem.h = FOES.get("f1").hull FOES.damage("f1", 14, { dir = vec3(0, 0, -1), kind = "strike" }) end)
    chk("then blows count", function() return math.abs(mem.h - FOES.get("f1").hull - 14) < 0.1, mem.h - FOES.get("f1").hull end)
    act(function() front("f2", "feller", 0.2, 180) end) wait(0.4) act(function() mem.h = 180 FOES.damage("f2", 14, { dir = vec3(0, 0, -1), kind = "strike" }) end)
    chk("from behind they count twice", function() return math.abs(180 - FOES.get("f2").hull - 28) < 0.1, 180 - FOES.get("f2").hull end)
    act(function() front("f3", "feller", -1.6) FOES.wake(FOES.get("f3"), true) FOES.get("f3").wait = 0.2 end)
    untilC("its sweep reaches one", function() return COMBAT.mem().hull < 100 end, 7)
    chk("and leaves a way to live", function() return COMBAT.mem().hull >= 60, COMBAT.mem().hull end)
    act(function() FOES.clear() COMBAT.reset() end) wait(1.2)
end

-- the pulse, the views
act(function() forge.player.teleport(vec3(O.x, 1.0, O.z + 6)) key("lmb", true) end)
wait(1.0)
chk("held back the glove charges", function() return COMBAT.state() == "charge", COMBAT.state() end)
act(function() key("lmb", false) end) wait(0.06)
chk("let go it is a pulse", function() return COMBAT.state() == "pulse", COMBAT.state() end)
wait(0.8)
act(function() forge.view.set("first") end) wait(0.3)
chk("first person again", function() return forge.view.get() == "first" end)
tap("lmb") wait(0.1)
chk("one strikes in first person as well", function() return COMBAT.state() == "strike", COMBAT.state() end)
wait(0.8)
act(function() forge.view.set("third") end)
act(function() log("DONE") end)

local i, t = 1, 0.0
DBG.tick = function(dt)
    if walkWay then forge.player.drive(walkWay, false, walkRun) end
    if mem.watch then mem.watch() end
    local s = Q[i]
    if not s then return end
    t = t + dt
    if s.k == "a" then s.fn() i, t = i + 1, 0
    elseif s.k == "w" then if t >= s.t then i, t = i + 1, 0 end
    elseif s.k == "u" then
        if s.fn() then log("PASS " .. s.label .. string.format(" [%.1fs]", t)) i, t = i + 1, 0
        elseif t > s.timeout then log("FAIL " .. s.label .. " (timeout)") i, t = i + 1, 0 end
    end
end
