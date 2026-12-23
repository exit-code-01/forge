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
act(function() DBG.resume(13) end) wait(0.3)
dies("the shaft, on the catwalk", 2.0, 0.6, -168.0, "hit", "13")
chk("it struck the strip", function() return not R.last.clip or R.last.clip == "Hit" and near(vec3(0, R.last.at.y, R.last.at.z), vec3(0, -6.13, -168.0), 0.15), R.last.clip end)
act(function() R.first = R.last.secs end)
dies("the shaft, past it", 2.0, 0.6, -165.5, "void", "13")
chk("soon after, it takes less long", function() return R.last.secs < R.first + 0.01, R.last.secs end)
act(function() for _, c in ipairs(VAULT.crates) do if c.pos.z < -160 and c.pos.z > -200 then R.crate = c forge.scene.setPosition(c.name, vec3(2.0, -3.0, -168.0)) break end end end)
wait(3.5)
chk("a crate on the catwalk comes home", function() return R.crate and near(forge.scene.getPosition(R.crate.name), R.crate.pos, 1.0) end)
act(function() DBG.resume(17) end) wait(0.3)
dies("the molten pit", -3.0, 1.2, -241.0, "lava", "17")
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
act(function() log("DONE") end)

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
            if s.k == "u" and s.fn() then log("PASS " .. s.name) qi = qi + 1
            elseif s.left <= 0 then
                if s.k == "u" then log("FAIL " .. s.name .. " (timeout)") end
                qi = qi + 1
            else return end
        end
    end
end
