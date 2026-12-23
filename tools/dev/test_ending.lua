-- tools/dev/test_ending.lua - the cable station and the ride out, walked and ridden (needs ending.lua included).
-- cp tools/dev/test_ending.lua build/_run/<dir>/build/_cmd.lua ; about 100 s; 21 lines "T> PASS", then "T> DONE".
local Q, E, SPL = {}, ENDING, SPILLWAY
local function log(s) forge.log("T> " .. s) end
local function act(fn) Q[#Q + 1] = { k = "a", fn = fn } end
local function wait(t) Q[#Q + 1] = { k = "w", t = t } end
local function chk(name, fn) act(function() local ok, r = pcall(fn) log((ok and r) and ("PASS " .. name) or ("FAIL " .. name .. "  " .. tostring(r))) end) end
local function untilC(name, fn, limit) Q[#Q + 1] = { k = "u", name = name, fn = fn, t = limit } end
local function M() return ENDING_MEM end
local function P() return forge.player.position() end
local walk = nil
local function walkTo(x, f, limit) -- on foot, in the pier's frame
    act(function() walk = E.near(x, 0, f) end)
    untilC("walks to " .. x .. ", " .. f, function()
        local p = P()
        return (p.x - walk.x) ^ 2 + (p.z - walk.z) ^ 2 < 0.05
    end, limit or 6)
    act(function() walk = nil forge.player.drive(vec3(0, 0, 0), false, false) end)
end
local wins, realWin = 0, forge.game.win
local wasInside, worst = true, 0.0

local function seatKeys() -- CROSSING up to the crest, by its own rules
    for i, k in ipairs({ "W", "C", "E" }) do forge.scene.setPosition("Spl Key " .. k, vec3(761.6, 2.15, -4.8 + 1.2 * i)) end
end
wait(1.0)
act(function() DBG.resume(SPL.CP.crest) Missions.start("crossing", true) seatKeys() forge.game.win = function() wins = wins + 1 end end)
untilC("three keys open the crown gate", function() return SPILLWAY_MEM.crownOpen end, 6)
chk("Bram waits at the lever", function() return forge.scene.exists("End Bram") and not forge.scene.exists("Wren C") end)
act(function() forge.player.teleport(E.near(-6.2, 0.95, -3.2)) end) wait(0.4)
walkTo(-0.9, -3.2)
chk("the steps lead onto the pier", function() return math.abs(P().y - (9.0 + 1.6 + 0.95)) < 0.12, P().y end)
walkTo(-1.05, 1.2)
act(function() local a, b = P(), E.near(0.75, 0, 2.1) forge.player.set_yaw(math.deg(math.atan(b.x - a.x, -(b.z - a.z))), 5) end) wait(0.4)
chk("E is Bram's", function() return Interact.cur ~= nil and Interact.cur.id == "caravan" end)
chk("the cabin is shut", function() return M().doorK == 0 end)
act(function() Interact.press() end) wait(0.3)
chk("he talks", function() return M().phase == "talk" end)
for _ = 1, 6 do act(function() Interact.press() end) wait(0.25) end
chk("CROSSING is complete, no win yet", function() return Missions.status("crossing") == 2 and wins == 0 end)
untilC("the door opens", function() return M().phase == "open" and M().doorK == 1 end, 4)
walkTo(-1.2, 3.9)
walkTo(-2.9, 3.9)
untilC("the door shuts behind the rider", function() return M().phase == "shut" and M().doorK == 0 end, 4)
untilC("the lever is pulled, the cabin leaves", function() return M().phase == "ride" end, 9)
act(function() watch = true end)
untilC("the line jumps to the forest", function() return M().far end, 20)
chk("the rider is still in the cabin", function() return P().z < -1500 and P().y > 20 end)
untilC("the card", function() return M().phase == "card" end, 25)
chk("the rider never left the cabin", function() return worst < 1.6, worst end)
untilC("the line goes on: one stands in the wood", function() return LAND.id() == "wood" and P().x > 2000 and wins == 0 end, 25)
wait(3.0)
act(function() watch = false DBG.reset() end) wait(1.0)
chk("New Game puts everything back", function()
    return M().phase == "wait" and M().s == 0 and forge.scene.getPosition("End Wood 1").y < -500 and math.abs(forge.scene.getPosition("End Cabin").z + 38.5) < 0.6 end)
act(function() DBG.resume(SPL.CP.crest) Missions.start("crossing", true) seatKeys() end) wait(3.0)
act(function() Missions.complete("crossing", "caravan", true) DBG.resume(SPL.CP.crest) end) wait(6.0)
chk("Continue after the talk: the cabin waits, no win", function() return M().phase == "open" and M().doorK == 1 and wins == 0 end)
act(function() forge.game.win = realWin log("DONE") end)

local qi = 1
DBG.tick = function(dt)
    if walk then
        local p = P()
        local dx, dz = walk.x - p.x, walk.z - p.z
        local d = math.max(math.sqrt(dx * dx + dz * dz), 0.01)
        forge.player.drive(vec3(dx / d, 0, dz / d), false, false)
    end
    if watch then
        local a, b = P(), forge.scene.getPosition("End Cabin")
        worst = math.max(worst, math.abs(a.y - b.y - 0.95) * 2, math.sqrt((a.x - b.x) ^ 2 + (a.z - b.z) ^ 2))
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
