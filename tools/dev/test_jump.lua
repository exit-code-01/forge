-- tools/dev/test_jump.lua - the player's body: jump arc, reach, inertia, ceilings,
-- moving ground, and the Spillway's docks crossed on foot. Unlike the other
-- sequencers it does not teleport to where a jump would end: forge.player.drive
-- walks and jumps as the keys do. About 40 s. Prints T> PASS / FAIL, then T> DONE.
local function log(s) forge.log("T> " .. s) end
local function P() return forge.player.position() end
local pass, fail = 0, 0
local function chk(label, ok, extra)
    if ok then pass = pass + 1 else fail = fail + 1 end
    log((ok and "PASS " or "FAIL ") .. label .. " [" .. tostring(extra) .. "]")
end
local function between(label, x, lo, hi) chk(label, x >= lo and x <= hi, string.format("%.2f, want %.2f..%.2f", x, lo, hi)) end

local SPL = SPILLWAY
local TOP = 40.5 -- a test floor high above the Spillway
local dt = 0.0
local time = 0.0
local function frame() dt = coroutine.yield() time = time + dt end
local function drive(dir, jump, sprint) forge.player.drive(dir or vec3(0, 0, 0), jump or false, sprint or false) end
local function still(sec) local t = 0 while t < sec do drive() frame() t = t + dt end end
local function place(x, y, z) forge.player.teleport(vec3(x, y, z)) still(0.7) end

-- One jump. dir/sprint: input all the way; hold: seconds the button stays down.
-- Returns height gained, seconds in the air, distance covered.
local function jump(dir, hold, sprint, runUp)
    local t = 0
    while t < (runUp or 0) do drive(dir, false, sprint) frame() t = t + dt end
    local from, start, top, left = P(), time, P().y, false
    while time - start < 3 do
        drive(dir, time - start < hold, sprint)
        frame()
        top = math.max(top, P().y)
        if not forge.player.grounded() then left = true elseif left then break end
    end
    local to = P()
    return top - from.y, time - start, math.sqrt((to.x - from.x) ^ 2 + (to.z - from.z) ^ 2)
end

local function run()
    forge.scene.spawn("JT Floor", vec3(800, 40, 0), vec3(60, 1, 60), vec3(30, 0.5, 30), "concrete", false)
    place(800, TOP + 1.0, 0)

    -- the arc
    local h, air = jump(nil, 9)
    between("a1 a held jump rises (m)", h, 1.48, 1.62)
    between("a1 and lands after (s)", air, 0.78, 0.92)
    still(0.4)
    h = jump(nil, 0.08)
    between("a2 a tap makes a lower jump (m)", h, 0.80, 1.15)
    still(0.4)

    -- reach
    local _, _, d = jump(vec3(0, 0, -1), 9, false, 0.5)
    between("b1 a walking jump covers (m)", d, 3.3, 4.2)
    place(800, TOP + 1.0, 10)
    _, _, d = jump(vec3(0, 0, -1), 9, true, 0.5)
    between("b2 a sprinting jump covers (m)", d, 5.3, 6.4)

    -- stopping, on the ground and in the air
    place(800, TOP + 1.0, 10)
    local t = 0
    while t < 0.6 do drive(vec3(0, 0, -1), false, true) frame() t = t + dt end
    local z0 = P().z
    still(0.5)
    between("c1 a sprint stops within (m)", z0 - P().z, 0.05, 0.65)
    place(800, TOP + 1.0, 10)
    t = 0
    while t < 0.5 do drive(vec3(0, 0, -1), false, false) frame() t = t + dt end
    z0 = P().z
    local s, left = time, false
    while time - s < 2 do
        drive(nil, true)
        frame()
        if not forge.player.grounded() then left = true elseif left then break end
    end
    between("c2 keys let go in the air: momentum carries (m)", z0 - P().z, 0.8, 2.4)

    -- a ceiling 0.5 m over the head ends the rise at once
    forge.scene.spawn("JT Ceiling", vec3(790, TOP + 2.4, 0), vec3(4, 0.2, 4), vec3(2, 0.1, 2), "concrete", false)
    place(790, TOP + 1.0, 0)
    h, air = jump(nil, 9)
    between("d1 under a low ceiling the rise stops (m)", h, 0.25, 0.60)
    between("d1 and one falls at once (s)", air, 0.15, 0.42)

    -- a wall in the way, its top 1.3 m up: jump against it and get onto it
    forge.scene.spawn("JT Step", vec3(810, TOP + 0.65, -3), vec3(4, 1.3, 4), vec3(2, 0.65, 2), "concrete", false)
    place(810, TOP + 1.0, 0)
    jump(vec3(0, 0, -1), 9, false, 0.6)
    chk("d2 a 1.3 m block is climbed by jumping against it", P().y > TOP + 2.0, string.format("%.2f above the floor", P().y - TOP))

    -- moving ground: a jump on the spot comes down on the same spot of the platform
    local px = 780
    forge.scene.spawn("JT Raft", vec3(px, TOP + 1.0, 12), vec3(3, 0.3, 3), vec3(1.5, 0.15, 1.5), "metal", false, nil, { kinematic = true })
    local function sail() px = px + 2.5 * dt forge.scene.setPosition("JT Raft", vec3(px, TOP + 1.0, 12)) end
    forge.player.teleport(vec3(px, TOP + 2.2, 12))
    t = 0
    while t < 1.0 do drive() frame() sail() t = t + dt end
    local off = P().x - px
    s, left = time, false
    while time - s < 2 do
        drive(nil, true)
        frame() sail()
        if not forge.player.grounded() then left = true elseif left then break end
    end
    between("e1 jumping on a moving platform: slipped (m)", math.abs((P().x - px) - off), 0, 0.35)

    -- the real thing: knock the docks down and cross the channel on foot
    for i = 1, 3 do DBG.state.bells["bD" .. i] = true end
    place(798.3, 1.95, -3.4) -- (between two of the spare crates)
    still(2.5)
    chk("f1 three docks are afloat", SPL.lodgedCount() == 3, SPL.lodgedCount())
    local edge = { -5.75, -8.55, -11.4, -14.25 } -- where to jump from: the lip, then each dock's far edge
    for i, z in ipairs(edge) do
        local began, was = time, P().z
        left = false
        while time - began < 5 do
            local at = P()
            local lane = at.z > -5.1 and 798.3 or 800
            drive(vec3((lane - at.x) * 0.8, 0, -1), at.z < z + 0.35 or left)
            frame()
            if not forge.player.grounded() then left = true elseif left then break end
        end
        still(0.35)
        chk("f2 jump " .. i .. " across the channel", P().y > 0.7 and P().z < was - 1.5, string.format("z %.1f y %.1f", P().z, P().y))
    end
    chk("f3 the far platform is reached on foot", P().z < -15.0 and P().y > 1.4, string.format("z %.1f y %.1f", P().z, P().y))
end

local co = coroutine.create(run)
local wait = 1.0
DBG.tick = function(d)
    if wait > 0 then wait = wait - d return end
    local ok, err = coroutine.resume(co, d)
    if not ok then log("TEST ERROR " .. tostring(err)) end
    if not ok or coroutine.status(co) == "dead" then
        DBG.tick = nil
        log(pass .. " passed, " .. fail .. " failed")
        log("DONE")
    end
end
