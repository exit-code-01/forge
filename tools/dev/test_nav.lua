-- tools/dev/test_nav.lua — forge.nav (the walking grid), by script.
-- cp tools/dev/test_nav.lua build/_start.lua && bash tools/dev/rundev.sh 30
-- Builds a yard far from every level: floor, a wall with a gap, a second wall
-- with a gate, a gentle and a steep ramp, and a wide ground for timing.
local Q = {}
local function log(s) forge.log("T> " .. s) end
local function act(fn) Q[#Q + 1] = { k = "a", fn = fn } end
local function wait(sec) Q[#Q + 1] = { k = "w", t = sec } end
local function chk(label, fn)
    act(function()
        local ok, extra = fn()
        log((ok and "PASS " or "FAIL ") .. label .. (extra ~= nil and (" [" .. tostring(extra) .. "]") or ""))
    end)
end

local O, Y = -3000, 100 -- yard origin x, floor height (z around 0)
local function P(x, z, y) return vec3(O + x, y or Y, z) end
local function box(name, x, y, z, hx, hy, hz, extra)
    forge.scene.spawn(name, vec3(O + x, y, z), vec3(hx * 2, hy * 2, hz * 2), vec3(hx, hy, hz), "", false, "",
        extra)
end

local function len(path)
    local n = 0
    for i = 2, #path do n = n + (path[i] - path[i - 1]):length() end
    return n
end
-- every leg of a path, sampled: does any point satisfy `bad`?
local function along(path, bad)
    for i = 2, #path do
        local a, b = path[i - 1], path[i]
        for s = 0, 40 do
            local p = a + (b - a) * (s / 40)
            if bad(p.x - O, p.z, p) then return true end
        end
    end
    return false
end
-- where a path crosses a line x = const (z there)
local function crossZ(path, x)
    for i = 2, #path do
        local a, b = path[i - 1], path[i]
        local ax, bx = a.x - O - x, b.x - O - x
        if ax * bx <= 0 and ax ~= bx then return a.z + (b.z - a.z) * (ax / (ax - bx)) end
    end
end

local GATE = { O + 10, 10, 0.6, 1.6, 0 }
local function area()
    return { x0 = O - 30, z0 = -30, x1 = O + 30, z1 = 30, top = Y + 20, bottom = Y - 5 }
end

act(function()
    box("NT Floor", 0, Y - 0.5, 0, 32, 0.5, 32)
    -- wall at x = 0 with a gap z in [-2, 2]
    box("NT Wall A", 0, Y + 1, -16, 0.5, 1, 14)
    box("NT Wall B", 0, Y + 1, 16, 0.5, 1, 14)
    -- wall at x = 10 with one opening at z = 10 (the gate)
    box("NT Wall C", 10, Y + 1, -10.75, 0.5, 1, 19.25)
    box("NT Wall D", 10, Y + 1, 20.75, 0.5, 1, 9.25)
end)
-- Ramps up to decks, rising toward +z: 20 degrees at x = -20, 55 at x = -10.
-- (Spawned boxes cannot pitch, so each ramp is many thin slabs.)
act(function()
    local function ramp(name, x, deg)
        local run, n = 5.0, 40
        local rise = run * math.tan(math.rad(deg))
        for i = 1, n do
            local top = rise * i / n
            box(name .. " " .. i, x, Y + top / 2, 10 + run * (i - 0.5) / n, 2, top / 2, run / n / 2)
        end
        box(name .. " Deck", x, Y + rise / 2, 10 + run + 2, 2, rise / 2, 2)
    end
    ramp("NT Gentle", -20, 20)
    ramp("NT Steep", -10, 55)
end)
wait(0.4)

chk("build takes the yard", function()
    local ms = forge.nav.build(area())
    log(string.format("note yard 80x80 cells built in %.1f ms", ms))
    return ms >= 0 and forge.nav.height(O - 5, 0) ~= nil, ms
end)
act(function() forge.nav.finish() end)
chk("height of the floor", function()
    local h = forge.nav.height(O - 5.2, 3.1)
    return h ~= nil and math.abs(h - Y) < 0.05, h
end)
chk("no height outside the area", function() return forge.nav.height(O + 100, 0) == nil end)

local way
chk("a path exists across the wall", function()
    way = forge.nav.path(P(-8, -12), P(5, -12), 0.35)
    return way ~= nil and #way >= 3, way and #way
end)
chk("the path goes through the gap", function()
    local z = way and crossZ(way, 0)
    return z ~= nil and math.abs(z) < 2.0, z
end)
chk("the path never enters the wall", function()
    return way ~= nil and not along(way, function(x, z) return math.abs(x) < 0.5 and math.abs(z) > 2 end)
end)
chk("the path is pulled tight", function()
    local n = way and len(way)
    return n ~= nil and n < 30, n
end)
chk("path ends where asked", function()
    return way ~= nil and (way[1] - P(-8, -12)):length() < 0.2 and (way[#way] - P(5, -12)):length() < 0.2
end)

chk("a fat walker keeps off the walls", function()
    local fat = forge.nav.path(P(-8, -12), P(5, -12), 1.0)
    if not fat then return false, "no path" end
    local near = along(fat, function(x, z)
        -- wall faces at |x| = 0.5 for |z| > 2: stay a radius away (less half a cell of grid)
        local dx, dz = math.max(math.abs(x) - 0.5, 0), math.max(2 - math.abs(z), 0)
        return math.sqrt(dx * dx + dz * dz) < 0.6
    end)
    return not near, len(fat)
end)
chk("too fat for the gap: no path", function() return forge.nav.path(P(-8, -12), P(5, -12), 2.6) == nil end)

chk("line is blocked by the wall", function() return not forge.nav.line(P(-5, -8), P(5, -8), 0.35) end)
chk("line is free through the gap", function() return forge.nav.line(P(-5, 0), P(5, 0), 0.35) end)
chk("wall is not walkable, floor is", function()
    return not forge.nav.walkable(P(0, -12), 0.35) and forge.nav.walkable(P(-5, -12), 0.35)
end)
chk("nearest from inside the wall", function()
    local p = forge.nav.nearest(P(0, -12), 0.35, 3)
    return p ~= nil and math.abs(p.x - O) > 0.5 and math.abs(p.x - O) < 1.6 and math.abs(p.z + 12) < 1,
        p and (p.x - O)
end)
chk("random places are reachable", function()
    local from, n = P(-5, -5), 0
    for i = 1, 20 do
        local p = forge.nav.random(from, 3, 14, 0.35, i * 7919)
        if not p then return false, "none for seed " .. i end
        local d = vec3(p.x - from.x, 0, p.z - from.z):length()
        if d < 2.99 or d > 14.01 or not forge.nav.path(from, p, 0.35) then return false, d end
        n = n + 1
    end
    return n == 20, n
end)

chk("the gentle ramp is walked up", function()
    local top = P(-20, 17, Y + 5 * math.tan(math.rad(20)))
    local path = forge.nav.path(P(-20, 5), top, 0.35)
    local h = forge.nav.height(O - 20, 12.5)
    return path ~= nil and h ~= nil and math.abs(h - (Y + 2.5 * math.tan(math.rad(20)))) < 0.25, h
end)
chk("the steep ramp is not", function()
    local top = P(-10, 17, Y + 5 * math.tan(math.rad(55)))
    local mid = P(-10, 12.5, Y + 2.5 * math.tan(math.rad(55)))
    local path = forge.nav.path(P(-10, 5), top, 0.35)
    local reached = path and path[#path].y or nil
    return not forge.nav.walkable(mid, 0.35) and (reached == nil or reached < Y + 1.5),
        tostring(forge.nav.walkable(mid, 0.35)) .. " " .. tostring(reached) .. " " .. tostring(forge.nav.height(mid.x, mid.z))
end)

chk("through the open gateway", function()
    local path = forge.nav.path(P(5, 0), P(15, 0), 0.35)
    local z = path and crossZ(path, 10)
    return z ~= nil and math.abs(z - 10) < 1.5, z
end)
act(function()
    forge.nav.block_box(table.unpack(GATE))
    forge.nav.finish()
end)
chk("no path while the gate is shut", function() return forge.nav.path(P(5, 0), P(15, 0), 0.35) == nil end)
act(function()
    forge.nav.block_box(table.unpack(GATE)) -- a second reason to be shut
    forge.nav.open_box(table.unpack(GATE))
end)
chk("blocks are counted", function() return forge.nav.path(P(5, 0), P(15, 0), 0.35) == nil end)
act(function() forge.nav.open_box(table.unpack(GATE)) end) -- no finish: queries see to it
chk("a path again after open_box", function() return forge.nav.path(P(5, 0), P(15, 0), 0.35) ~= nil end)
act(function() forge.nav.block_circle(O - 5, -5, 1.2) end)
chk("a blocked circle is walked round", function()
    local path = forge.nav.path(P(-9, -5), P(-1.5, -5), 0.35)
    return path ~= nil and not along(path, function(x, z) return (x + 5) ^ 2 + (z + 5) ^ 2 < 1.2 ^ 2 end),
        path and len(path)
end)

act(function() forge.nav.flow_to(P(6, -14), 30, 0.35) end)
chk("flow leads to the goal from 5 places", function()
    local starts = { P(-10, -14), P(-4, 14), P(-3, -1), P(8, 14), P(-18, -20) }
    for i, s in ipairs(starts) do
        local p, got = s, false
        for _ = 1, 400 do
            if (p - P(6, -14)):length() < 0.6 then got = true break end
            local d = forge.nav.flow_dir(p, 0.35)
            if d:length() < 0.5 then break end
            p = p + d * 0.2
            if not forge.nav.walkable(p, 0) then break end
        end
        if not got then return false, i .. ": " .. (p.x - O) .. ", " .. p.z end
    end
    return true
end)
chk("no flow from outside its range", function() return forge.nav.flow_dir(P(-28, 28), 0.35):length() == 0 end)

-- wide ground: 160 x 160 m, rays on floor and open air
act(function() box("NT Plain", 0, Y - 40.5, 0, 82, 0.5, 82) end)
wait(0.3)
chk("build 160 x 160 m", function()
    local ms = forge.nav.build{ x0 = O - 80, z0 = -80, x1 = O + 80, z1 = 80, top = Y + 20, bottom = Y - 45 }
    log(string.format("note 160x160 m at 0.75 m built in %.1f ms", ms))
    return ms < 2000, ms
end)
chk("80 long paths are quick", function()
    local t = forge.nav
    local found = 0
    for i = 1, 80 do
        local z = -12 + (i % 24)
        if t.path(P(-24, z), P(24, -z), 0.35) then found = found + 1 end
    end
    return found == 80, found
end)
chk("flow field of 40 m answers", function()
    for _ = 1, 20 do forge.nav.flow_to(P(-25, 0), 40, 0.35) end
    return forge.nav.flow_dir(P(-10, 0), 0.35):length() > 0.9
end)

-- the player's capsule is not ground
chk("rays pass through the player", function()
    local p = forge.player.position()
    local id, dist = forge.physics.raycast(vec3(p.x, p.y + 3, p.z), vec3(0, -1, 0), 8, true)
    return id ~= nil and dist > 3.4, dist
end)

act(function() log("DONE") end)

local qi = 1
DBG = DBG or {}
DBG.tick = function(dt)
    local guard = 0
    while qi <= #Q and guard < 200 do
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
log("nav sequencer queued: " .. #Q .. " steps")
