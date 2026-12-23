-- tools/dev/test_walls.lua - does anything thrown leave the room? In each of the 18 rooms
-- 48 crates fly at full strength (25 m/s) in all directions. About 75 s. Prints T> lines, T> DONE.
local function log(s) forge.log("T> " .. s) end
local ROOMS = { { -7, 7, -7, 7, 4.6 },
    { -4.8, 4.8, -19.2, -9.6, 4.6 }, { -4.8, 4.8, -31.2, -21.6, 4.6 }, { -4.8, 4.8, -43.2, -33.6, 5.6 },
    { -4.8, 4.8, -55.2, -45.6, 4.6 }, { -4.8, 4.8, -67.2, -57.6, 4.6 }, { -4.8, 4.8, -79.2, -69.6, 4.6 },
    { -4.8, 4.8, -91.2, -81.6, 5.6 }, { -4.8, 4.8, -103.2, -93.6, 4.6 }, { -6.8, 6.8, -119.2, -105.6, 4.6 },
    { -7.8, 7.8, -137.2, -121.6, 5.6 }, { -5.8, 5.8, -157.2, -139.6, 7.6 }, { -4.8, 4.8, -173.2, -159.6, 5.6 },
    { -5.8, 5.8, -191.2, -175.6, 8.6 }, { -5.8, 5.8, -209.2, -193.6, 7.6 }, { -8.8, 2.8, -229.2, -213.6, 5.6 },
    { -8.8, 2.8, -249.2, -231.6, 6.6 }, { -9.8, 3.8, -267.2, -251.6, 6.6 } }
local N, BATCHES, FLY = 16, 3, 1.25
local seed = 4711
local function dice() seed = (seed * 16807) % 2147483647 return seed / 2147483647 end
local total, bad = 0, 0
local function run()
    for i = 1, N do forge.scene.spawn("TW " .. i, vec3(0, -40 - i, 0), vec3(0.7, 0.7, 0.7), vec3(0.35, 0.35, 0.35), "crate", true) end
    for r, b in ipairs(ROOMS) do
        local out, where = 0, {}
        forge.player.teleport(vec3((b[1] + b[2]) / 2, 60, (b[3] + b[4]) / 2)) -- out of the way, sprung lights and all
        for batch = 1, BATCHES do
            local from = {}
            for i = 1, N do
                local gx, gz = (i - 1) % 4, math.floor((i - 1) / 4)
                local p = vec3(-1.35 + 0.9 * gx + (b[1] + b[2]) / 2, 1.3 + 0.8 * (i % 2), b[4] - 0.7 - 0.9 * gz)
                local yaw, pitch = dice() * 2 * math.pi, math.rad(-5 + 60 * dice())
                from[i] = p
                forge.scene.setPosition("TW " .. i, p)
                forge.physics.set_velocity(forge.scene.bodyId("TW " .. i), vec3(25 * math.cos(pitch) * math.sin(yaw), 25 * math.sin(pitch), -25 * math.cos(pitch) * math.cos(yaw)))
            end
            local t = 0
            while t < FLY do t = t + coroutine.yield() end
            for i = 1, N do
                local p = forge.scene.getPosition("TW " .. i)
                total = total + 1
                local door = math.abs(p.x - (r >= 16 and -3 or 0)) < 1.6 and p.y < 3.2 -- in a doorway or a corridor
                local gone = p.x < b[1] - 0.25 or p.x > b[2] + 0.25 or p.y > b[5] + 0.3 or ((p.z < b[3] - 0.5 or p.z > b[4] + 0.5) and not door)
                if gone then out = out + 1 where[#where + 1] = string.format("(%.1f %.1f %.1f)", p.x, p.y, p.z) end
            end
        end
        bad = bad + out
        if out > 0 then log("FAIL room " .. (r - 1) .. ": " .. out .. " of " .. N * BATCHES .. " got out, e.g. " .. table.concat(where, " ", 1, math.min(3, #where))) end
    end
    -- held against a wall: the glove drives a crate at a point behind the wall for 1.5 s
    local through = 0
    local WALLS = { { vec3(-6, 1.4, -108), vec3(-1, 0, 0) }, { vec3(6, 1.4, -108), vec3(1, 0, 0) }, { vec3(-4, 1.4, -26), vec3(-1, 0, 0) },
                    { vec3(4, 1.4, -40), vec3(1, 0, 0) }, { vec3(3, 1.4, -156.3), vec3(0, 0, -1) }, { vec3(-6.2, 1.4, 0), vec3(-1, 0, 0) },
                    { vec3(3, 1.4, -118.4), vec3(0, 0, -1) }, { vec3(5, 4.0, -181), vec3(1, 0, 0) } }
    for i, w in ipairs(WALLS) do forge.scene.setPosition("TW " .. i, w[1]) end
    local t = 0
    while t < 1.5 do
        for i, w in ipairs(WALLS) do
            forge.physics.set_velocity(forge.scene.bodyId("TW " .. i), vec3(14 * w[2].x, 0.3, 14 * w[2].z))
        end
        t = t + coroutine.yield()
    end
    for i, w in ipairs(WALLS) do
        local p = forge.scene.getPosition("TW " .. i)
        local went = (p.x - w[1].x) * w[2].x + (p.z - w[1].z) * w[2].z
        if went > 1.35 then through = through + 1 log(string.format("FAIL pushed through wall %d: went %.2f m", i, went)) end
    end
    log((through == 0 and "PASS " or "FAIL ") .. "a crate pressed against a wall stays inside: " .. through .. " of " .. #WALLS .. " went through")
    log((bad == 0 and "PASS " or "FAIL ") .. "nothing leaves its room: " .. bad .. " of " .. total .. " did")
end
local co, wait = coroutine.create(run), 1.0
DBG.tick = function(d)
    if wait > 0 then wait = wait - d return end
    local ok, err = coroutine.resume(co, d)
    if not ok then log("TEST ERROR " .. tostring(err)) end
    if not ok or coroutine.status(co) == "dead" then DBG.tick = nil log("DONE") end
end
