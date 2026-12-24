-- tools/dev/test_wood.lua - the Hollow Wood (ADR-047): land, lamps, SPARK's thread, people, dying, saving.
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
local W, D = WOOD, WOOD_DATA
local function key(k, v) COMBAT.fake[k] = v end
local function M() return W.mem() end
local function go(p, dx, dz) forge.player.teleport(W.stand(vec3(p.x + (dx or 0), 0, p.z + (dz or 0)))) end
local function near(p) local q = forge.player.position() return math.sqrt((q.x - p.x) ^ 2 + (q.z - p.z) ^ 2) end
local function noFoes() local n = 0 for _, c in ipairs(W.CAMPS) do M().felled[c.id] = 1e9 end FOES.clear() end
local mem = {}

act(function() for _, k in ipairs({ "lmb", "rmb", "mmb", "c", "r", "t", "w", "a", "s", "d" }) do key(k, false) end WOOD.open() end)
wait(1.2)
chk("the wood is a land with its own ground", function() return LAND.id() == "wood" and forge.world.loaded() end)
act(function() go(D.places.station, 1, -15.5) end) wait(0.8) -- (out of the hall: its floor lies higher)
chk("one stands on it", function() local p = forge.player.position() return math.abs(p.y - 0.9 - W.y(p.x, p.z)) < 0.12 and forge.player.grounded(), string.format("%.2f", p.y - 0.9 - W.y(p.x, p.z)) end)
chk("the height map, the collider and rays agree", function()
    local worst = 0
    for i = 1, 40 do
        local x, z = 2090 + (i * 97) % 440, -230 + (i * 61) % 430
        local _, d = forge.physics.raycast(vec3(x, 120, z), vec3(0, -1, 0), 200, true)
        local h = d and 120 - d or -99
        if h - W.y(x, z) < 0.5 then worst = math.max(worst, math.abs(h - W.y(x, z))) end -- (else a trunk or a roof)
    end
    return worst < 0.05, string.format("%.3f", worst)
end)
chk("thousands of plants stand on it", function() local t = forge.world.trunks() return #t > 4000, #t end)
chk("no tree stands on a path or in the stream", function()
    local n = 0
    local t = forge.world.trunks()
    for _, name in ipairs({ "s_fork", "loop", "s_mill", "hollow_gate" }) do
        for _, q in ipairs(D.paths[name]) do for i = 1, #t, 1 do local dx, dz = t[i].x - q[1], t[i].y - q[2] if dx * dx + dz * dz < 1.6 then n = n + 1 end end end
    end
    return n == 0, n
end)
chk("there is a way from the station to every lamp and to the gate", function()
    local s, bad = W.stand(D.places.station, 0), ""
    local from = forge.nav.nearest(vec3(s.x, s.y, s.z - 14), 0.4, 6)
    for _, l in ipairs(W.LAMPS) do local to = forge.nav.nearest(vec3(l.at.x + 3, l.at.y, l.at.z + 3), 0.4, 6) if not (to and forge.nav.path(from, to, 0.4)) then bad = bad .. " " .. l.id end end
    local g = forge.nav.nearest(vec3(D.places.gate.x, D.places.gate.y, D.places.gate.z + 6), 0.4, 6)
    if not (g and forge.nav.path(from, g, 0.4)) then bad = bad .. " gate" end
    return bad == "", bad
end)
chk("closed, the gate stops everybody", function()
    local a, b = forge.nav.nearest(vec3(D.places.gate.x, D.places.gate.y, D.places.gate.z + 6), 0.4, 6), forge.nav.nearest(D.places.yard, 0.4, 6)
    local p = forge.nav.path(a, b, 0.4)
    return not p or #p == 0, p and #p
end)

act(function() SPILLWAY.mem().crownOpen = true VOICE.reset() end) wait(0.6)
chk("what KEEPER says at the dam it does not say here", function() return not VOICE.said("d.out") and not VOICE.said("d.in") end)
act(function() SPILLWAY.mem().crownOpen = false end)

-- the lying light
act(function() noFoes() go(D.places.station, 0, -14) end) wait(1.0)
untilC("an amber light walks ahead", function() return W.guideAt ~= nil and near(W.guideAt) < 26 end, 4)
act(function() M().boot = 1 W.atBoot = false go(D.places.boot, 1, 1) end) wait(0.6)
chk("the same boot twice", function() return M().boot == 2, M().boot end)
act(function() mem.n = W.askWay() end)
chk("asked, SPARK knows the way", function() return mem.n > 20 and QUESTS.told(), mem.n end)
wait(2.5)
chk("he flies ahead and waits", function() local d = near(forge.scene.getPosition(DBG.drone.name)) return d > 6 and d < 14 and W.leading() ~= nil, d end)
act(function() local l = W.leading() local p = forge.scene.getPosition(DBG.drone.name) go(p, 0.5, 0.5) end) wait(1.8)
chk("and on, when one has come after him", function() local l = W.leading() return l and l.hop == 2, l and l.hop end)
untilC("but not for ever", function() return W.leading() == nil end, 11)
act(function() QUESTS.asked = 0 end) wait(0.2)
chk("the compass does not say it by itself", function() for _, k in ipairs(QUESTS.compassMarks(forge.player.position())) do if k.kind == "goal" then return false end end return true end)

-- the end of the line: doors, the chair, the hours
act(function() W.reset() W.arrive() end) wait(0.6)
chk("one comes in the night", function() return W.hour() == "night" and forge.player.grounded(), W.hour() end)
act(function() go(D.places.station, 3, 1.2) forge.player.set_yaw(0, 0) end) wait(0.6)
chk("the hall is shut", function() local _, d = forge.physics.raycast(forge.player.position(), vec3(0, 0, -1), 3.0, true) return d ~= nil and d < 2.2 and Interact.cur and Interact.cur.id == "w_door_south", tostring(d) .. " " .. tostring(Interact.cur and Interact.cur.id) end)
act(function() Interact.press() end) wait(1.4)
chk("and opens", function() local _, d = forge.physics.raycast(forge.player.position(), vec3(0, 0, -1), 3.0, true) return W.DOORS.south.k == 1 and not d, d end)
act(function() go(D.places.station, -2.6, -6.0) forge.player.set_yaw(-30, -10) end) wait(0.6)
chk("the chair offers the morning", function() return Interact.cur ~= nil and Interact.cur.id == "w_chair", Interact.cur and Interact.cur.id end)
act(function() Interact.press() end) wait(1.2)
chk("one sits", function() return W.resting() end)
untilC("and it is morning", function() return not W.resting() and W.hour() == "morning" end, 11)
chk("a save knows the hour", function() local s = W.save() W.load(s) return M().hour == "morning" and s:find("hour:morning", 1, true) ~= nil end)
act(function() W.reset() W.load("talk.bram:1;gate:false") end)
chk("a save from before the night is a morning", function() return W.hour() == "morning" end)
act(function() W.reset() noFoes() W.comeIn(vec3(0.2, 0.95, 0.2)) end) wait(3.0)
chk("the cabin carries one in", function() local c = W.coming return c and c.s < 45 and c.s > 20 and near(c.at(0, 0, 0)) < 1.2, c and c.s end)
chk("without a step of one's own", function() return forge.player.velocity():length() > 3 end)
untilC("until it stands at the platform", function() return W.coming and W.coming.stopped and W.coming.door == 1 end, 16)
act(function() go(D.places.station, 3, 14) end)

-- people
act(function() go(W.BRAM, 0, -2.2) forge.player.set_yaw(180, 0) end) wait(0.6)
chk("Bram can be spoken to", function() return Interact.cur ~= nil and Interact.cur.id == "w_bram", Interact.cur and Interact.cur.id end)
act(function() for i = 1, 5 do Interact.press() end end) wait(0.2)
chk("he has told of the cabins", function() return M().talk.bram == 1 and QUESTS.state("wood_line") == "open", QUESTS.state("wood_line") end)
act(function() go(W.WREN, -1.2, -2.2) forge.player.set_yaw(150, 0) end) wait(0.6)
act(function() for i = 1, 5 do Interact.press() end end) wait(0.2)
chk("Wren has told of the bench", function() return M().talk.wren == 1 and QUESTS.state("wood_parts") == "open", QUESTS.state("wood_parts") end)
act(function() M().parts = { shear = "carried", spring = "carried", motor = "carried" } for i = 1, 5 do Interact.press() end end) wait(0.3)
chk("three parts make a bench", function() return M().home.wren == true and QUESTS.state("wood_parts") == "done" and PACK.mem().plans.plate == true, QUESTS.state("wood_parts") end)
act(function() PACK.mem().have.scrap, PACK.mem().have.wire = 5, 0 BOOK.opened("bench") BOOK.act("use", "t_wire") end)
chk("he trades", function() return PACK.mem().have.scrap == 3 and PACK.mem().have.wire == 1, PACK.mem().have.scrap .. "/" .. PACK.mem().have.wire end)

-- the line: stones, the trunk
act(function() go(D.places.cabin_lake, 0, -4) for i = 1, 3 do forge.scene.setPosition("Wood Stone " .. i, W.stand(vec3(D.places.cabin_lake.x + 3.2 + i * 0.1, 0, D.places.cabin_lake.z - 1.6), 0.6 + i * 0.5)) end end)
untilC("ballast frees the lake cabin", function() return M().stones == 3 end, 4)
act(function() go(D.places.cabin_wood, 1.2, 6.2) forge.player.set_yaw(0, 0) end) wait(0.5)
act(function() key("lmb", true) end) wait(1.1) act(function() key("lmb", false) end) wait(0.5)
chk("the pulse shifts the trunk", function() return M().trunk == true end)
act(function() go(W.BRAM, 0, -2.2) forge.player.set_yaw(180, 0) end) wait(0.6)
act(function() for i = 1, 4 do Interact.press() end end) wait(0.3)
chk("Bram gives his legs", function() return PACK.mem().plans.drum == true and QUESTS.state("wood_line") == "done", QUESTS.state("wood_line") end)

-- TILL
act(function() M().till, M().soil = 1, 1 go(W.TILL, 0, -3) forge.player.set_yaw(180, 0) end) wait(0.6)
if forge.scene.exists("Wood Till") then
    act(function() for i = 1, 3 do Interact.press() end end) wait(0.3)
    chk("TILL digs, and loppers come", function() return M().till == 2 and FOES.count() >= 2, FOES.count() end)
    act(function() FOES.clear() W.dig = 19.5 end)
    untilC("the seedling stands", function() return M().till == 3 end, 3)
end

-- lamps, mist, gate
act(function() noFoes() go(W.LAMPS[1].at, W.LAMPS[1].fuse.x - 1.4, W.LAMPS[1].fuse.z) forge.player.set_yaw(90, -10) end) wait(0.7)
chk("the fuse can be pulled", function() return Interact.cur ~= nil and Interact.cur.id == "fuse_mill", Interact.cur and Interact.cur.id end)
act(function() Interact.press() end) wait(0.3)
chk("one lamp dark", function() return W.dark() == 1 and QUESTS.PEOPLE ~= nil end)
act(function() W.pull("hollow") W.pull("nursery") end)
wait(4.0)
chk("three dark open the gate", function() return M().gate == true and W.gateK >= 0.99, W.gateK end)
chk("and there is a way through it now", function()
    local a, b = forge.nav.nearest(vec3(D.places.gate.x, D.places.gate.y, D.places.gate.z + 6), 0.4, 6), forge.nav.nearest(D.places.yard, 0.4, 6)
    local p = forge.nav.path(a, b, 0.4)
    return p ~= nil and #p > 0, p and #p
end)

-- three tapes name a place
act(function() W.tape(1) W.tape(2) end) wait(0.3)
chk("two tapes tell nothing of the boat", function() return QUESTS.state("wood_tapes") == "open" and W.tapes() == 2 end)
act(function() W.tape(3) go(W.boat, 0, -2.0) forge.player.set_yaw(180, -10) end) wait(0.7)
chk("the third one does", function() return Interact.cur ~= nil and Interact.cur.id == "w_boat", Interact.cur and Interact.cur.id end)
act(function() Interact.press() end) wait(0.4)
chk("something was put by there", function() return M().got.boat == true and QUESTS.state("wood_tapes") == "done", QUESTS.state("wood_tapes") end)

-- the drum legs
act(function() local m = PACK.mem() m.plans.drum, m.hearts.winch, m.made.drum, m.legs = true, true, true, "drum" noFoes() local r = HOOK.rings[1] go(r.at, 0, 9) forge.player.set_yaw(0, 24) end) wait(0.8)
chk("a ring in sight can be hooked", function() local t = HOOK.target() return t == HOOK.rings[1], t and t.name end)
act(function() mem.y = forge.player.position().y mem.ok = HOOK.throw() end)
untilC("the hook pulls one up", function() return mem.ok and forge.player.position().y > mem.y + 3 end, 3)
untilC("and lets go", function() return not HOOK.pulling() end, 3)

-- the machine in the yard
if forge.scene.has_model("boss_harvester") then
    local C = D.places.yard
    act(function() M().gate, M().pins, M().harvester = true, 3, false BOSS.reset() COMBAT.reset() go(C, 6, 14) end) wait(0.5)
    untilC("it wakes when one comes near", function() return BOSS.state() == "idle" end, 6)
    -- one stands before the middle cradle and steps aside at the whistle
    act(function() local c = BOSS.cradles[2].at forge.player.teleport(W.stand(vec3(c.x, 0, c.z - 2.4))) end)
    untilC("a whistle, and the lane is fixed", function() return BOSS.state() == "locked" end, 12)
    act(function() local c = BOSS.cradles[2].at forge.player.teleport(W.stand(vec3(c.x + 3.4, 0, c.z - 1.0))) end)
    untilC("the trunk stays in the cradle", function() forge.player.set_yaw(-90, 0) return Interact.cur ~= nil and Interact.cur.id == "cradle_2" end, 4)
    act(function() Interact.press() end)
    untilC("it flies back, and a pin breaks", function() return M().pins == 2 end, 3)
    chk("stepping aside one was not hurt", function() return COMBAT.mem().hull == 100, COMBAT.mem().hull end)
    untilC("then a chain sweeps the ground", function() return BOSS.state() == "sweep" end, 8)
    untilC("whoever stays on it is hit", function() return COMBAT.mem().hull < 100 end, 4)
    act(function() COMBAT.reset() M().pins = 1 BOSS.reset() M().pins = 1 end) wait(4.0)
    act(function() BOSS.fly(1) end)
    untilC("the last pin ends it", function() return M().harvester == true end, 9)
    chk("and the save keeps it", function() local t = W.save() return t:find("harvester:true") ~= nil end)
    act(function() COMBAT.reset() end)
end

-- dying, saving
act(function() go(D.places.mill, 0, 6) PACK.mem().have.scrap = 4 end) wait(0.6)
act(function() COMBAT.mem().hull = 5 mem.r = COMBAT.take(30, forge.player.position() + vec3(2, 0, 0)) end)
chk("a machine can end it", function() return mem.r == "dead" and REBORN.last and REBORN.last.how == "broken" and REBORN.last.tube == "wood", REBORN.last and REBORN.last.tube end)
untilC("one wakes at the end of the line", function() return not CINEMA.active end, 9)
chk("whole again, and the things wait where it was", function() return COMBAT.mem().hull == 100 and PACK.mem().left ~= nil and near(D.places.station) < 16, PACK.mem().left and "left" or "gone" end)
act(function() mem.text = saveState() resetGame() end) wait(0.2)
chk("a new run knows nothing of it", function() return W.dark() == 0 and QUESTS.state("wood_parts") == "unknown", W.dark() end)
act(function() mem.ok = loadState(mem.text) end) wait(1.0)
chk("a save brings one back into the wood", function() return mem.ok and LAND.id() == "wood" and W.dark() == 3 and M().gate == true and M().home.wren == true, tostring(mem.ok) .. " " .. tostring(LAND.id()) .. " " .. W.dark() end)
chk("the map knows the wood", function() PACK.mem().map = true for _, s in ipairs(BOOK.view("map").map.sheets) do if s.id == "wood" then return true end end return false end)
-- opened from the title's "Test Places" it must not touch a real run
act(function() forge.game.delete_save("auto") saveGame("auto") mem.auto = forge.game.read_save("auto") PLACE_OPEN("wood") end) wait(1.5)
act(function() VAULT.autosave() W.pull("mill") end) wait(0.3)
chk("a test place leaves the autosave alone", function() return LAND.id() == "wood" and mem.auto ~= nil and forge.game.read_save("auto") == mem.auto end)
act(function() resetGame() end) wait(0.3)
chk("a new run saves again", function() VAULT.autosave() return forge.game.read_save("auto") ~= mem.auto end)
-- what stands there is solid: a ray from outside to its middle, at a walker's height, meets it first
local function meets(name, up, floor) -- true when some ray from some side hits `name` before the middle
    if not forge.scene.exists(name) then return false end
    local c = forge.scene.getPosition(name)
    local base = floor or W.y(c.x, c.z)
    for _, h in ipairs(up or { 0.5, 0.75, 1.0 }) do
        for _, d in ipairs({ { 1, 0 }, { -1, 0 }, { 0, 1 }, { 0, -1 } }) do
            for _, side in ipairs({ 0, -0.3, 0.3, -0.6, 0.6 }) do
                local from = vec3(c.x - d[1] * 4 + d[2] * side, base + h, c.z - d[2] * 4 + d[1] * side)
                local id, far = forge.physics.raycast(from, vec3(d[1], 0, d[2]), 4.0)
                if id and id ~= 0 and forge.scene.bodyName(id) == name then return true end
            end
        end
    end
    return false
end
act(function() WOOD.open() end) wait(0.6)
chk("what stands in the hall and round it is solid", function()
    local S, bad = D.places.station, ""
    local floor = W.y(S.x, S.z - 5) + 0.12
    for _, n in ipairs({ "Wood Stove", "Wood Chair", "Wood Chest", "Wood Board", "Wood Relief" }) do if not meets(n, { 0.5, 0.9, 1.3 }, floor) then bad = bad .. " " .. n end end
    for _, n in ipairs({ "Wood Sign End", "Wood Cabin Glass" }) do if not meets(n, { 0.6, 1.0, 1.4, 2.6, 2.9, 3.1, 3.3 }) then bad = bad .. " " .. n end end
    if not meets("Wood Cabin", { 2.0, 2.4 }) then bad = bad .. " Wood Cabin" end
    local panes = 0
    for dz = -3.6, 3.6, 0.4 do local id = forge.physics.raycast(vec3(S.x - 9, floor + 1.5, S.z - 5 + dz), vec3(1, 0, 0), 4.0) if id and id ~= 0 and forge.scene.bodyName(id) == "Wood Hall Glass" then panes = panes + 1 end end
    if panes == 0 then bad = bad .. " Wood Hall Glass" end
    for _, l in ipairs(W.LAMPS) do if not meets("Wood Fuse " .. l.id) then bad = bad .. " fuse " .. l.id end end
    return bad == "", bad
end)
chk("and out in the wood: soil, panes, bench, TILL", function()
    local bad = ""
    for _, n in ipairs({ "Wood Soil", "Wood Till Col", "Wood Boot" }) do if not meets(n, { 0.3, 0.6, 1.0 }) then bad = bad .. " " .. n end end
    for i = 1, 3 do if not meets("Wood House Panes " .. i, { 1.0, 1.8, 2.6 }) then bad = bad .. " panes " .. i end end
    return bad == "", bad
end)
act(function() W.openDoor("north") W.openDoor("south") go(D.places.station, 0, -5) end) wait(1.8)
chk("opened, the hall's doors leave the way free", function()
    local S, bad = D.places.station, ""
    local floor = W.y(S.x, S.z - 5) + 0.12
    for _, q in ipairs({ { 3.0, -5 + 6.0, -1 }, { 0.0, -5 - 6.0, 1 } }) do
        for _, h in ipairs({ 0.4, 1.0, 1.6 }) do
            local id = forge.physics.raycast(vec3(S.x + q[1], floor + h, S.z + q[2]), vec3(0, 0, q[3]), 2.5)
            if id and id ~= 0 then bad = bad .. " " .. q[1] .. "/" .. h .. ":" .. tostring(forge.scene.bodyName(id)) end
        end
    end
    return bad == "", bad
end)
chk("every cabin hangs from its cable", function()
    local bad = ""
    for _, q in ipairs({ { "Wood Cabin L", "lake" }, { "Wood Cabin H", "wood" }, { "Wood Cabin", "station" } }) do
        local c, l = forge.scene.getPosition(q[1]), nil
        for _, x in ipairs(W.LINES) do if x.id == q[2] then l = x end end
        local h = W.cableAt(q[2], (c.x - l.x) * l.dx + (c.z - l.z) * l.dz)
        if math.abs(c.y + 4.3 - h) > 0.3 then bad = bad .. string.format(" %s %.2f", q[1], c.y + 4.3 - h) end
    end
    return bad == "", bad
end)
chk("the cable lines stand, and no tree grows into them", function()
    local bad, n = "", 0
    for _, l in ipairs(W.LINES) do
        for i = l.wheel and 2 or 1, #l.tops do if not meets("Wood Pylon " .. l.id .. " " .. i, { 0.6, 1.0, 1.6 }) then bad = bad .. " " .. l.id .. i end end
        for _, t in ipairs(forge.world.trunks()) do
            local ox, oz = t.x - (l.x - l.rx * l.side * 1.45), t.y - (l.z - l.rz * l.side * 1.45)
            local s, side = ox * l.dx + oz * l.dz, ox * l.rx + oz * l.rz
            if s > l.tops[1][1] and s < l.tops[#l.tops][1] and math.abs(side) < 3.45 then n = n + 1 end
        end
    end
    return bad == "" and n == 0, bad .. " trees " .. n
end)
chk("a log stops one", function()
    local b = forge.world.boxes()
    local n, stopped = 0, 0
    for _, q in ipairs(b) do
        if q.hx > 1.8 and q.hz < 0.7 and n < 12 then -- the logs, across their length
            n = n + 1
            local a = math.rad(q.yaw)
            local dx, dz = math.sin(a), math.cos(a)
            local top = W.y(q.x, q.z)
            for _, h in ipairs({ 0.2, 0.3, 0.45 }) do
                local id, far = forge.physics.raycast(vec3(q.x - dx * 1.5, top + h, q.z - dz * 1.5), vec3(dx, 0, dz), 1.5)
                if id and id ~= 0 then stopped = stopped + 1 break end
            end
        end
    end
    return n > 5 and stopped >= n - 1, stopped .. "/" .. n .. " of " .. #b .. " boxes"
end)
act(function()
    mem.bush = nil
    for i = 0, 40000 do -- the nearest bush to a place in the wood
        local x, z = D.places.mill.x + (i % 200) * 0.5 - 50, D.places.mill.z + math.floor(i / 200) * 0.5 - 50
        if forge.world.brush(vec3(x, W.y(x, z), z), 0.05) == "bush" then mem.bush = vec3(x, 0, z) break end
    end
end)
chk("brush finds a bush, and nothing in the air", function()
    local b = mem.bush
    return b ~= nil and forge.world.brush(vec3(b.x, W.y(b.x, b.z) + 6, b.z), 0.3) == nil
end)
act(function() noFoes() go(mem.bush) end) wait(0.5)
chk("standing in it one is held back", function() return W.brushing == "bush", W.brushing end)
act(function() log("DONE") end)

local i, t = 1, 0.0
DBG.tick = function(dt)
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
