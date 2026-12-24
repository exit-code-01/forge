-- tools/dev/test_deaths.lua - every way to die, and where one wakes (reborn.lua).
-- cp tools/dev/test_deaths.lua build/_run/<dir>/build/_cmd.lua ; about 60 s; 29 lines "T> PASS", then "T> DONE".
-- The player is teleported above the danger; falling, landing, drowning and the scene that follows are the game's own.
local Q, R, SPL = {}, REBORN, SPILLWAY
local function log(s) forge.log("T> " .. s) end
local function act(fn) Q[#Q + 1] = { k = "a", fn = fn } end
local function wait(t) Q[#Q + 1] = { k = "w", t = t } end
local function chk(name, fn) act(function() local ok, r, more = pcall(fn) log((ok and r) and ("PASS " .. name) or ("FAIL " .. name .. "  " .. tostring(r) .. " " .. tostring(more))) end) end
local function untilC(name, fn, limit) Q[#Q + 1] = { k = "u", name = name, fn = fn, t = limit } end
local function P() return forge.player.position() end
local function near(a, b, d) return (a - b):length() < d end

-- one death: put there, die of `how`, wake before `tube`
local function dies(label, x, y, z, how, tube, stand)
    act(function() R.last = nil forge.player.teleport(vec3(x, y, z)) end)
    untilC(label .. ": dies of " .. how, function() return R.last ~= nil and R.last.how == how end, 4)
    untilC(label .. ": wakes", function() return not CINEMA.active end, 8)
    chk(label .. ": before tube " .. tube, function()
        local at = stand or R.tubes[R.last.tube].stand or VAULT.checkpoints[DBG.cp()].pos
        return tostring(R.last.tube) == tube and near(vec3(P().x, 0, P().z), vec3(at.x, 0, at.z), 0.35) and math.abs(P().y - at.y) < 1.0, R.last.tube .. string.format(" %.2f %.2f %.2f", P().x, P().y, P().z)
    end)
end

wait(1.0)
act(function() DBG.resume(7) end) wait(0.3)
dies("the shaft, on the catwalk", 2.0, 0.6, -86.0, "hit", "7")
chk("it struck the strip", function() return not R.last.clip or R.last.clip == "Hit" and near(vec3(0, R.last.at.y, R.last.at.z), vec3(0, -6.13, -86.0), 0.15), R.last.clip end)
act(function() R.first = R.last.secs end)
dies("the shaft, past it", 2.0, 0.6, -83.5, "void", "7")
chk("soon after, it takes less long", function() return R.last.secs < R.first + 0.01, R.last.secs end)
act(function() for _, c in ipairs(VAULT.crates) do if c.pos.z < -80 and c.pos.z > -112 then R.crate = c forge.scene.setPosition(c.name, vec3(2.0, -3.0, -86.0)) break end end end)
wait(3.5)
chk("a crate on the catwalk comes home", function() return R.crate and near(forge.scene.getPosition(R.crate.name), R.crate.pos, 1.0) end)
act(function() DBG.resume(11) end) wait(0.3)
dies("the molten pit", -3.0, 1.2, -153.0, "lava", "11")
act(function() DBG.resume(VAULT.facilityCps + 1) end) wait(0.5)
act(function() R.last = nil VAULT.respawn("short") end) -- (the arc yard itself is test_surface's)
untilC("arcs in the valley: wakes", function() return R.last and not CINEMA.active end, 8)
chk("arcs in the valley: in the lift house", function() return R.last.tube == "valley" and near(P(), VAULT.checkpoints[VAULT.facilityCps + 1].pos, 0.35) end)
act(function() SURFACE.mem().transmitted = true DBG.resume(SPL.CP.plaza) end) wait(0.5) -- (KEEPER has left)
for _, k in ipairs({ "dam_w", "dam_e", "dam_crest" }) do
    act(function() forge.player.teleport(R.tubes[k].stand) end) wait(0.5)
    chk("one can stand before " .. k, function() return near(P(), R.tubes[k].stand, 0.12), tostring(P().y) end)
end
act(function() DBG.resume(SPL.CP.w) end) wait(0.3)
dies("the drain chamber", 774.0, 3.0, -16.0, "water", "dam_w")
act(function() DBG.resume(SPL.CP.e) end) wait(0.3)
dies("the turbine hall", 822.0, 3.0, -14.0, "water", "dam_e")
act(function() DBG.resume(SPL.CP.crest) end) wait(0.3)
dies("the lake", 800.0, 11.0, -60.0, "water", "dam_crest")
chk("its ring is SPARK's now", function() return R.tubes.dam_crest.ring.z > 0.5 end)
chk("nothing of the scene is left", function()
    return R.sparkAt == nil and (not forge.scene.exists("Dying") or forge.scene.getPosition("Dying").y < -50) end)
wait(14.5)
chk("a new body stands in the tube", function() return near(forge.scene.getPosition("Tube dam_crest Body"), R.tubes.dam_crest.at + vec3(0, 0.16, 0), 0.05) end)
-- what a death leaves behind, and what is said about it (words.lua, unit_parts.lua)
act(function() REBORN.reset() DBG.resume(SPL.CP.plaza) end) wait(0.4)
act(function() forge.player.teleport(vec3(800, 1.0, 14)) end) wait(0.4)
act(function() PACK.mem().have.scrap = 3 HULL.hurt(200, "hit") end)
untilC("a blow that is too much ends this body", function() return R.last and R.last.how == "hit" and not CINEMA.active end, 9) wait(1.6)
chk("its parts lie where it fell", function() local r = R.rests()[#R.rests()] return r and #r.parts >= 15 and near(forge.scene.getPosition(r.parts[2]), vec3(800, 0.3, 14), 2.6), r and #r.parts end)
chk("its things wait there, and one was told so", function() return PACK.mem().left ~= nil and R.lastFacts.lost and R.lastFacts.fate == "left" and R.lastFacts.area == "plaza" end)
chk("the new body is whole", function() return HULL.share() == 1.0 end)
act(function() R.p0 = {} for i, n in ipairs(R.rests()[#R.rests()].parts) do R.p0[i] = forge.scene.getPosition(n) end local a = R.rests()[#R.rests()].at forge.player.teleport(vec3(a.x - 2.6, 1.0, a.z)) end) wait(0.4)
act(function() R.walkOn = 1.3 end) wait(1.8)
chk("whoever walks into them sends them rolling", function() local far = 0 for i, n in ipairs(R.rests()[#R.rests()].parts) do far = math.max(far, (forge.scene.getPosition(n) - R.p0[i]):length()) end return far > 0.5, far end)
act(function() R.reset() DBG.resume(SURFACE.CP.ravine) end) wait(0.8)
act(function() PACK.mem().left = nil PACK.mem().have.scrap = 3 R.last = nil forge.player.teleport(vec3(386.6, 1.0, -14)) end) wait(1.6)
act(function() forge.player.teleport(vec3(372, 1.0, -8)) end) wait(0.25)
chk("in the ravine one falls on, past where it used to end", function() return R.last == nil and P().y < 1.0, P().y end)
untilC("down to the ground one sees", function() return R.last and R.last.how == "hit" and R.last.at.y < -11.0 end, 5)
untilC("and wakes", function() return not CINEMA.active end, 9)
chk("what one had lies at the edge, not down there", function() local l = PACK.mem().left return l ~= nil and l.at.y > -1.0 and l.at.y < 1.2 and near(l.at, vec3(386.6, 0.2, -14), 1.5), l and l.at.y end)
chk("a land without words of its own gets the general ones", function() local id = WORDS.pick(WORDS.DEATH, { place = "nowhere", area = "x", how = "eaten", again = 1, all = 9, free = true, fate = "keep", lost = false }) return id ~= nil and id:find("^s%.any") ~= nil, id end)
chk("the checkpoint decides what is said", function() return WORDS.pick(WORDS.DEATH, { place = "dam", area = "w", how = "water", again = 1, all = 9, free = true, fate = "bank", lost = true }) == "s.sluice" end)
chk("the count goes with the save", function() local t = R.save() R.load(t) return R.save() == t and REBORN_MEM.all >= 1, t end)
chk("a step costs nothing, eight metres much, eleven everything", function() return HULL.fallCost(3.0) == 0 and HULL.fallCost(8.0) > 45 and HULL.fallCost(8.0) < 90 and HULL.fallCost(11.0) >= 100, HULL.fallCost(8.0) end)
act(function() log("DONE") end)

local qi = 1
DBG.tick = function(dt)
    if R.walkOn then
        R.walkOn = R.walkOn - dt
        forge.player.drive(vec3(1, 0, 0), false, false)
        if R.walkOn <= 0 then R.walkOn = nil end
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
